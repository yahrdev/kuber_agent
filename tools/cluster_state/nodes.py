from kubernetes import client


# For these conditions "True" means a PROBLEM.
# Be careful: for the "Ready" condition it is the opposite - "True" means OK.
PROBLEM_CONDITIONS = {"MemoryPressure", "DiskPressure", "PIDPressure", "NetworkUnavailable"}


class Nodes:
    """
    Reads information about nodes from Kubernetes.

    A node is one server (a real or a virtual computer) in the cluster.
    Pods live on nodes. If a node has a problem, all its pods can suffer.

    Nodes do not belong to any namespace - they belong to the whole cluster.
    That is why the methods below have no "namespace" parameter.
    """

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def list_nodes(self) -> list[dict]:
        """
        Returns a SHORT summary of all nodes in the cluster.
        The agent uses it to quickly see if any node has a problem.

        Returns (example):
            [
                {"name": "worker-1", "ready": "True", "schedulable": True, "problems": []},
                {"name": "worker-2", "ready": "True", "schedulable": True, "problems": ["DiskPressure"]},
                {"name": "worker-3", "ready": "Unknown", "schedulable": True, "problems": []},
            ]

        "ready" is a string: "True", "False" or "Unknown".
        """
        response = self.api.list_node()

        return [
            {
                "name": node.metadata.name,
                # "True" - the node works, "False" - it is broken,
                # "Unknown" - the node stopped sending reports (often it is down).
                "ready": self._ready_status(node),
                # False means somebody closed the node for maintenance:
                # Kubernetes will not put NEW pods on it.
                "schedulable": not node.spec.unschedulable,
                # Only the names of the problems, for example ["DiskPressure"].
                "problems": [p["type"] for p in self._find_problems(node)],
            }
            for node in response.items
        ]

    def get_node_status(self, node_name: str) -> dict:
        """
        Returns a detailed report about ONE node:
        is it working, what problems it has and how many resources it has.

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
            # The explanation from Kubernetes, useful when the node is NOT ready.
            "ready_message": ready.message if ready else None,
            "schedulable": not node.spec.unschedulable,

            # Problems with their reason and message, not only the names.
            "problems": self._find_problems(node),

            # Taints are "no entry" signs on the node. Kubernetes will not put
            # a pod on this node unless the pod is allowed to ignore the sign.
            # Kubernetes also adds them by itself, for example when the disk is full.
            # They often explain why a pod is stuck in "Pending".
            "taints": [
                {"key": t.key, "effect": t.effect}
                for t in (node.spec.taints or [])
            ],

            # All resources of the server.
            "capacity": self._pick_resources(node.status.capacity),
            # Resources that pods can really use (a part is kept for the system).
            "allocatable": self._pick_resources(node.status.allocatable),

            # The Kubernetes version on this node. Different versions on
            # different nodes can sometimes explain strange problems.
            "kubelet_version": node.status.node_info.kubelet_version,
        }

    @staticmethod
    def _find_condition(node, condition_type: str):
        """Finds one condition by its name (for example "Ready"). Returns None if there is no such condition."""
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
        Kubernetes gives many resource types. We keep only the main ones:
        CPU, memory and the maximum number of pods on this node.
        """
        resources = resources or {}
        return {
            "cpu": resources.get("cpu"),         # e.g. "4" (4 CPU cores)
            "memory": resources.get("memory"),   # e.g. "16314660Ki" (about 16 GB)
            "pods": resources.get("pods"),       # e.g. "110"
        }
