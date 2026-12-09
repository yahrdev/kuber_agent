from kubernetes import client


class Pods:
    """Reads pod information from Kubernetes."""

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def list_pods(self, namespace: str, label_selector: str | None = None) -> list[dict]:
        """
        Returns a short summary of all pods in a namespace.

        label_selector filters pods by labels, for example "app=backend".
        None returns all pods in the namespace.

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
        # Kubernetes filters by label on its side, so no extra pods are sent.
        response = self.api.list_namespaced_pod(
            namespace=namespace,
            label_selector=label_selector,
        )

        summary = []
        for pod in response.items:
            # None if the pod has not started yet.
            statuses = pod.status.container_statuses or []
            total = len(pod.spec.containers)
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
        Returns the first container problem, for example "CrashLoopBackOff"
        or "OOMKilled". Returns None if all containers are running.
        """
        for cs in statuses:
            if cs.state is None:
                continue
            if cs.state.waiting:
                return cs.state.waiting.reason
            if cs.state.terminated:
                return cs.state.terminated.reason
        return None

    def get_pod_status(self, namespace: str, pod_name: str) -> dict:
        """
        Returns a report about one pod: phase, failed conditions
        and the state of each container.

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
        pod = self.api.read_namespaced_pod(name=pod_name, namespace=namespace)
        status = pod.status

        return {
            "name": pod.metadata.name,
            "namespace": pod.metadata.namespace,
            # "Running" does not mean that the containers are healthy.
            "phase": status.phase,
            "node": pod.spec.node_name,
            "started_at": str(status.start_time) if status.start_time else None,
            # Conditions are checks like "Ready". Keep only the failed ones.
            "failed_conditions": [
                {"type": c.type, "reason": c.reason, "message": c.message}
                for c in (status.conditions or [])
                if c.status != "True"
            ],
            "containers": [
                self._container_status(cs)
                for cs in (status.container_statuses or [])
            ],
        }

    def _container_status(self, cs) -> dict:
        """Builds a short report about one container from its status object."""
        return {
            "name": cs.name,
            "image": cs.image,
            "ready": cs.ready,
            "restart_count": cs.restart_count,
            "state": self._describe_state(cs.state),
            # The state before the current start. It often shows the real
            # reason of a crash.
            "last_state": self._describe_state(cs.last_state),
        }

    @staticmethod
    def _describe_state(state) -> dict | None:
        """
        Turns a container state into a short dict.

        Kubernetes keeps the state in three fields (running, waiting, terminated),
        and only one of them is set.
        """
        if state is None:
            return None

        if state.running:
            return {"state": "running", "since": str(state.running.started_at)}

        # For example CrashLoopBackOff or ImagePullBackOff.
        if state.waiting:
            return {
                "state": "waiting",
                "reason": state.waiting.reason,
                "message": state.waiting.message,
            }

        # For example OOMKilled with exit code 137.
        if state.terminated:
            t = state.terminated
            return {
                "state": "terminated",
                "reason": t.reason,
                "exit_code": t.exit_code,
                "finished_at": str(t.finished_at),
            }

        # All fields are empty: the container has never stopped before.
        return None
