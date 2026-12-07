from kubernetes import client


class Deployments:
    """
    Reads information about deployments from Kubernetes.

    A deployment is an "order" for Kubernetes, for example:
    "always keep 3 pods of backend, version 1.4.2".
    Kubernetes creates the pods and watches them. If a pod dies,
    it creates a new one. When we change the version, it replaces
    the old pods with new ones step by step (this is called a "rollout").

    The status of a deployment answers two questions:
    - How many pods did we order, and how many are really ready?
    - Did the update to the new version finish, or is it stuck?
    """

    def __init__(self, k8s_client: client.ApiClient):
        # Deployments are not in CoreV1Api, they are in AppsV1Api.
        # It uses the same connection, it does not open a new one.
        self.api = client.AppsV1Api(k8s_client)

    def list_deployments(self, namespace: str) -> list[dict]:
        """
        Returns a SHORT summary of all deployments in a namespace.
        The agent uses it to quickly see which deployment has a problem.

        Returns (example):
            [
                {"name": "backend", "ready": "1/3", "up_to_date": 3, "rollout": "stuck"},
                {"name": "frontend", "ready": "2/2", "up_to_date": 2, "rollout": "complete"},
            ]

        "ready"      - ready pods / ordered pods.
        "up_to_date" - how many pods already run the NEW version.
        "rollout"    - "complete", "in progress" or "stuck".
        """
        response = self.api.list_namespaced_deployment(namespace=namespace)

        summary = []
        for deployment in response.items:
            counts = self._count_replicas(deployment)
            summary.append({
                "name": deployment.metadata.name,
                "ready": f"{counts['ready']}/{counts['desired']}",
                "up_to_date": counts["updated"],
                "rollout": self._rollout_state(deployment, counts),
            })
        return summary

    def get_deployment_status(self, namespace: str, deployment_name: str) -> dict:
        """
        Returns a detailed report about ONE deployment.

        Returns (example):
            {
                "name": "backend",
                "namespace": "production",
                "replicas": {
                    "desired": 3,
                    "current": 4,
                    "ready": 1,
                    "updated": 2,
                    "available": 1,
                    "unavailable": 2,
                },
                "rollout": "stuck",
                "images": ["registry/backend:1.5.0"],
                "pod_selector": "app=backend",
                "problems": [
                    {
                        "type": "Progressing",
                        "reason": "ProgressDeadlineExceeded",
                        "message": 'ReplicaSet "backend-6b8f9d" has timed out progressing.',
                    },
                ],
            }

        "pod_selector" can be passed to Pods.list_pods(label_selector=...)
        to see the pods of this deployment.
        "problems" is an empty list when everything is OK.
        """
        deployment = self.api.read_namespaced_deployment(
            name=deployment_name,
            namespace=namespace,
        )
        counts = self._count_replicas(deployment)

        return {
            "name": deployment.metadata.name,
            "namespace": deployment.metadata.namespace,

            # desired     - how many pods we ordered.
            # current     - how many pods exist now (during an update it can be
            #               MORE than desired: old and new pods live together).
            # ready       - how many pods are ready to accept requests.
            # updated     - how many pods already run the NEW version.
            # available   - how many pods are ready long enough to be trusted.
            # unavailable - how many ordered pods are missing or not ready.
            "replicas": counts,

            "rollout": self._rollout_state(deployment, counts),

            # Which version(s) the deployment WANTS to run. After a bad update
            # this often shows the version that does not work.
            "images": [c.image for c in deployment.spec.template.spec.containers],

            # The labels that connect the deployment with its pods.
            "pod_selector": self._pod_selector(deployment),

            "problems": self._find_problems(deployment),
        }

    @staticmethod
    def _count_replicas(deployment) -> dict:
        """
        Collects all pod counters of a deployment in one place.
        Kubernetes leaves a counter empty (None) when it is 0,
        so we replace None with 0 to make the numbers easy to compare.
        """
        status = deployment.status
        return {
            "desired": deployment.spec.replicas or 0,
            "current": status.replicas or 0,
            "ready": status.ready_replicas or 0,
            "updated": status.updated_replicas or 0,
            "available": status.available_replicas or 0,
            "unavailable": status.unavailable_replicas or 0,
        }

    @staticmethod
    def _rollout_state(deployment, counts: dict) -> str:
        """
        Turns the counters and conditions into one simple word:
        "stuck", "complete" or "in progress".
        """
        # Kubernetes gives up waiting for an update after some time
        # (10 minutes by default) and writes "ProgressDeadlineExceeded".
        for condition in deployment.status.conditions or []:
            if condition.type == "Progressing" and condition.reason == "ProgressDeadlineExceeded":
                return "stuck"

        # The update is complete when ALL ordered pods run the new version,
        # are ready, and no old pods are left.
        desired = counts["desired"]
        if counts["updated"] == desired and counts["ready"] == desired and counts["current"] == desired:
            return "complete"

        return "in progress"

    @staticmethod
    def _pod_selector(deployment) -> str | None:
        """
        Turns the deployment's labels into a string like "app=backend,tier=api".
        This is the same format that Pods.list_pods() expects.
        """
        labels = deployment.spec.selector.match_labels or {}
        if not labels:
            return None
        return ",".join(f"{key}={value}" for key, value in labels.items())

    @staticmethod
    def _find_problems(deployment) -> list[dict]:
        """
        Returns only the conditions that show a problem.

        A deployment has up to three conditions (yes/no checks):
        - "Available"      - True is GOOD: enough pods are working.
        - "Progressing"    - True is GOOD: the update is moving forward.
        - "ReplicaFailure" - True is BAD: Kubernetes could not create pods
                             (for example, the namespace has no free quota).
        """
        problems = []
        for c in deployment.status.conditions or []:
            # A "True is GOOD" check that is not True.
            good_check_failed = c.type in ("Available", "Progressing") and c.status != "True"
            # A "True is BAD" check that is True.
            failure_reported = c.type == "ReplicaFailure" and c.status == "True"
            if good_check_failed or failure_reported:
                problems.append({"type": c.type, "reason": c.reason, "message": c.message})
        return problems
