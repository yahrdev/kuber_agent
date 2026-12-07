from kubernetes import client


class ClusterSearch:
    """
    Finds applications in the whole cluster by a part of their name.

    The user usually says only "loki does not work" and does not know
    the namespace. This class answers the question:
    "Where is loki, and what kind of workload is it?"

    Kubernetes runs applications in three main ways (workload kinds):
    - Deployment  - identical copies that can replace each other (e.g. a website).
    - StatefulSet - copies with fixed names and their own disks (e.g. a database).
    - DaemonSet   - exactly one copy on every node (e.g. a log collector).
    We do not know the kind in advance, so we search in all three.
    """

    def __init__(self, k8s_client: client.ApiClient):
        # Deployments, StatefulSets and DaemonSets all live in AppsV1Api.
        # It uses the same connection, it does not open a new one.
        self.apps = client.AppsV1Api(k8s_client)

    def find_workloads(self, name: str) -> list[dict]:
        """
        Returns all workloads whose name CONTAINS `name` (case does not matter),
        from ALL namespaces.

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

        # Each "..._for_all_namespaces()" call returns an object (not a dict).
        # Its field `.items` is a plain Python list with all the objects.
        # Every object knows its own namespace: obj.metadata.namespace.

        for d in self.apps.list_deployment_for_all_namespaces().items:
            if search in d.metadata.name.lower():
                # Deployment: how many pods are ready / how many we ordered.
                found.append(self._short(
                    "Deployment", d, ready=d.status.ready_replicas, wanted=d.spec.replicas,
                ))

        for s in self.apps.list_stateful_set_for_all_namespaces().items:
            if search in s.metadata.name.lower():
                # StatefulSet: the same counters as a Deployment.
                found.append(self._short(
                    "StatefulSet", s, ready=s.status.ready_replicas, wanted=s.spec.replicas,
                ))

        for ds in self.apps.list_daemon_set_for_all_namespaces().items:
            if search in ds.metadata.name.lower():
                # DaemonSet: we do not order a number of copies,
                # Kubernetes wants one copy per node ("desired_number_scheduled").
                found.append(self._short(
                    "DaemonSet", ds,
                    ready=ds.status.number_ready,
                    wanted=ds.status.desired_number_scheduled,
                ))

        return found

    @staticmethod
    def _short(kind: str, obj, ready: int | None, wanted: int | None) -> dict:
        """
        Makes one short result line for the agent.
        Kubernetes leaves a counter empty (None) when it is 0, so we use `or 0`.
        """
        # The labels that connect the workload with its pods,
        # as a string like "app=loki,component=ingester".
        # The agent can pass it to list_pods(label_selector=...).
        labels = obj.spec.selector.match_labels or {}
        pod_selector = ",".join(f"{key}={value}" for key, value in labels.items()) or None

        return {
            "kind": kind,
            "name": obj.metadata.name,
            "namespace": obj.metadata.namespace,
            "ready": f"{ready or 0}/{wanted or 0}",
            "pod_selector": pod_selector,
        }
