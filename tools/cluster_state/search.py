from kubernetes import client


class ClusterSearch:
    """
    Finds applications in all namespaces by a part of their name.

    Users often say only "loki does not work" without a namespace.
    The workload kind is not known in advance, so we search in
    Deployments, StatefulSets and DaemonSets.
    """

    def __init__(self, k8s_client: client.ApiClient):
        self.apps = client.AppsV1Api(k8s_client)

    def find_workloads(self, name: str) -> list[dict]:
        """
        Returns all workloads whose name contains `name` (case-insensitive),
        from all namespaces.

        Returns (example for name="loki"):
            [
                {"kind": "StatefulSet", "name": "loki", "namespace": "monitoring",
                 "ready": "0/1", "pod_selector": "app=loki"},
                {"kind": "Deployment", "name": "loki-gateway", "namespace": "monitoring",
                 "ready": "1/1", "pod_selector": "app=loki-gateway"},
            ]

        Returns an empty list if nothing is found.
        """
        search = name.strip().lower()
        found = []

        for d in self.apps.list_deployment_for_all_namespaces().items:
            if search in d.metadata.name.lower():
                found.append(self._short(
                    "Deployment", d, ready=d.status.ready_replicas, wanted=d.spec.replicas,
                ))

        for s in self.apps.list_stateful_set_for_all_namespaces().items:
            if search in s.metadata.name.lower():
                found.append(self._short(
                    "StatefulSet", s, ready=s.status.ready_replicas, wanted=s.spec.replicas,
                ))

        for ds in self.apps.list_daemon_set_for_all_namespaces().items:
            if search in ds.metadata.name.lower():
                # A DaemonSet has no replicas: it wants one pod per node.
                found.append(self._short(
                    "DaemonSet", ds,
                    ready=ds.status.number_ready,
                    wanted=ds.status.desired_number_scheduled,
                ))

        return found

    @staticmethod
    def _short(kind: str, obj, ready: int | None, wanted: int | None) -> dict:
        """
        Builds one search result. Kubernetes leaves a counter empty (None)
        when it is 0, so we use `or 0`.
        """
        # A string like "app=loki,component=ingester" for list_pods(label_selector=...).
        labels = obj.spec.selector.match_labels or {}
        pod_selector = ",".join(f"{key}={value}" for key, value in labels.items()) or None

        return {
            "kind": kind,
            "name": obj.metadata.name,
            "namespace": obj.metadata.namespace,
            "ready": f"{ready or 0}/{wanted or 0}",
            "pod_selector": pod_selector,
        }
