from kubernetes import client


class Deployments:
    """
    Reads deployment information from Kubernetes.

    The status answers two questions:
    - How many pods are desired, and how many are ready?
    - Did the rollout of the new version finish, or is it stuck?
    """

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.AppsV1Api(k8s_client)

    def list_deployments(self, namespace: str) -> list[dict]:
        """
        Returns a short summary of all deployments in a namespace.

        Returns (example):
            [
                {"name": "backend", "ready": "1/3", "up_to_date": 3, "rollout": "stuck"},
                {"name": "frontend", "ready": "2/2", "up_to_date": 2, "rollout": "complete"},
            ]

        "ready"      - ready pods / desired pods.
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
        Returns a detailed report about one deployment.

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

            # During a rollout "current" can be bigger than "desired":
            # old and new pods run at the same time.
            "replicas": counts,
            "rollout": self._rollout_state(deployment, counts),
            # The images the deployment wants to run. After a bad update
            # this often shows the broken version.
            "images": [c.image for c in deployment.spec.template.spec.containers],
            "pod_selector": self._pod_selector(deployment),
            "problems": self._find_problems(deployment),
        }

    @staticmethod
    def _count_replicas(deployment) -> dict:
        """
        Collects all pod counters of a deployment.
        Kubernetes leaves a counter empty (None) when it is 0, so None becomes 0.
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
        Returns the rollout state: "stuck", "complete" or "in progress".
        """
        # Kubernetes stops waiting for a rollout after progressDeadlineSeconds
        # (10 minutes by default).
        for condition in deployment.status.conditions or []:
            if (
                condition.type == "Progressing"
                and condition.reason == "ProgressDeadlineExceeded"
            ):
                return "stuck"

        # Complete: all desired pods run the new version, are ready,
        # and no old pods are left.
        desired = counts["desired"]
        if counts["updated"] == counts["ready"] == counts["current"] == desired:
            return "complete"

        return "in progress"

    @staticmethod
    def _pod_selector(deployment) -> str | None:
        """
        Returns the pod labels as a string like "app=backend,tier=api",
        the format that Pods.list_pods() expects.
        """
        labels = deployment.spec.selector.match_labels or {}
        if not labels:
            return None
        return ",".join(f"{key}={value}" for key, value in labels.items())

    @staticmethod
    def _find_problems(deployment) -> list[dict]:
        """
        Returns only the conditions that show a problem.

        - "Available" and "Progressing": "True" is good.
        - "ReplicaFailure": "True" is bad (Kubernetes could not create pods,
          for example because of a resource quota).
        """
        problems = []
        for c in deployment.status.conditions or []:
            good_check_failed = c.type in ("Available", "Progressing") and c.status != "True"
            failure_reported = c.type == "ReplicaFailure" and c.status == "True"
            if good_check_failed or failure_reported:
                problems.append({"type": c.type, "reason": c.reason, "message": c.message})
        return problems
