from kubernetes import client

# For these conditions "True" means a problem (for "Ready" it is the opposite).
PROBLEM_CONDITIONS = {"MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable"}


class Nodes:
    """Reads node information from Kubernetes. Nodes have no namespace."""

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def list_nodes(self) -> list[dict]:
        """
        Returns a short summary of all nodes in the cluster.

        Returns (example):
            [
                {"name": "worker-1", "ready": "True", "schedulable": True, "problems": []},
                {"name": "worker-2", "ready": "True", "schedulable": True,
                 "problems": ["DiskPressure"]},
                {"name": "worker-3", "ready": "Unknown", "schedulable": True, "problems": []},
            ]

        "ready" is a string: "True", "False" or "Unknown".
        """
        response = self.api.list_node()

        return [
            {
                "name": node.metadata.name,
                # "Unknown" means the node stopped sending reports (often it is down).
                "ready": self._ready_status(node),
                # False: the node is cordoned, new pods are not placed on it.
                "schedulable": not node.spec.unschedulable,
                "problems": [p["type"] for p in self._find_problems(node)],
            }
            for node in response.items
        ]

    def get_node_status(self, node_name: str) -> dict:
        """
        Returns a detailed report about one node: readiness, problems and resources.

        Returns (example):
            {
                "name": "worker-2",
                "ready": "True",
                "ready_message": "kubelet is posting ready status",
                "schedulable": True,
                "problems": [
                    {
                        "type": "DiskPressure",
                        "reason": "KubeletHasDiskPressure",
                        "message": "kubelet has disk pressure",
                    },
                ],
                "taints": [{"key": "node.kubernetes.io/disk-pressure", "effect": "NoSchedule"}],
                "capacity": {"cpu": "4", "memory": "16314660Ki", "pods": "110"},
                "allocatable": {"cpu": "3920m", "memory": "15188260Ki", "pods": "110"},
                "kubelet_version": "v1.31.2",
            }

        "problems" and "taints" are empty lists when there is nothing to report.
        """
        node = self.api.read_node(name=node_name)
        ready = self._find_condition(node, "Ready")

        return {
            "name": node.metadata.name,
            "ready": ready.status if ready else "Unknown",
            "ready_message": ready.message if ready else None,
            "schedulable": not node.spec.unschedulable,
            "problems": self._find_problems(node),
            # Taints block pods that do not tolerate them. Kubernetes also adds
            # them itself (for example on disk pressure). They often explain
            # why a pod is stuck in Pending.
            "taints": [
                {"key": t.key, "effect": t.effect}
                for t in (node.spec.taints or [])
            ],
            "capacity": self._pick_resources(node.status.capacity),
            # The part of capacity that pods can use.
            "allocatable": self._pick_resources(node.status.allocatable),
            "kubelet_version": node.status.node_info.kubelet_version,
        }

    @staticmethod
    def _find_condition(node, condition_type: str):
        """Returns the condition with this type (for example "Ready") or None."""
        for condition in node.status.conditions or []:
            if condition.type == condition_type:
                return condition
        return None

    @staticmethod
    def _ready_status(node) -> str:
        """Returns "True", "False" or "Unknown" for the Ready condition."""
        ready = Nodes._find_condition(node, "Ready")
        return ready.status if ready else "Unknown"

    @staticmethod
    def _find_problems(node) -> list[dict]:
        """Returns only the conditions that show a real problem right now."""
        return [
            {"type": c.type, "reason": c.reason, "message": c.message}
            for c in (node.status.conditions or [])
            if c.type in PROBLEM_CONDITIONS and c.status == "True"
        ]

    @staticmethod
    def _pick_resources(resources: dict | None) -> dict:
        """
        Keeps only the main resources: CPU, memory and the max number of pods.
        """
        resources = resources or {}
        return {
            "cpu": resources.get("cpu"),         # e.g. "4" (4 CPU cores)
            "memory": resources.get("memory"),   # e.g. "16314660Ki" (about 16 GB)
            "pods": resources.get("pods"),       # e.g. "110"
        }
