from kubernetes import client


class Pods:
    """
    Reads information about pods from Kubernetes.

    A pod is a small "box" that runs one or more containers.
    A container is one running program (for example, our backend app).
    """

    def __init__(self, k8s_client: client.ApiClient):
        # CoreV1Api is a set of ready-made methods for basic Kubernetes objects
        # (pods, events, nodes...). It uses the connection we already have.
        self.api = client.CoreV1Api(k8s_client)


    def list_pods(self, namespace: str, label_selector: str | None = None) -> list[dict]:
        """
        Returns a SHORT summary of all pods in a namespace.

        The agent uses it first, to see which pods have problems.
        Then it can call get_pod_status() for one pod to get the details.

        label_selector filters pods by their labels, for example "app=backend".
        If it is None, we get all pods in the namespace.

        Returns (example):
            [
                {
                    "name": "backend-7d9f8c-x2k4p",
                    "phase": "Running",
                    "ready": "0/1",
                    "restarts": 14,
                    "problem": "CrashLoopBackOff",
                },
                {
                    "name": "backend-7d9f8c-m9q2z",
                    "phase": "Running",
                    "ready": "1/1",
                    "restarts": 0,
                    "problem": None,
                },
            ]

        "problem" is None when all containers of the pod are running.
        An empty list means there are no pods (or no pods with this label).
        """
        # Ask Kubernetes for the list of pods. The filtering by label
        # happens on the Kubernetes side, so we do not download extra pods.
        response = self.api.list_namespaced_pod(
            namespace=namespace,
            label_selector=label_selector,
        )

        summary = []
        for pod in response.items:
            # Status objects of the containers. Can be None if the pod
            # has not started yet, so we use an empty list in that case.
            statuses = pod.status.container_statuses or []

            # How many containers SHOULD be in the pod (from the pod settings).
            total = len(pod.spec.containers)
            # How many containers are ready right now.
            ready = sum(1 for cs in statuses if cs.ready)

            summary.append({
                "name": pod.metadata.name,
                "phase": pod.status.phase,
                "ready": f"{ready}/{total}",                            # e.g. "0/1"
                "restarts": sum(cs.restart_count for cs in statuses),  # all containers together
                "problem": self._find_problem(statuses),               # e.g. "CrashLoopBackOff"
            })

        return summary

    @staticmethod
    def _find_problem(statuses) -> str | None:
        """
        Looks at the containers of one pod and returns the first problem
        it finds (a short reason like "CrashLoopBackOff" or "OOMKilled").
        Returns None if all containers are running.
        """
        for cs in statuses:
            if cs.state is None:
                continue
            # The container is waiting instead of working.
            if cs.state.waiting:
                return cs.state.waiting.reason
            # The container has stopped.
            if cs.state.terminated:
                return cs.state.terminated.reason
        return None

    def get_pod_status(self, namespace: str, pod_name: str) -> dict:
        """
        Returns a short report about one pod:
        is it running, which conditions failed, and what is happening
        with each container inside it.

        Returns (example):
            {
                "name": "backend-7d9f8c-x2k4p",
                "namespace": "production",
                "phase": "Running",
                "node": "worker-2",
                "started_at": "2026-12-03 09:12:44+00:00",
                "failed_conditions": [
                    {
                        "type": "Ready",
                        "reason": "ContainersNotReady",
                        "message": "containers with unready status: [backend]",
                    },
                ],
                "containers": [
                    {
                        "name": "backend",
                        "image": "registry/backend:1.4.2",
                        "ready": False,
                        "restart_count": 14,
                        "state": {
                            "state": "waiting",
                            "reason": "CrashLoopBackOff",
                            "message": "back-off 5m0s restarting failed container=backend ...",
                        },
                        "last_state": {
                            "state": "terminated",
                            "reason": "OOMKilled",
                            "exit_code": 137,
                            "finished_at": "2026-12-03 09:40:12+00:00",
                        },
                    },
                ],
            }

        "state" and "last_state" have one of three forms:
            {"state": "running", "since": "..."}
            {"state": "waiting", "reason": "...", "message": "..."}
            {"state": "terminated", "reason": "...", "exit_code": 137, "finished_at": "..."}
        "last_state" is None if the container has never stopped before.
        "failed_conditions" is an empty list when all checks are OK.
        """
        # Ask Kubernetes for ONE pod by its name and namespace.
        # We get a big object with three parts: metadata, spec and status.
        pod = self.api.read_namespaced_pod(name=pod_name, namespace=namespace)

        # We only need the "status" part here, so we save it in a short variable.
        status = pod.status

        return {
            "name": pod.metadata.name,
            "namespace": pod.metadata.namespace,

            # The general phase of the pod: Pending, Running, Failed...
            # Be careful: "Running" does NOT always mean "everything is OK".
            "phase": status.phase,

            # The node (server) where this pod lives.
            "node": pod.spec.node_name,

            # When the pod started. It can be empty if the pod has not started yet.
            "started_at": str(status.start_time) if status.start_time else None,

            # Conditions are yes/no checks, for example "Is the pod ready?".
            # "True" means "this check is OK". We do not need OK checks,
            # so we keep only the ones that failed.
            # "or []" means: if the list is empty (None), use an empty list instead.
            "failed_conditions": [
                {"type": c.type, "reason": c.reason, "message": c.message}
                for c in (status.conditions or [])
                if c.status != "True"
            ],

            # A pod can have several containers. For each one we build
            # a short report with _container_status().
            "containers": [
                self._container_status(cs)
                for cs in (status.container_statuses or [])
            ],
        }

    def _container_status(self, cs) -> dict:
        """
        Builds a short report about ONE container inside the pod.
        `cs` is the container's status object that Kubernetes gave us.
        """
        return {
            "name": cs.name,
            "image": cs.image,                  # which program/version is running
            "ready": cs.ready,                  # can it accept requests right now?
            "restart_count": cs.restart_count,  # how many times it crashed and restarted

            # What is happening with the container NOW.
            "state": self._describe_state(cs.state),

            # What happened LAST time, before the current start.
            # This is often where we find the real reason of the crash.
            "last_state": self._describe_state(cs.last_state),
        }

    @staticmethod
    def _describe_state(state) -> dict | None:
        """
        Turns a container state into a short, simple dictionary.

        Kubernetes describes a container state with an object that has
        three fields: running, waiting and terminated.
        Only ONE of them has data. The other two are None.
        This method finds the field with data and returns only that.

        We call it twice (for "state" and for "last_state"),
        so we wrote this code once, in a separate method.
        """
        # Sometimes Kubernetes gives us no state at all.
        # Without this check, the next lines would crash with an error.
        if state is None:
            return None

        # The container is working normally.
        if state.running:
            return {"state": "running", "since": str(state.running.started_at)}

        # The container is waiting and NOT working. The reason explains why,
        # for example: CrashLoopBackOff, ImagePullBackOff.
        if state.waiting:
            return {
                "state": "waiting",
                "reason": state.waiting.reason,
                "message": state.waiting.message,
            }

        # The container has stopped. The reason and exit code explain why,
        # for example: OOMKilled (not enough memory), exit code 137.
        if state.terminated:
            t = state.terminated
            return {
                "state": "terminated",
                "reason": t.reason,
                "exit_code": t.exit_code,
                "finished_at": str(t.finished_at),
            }

        # All three fields are empty. This happens with "last_state"
        # when the container has never stopped before.
        return None