from kubernetes import client

from tools.logs.base_provider import BaseLogger


class KubernetesLogger(BaseLogger):
    """Reads logs directly from the Kubernetes API."""

    def __init__(self, api_client: client.ApiClient):
        # The shared cluster connection. It is closed by whoever created it.
        self.api_client = api_client
        self.api = client.CoreV1Api(api_client)

    @classmethod
    def from_settings(cls, settings, k8s_client: client.ApiClient) -> "KubernetesLogger":
        return cls(k8s_client)

    def get_application_logs(
        self,
        namespace: str,
        pod_name: str,
        container_name: str,
        tail_lines: int = 100,
    ) -> str:
        """
        Returns the last log lines of one container as one string.
        The format of each line depends on the application (plain text or JSON):

            2026-12-03T09:40:01Z INFO  Starting server on port 8080
            2026-12-03T09:40:07Z ERROR Connection to PostgreSQL timed out
            {"time": "2026-12-03T09:40:08Z", "level": "error", "msg": "Shutting down"}
        """
        return self.api.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            container=container_name,
            tail_lines=tail_lines,
        )

    def get_control_plane_logs(
        self,
        pod_name: str,
        container_name: str,
        tail_lines: int = 100,
        namespace: str = "kube-system",
    ) -> str:
        """
        Returns the last log lines of a system component (kube-scheduler,
        kube-apiserver, kube-controller-manager, etcd) in the standard
        Kubernetes format (I = info, W = warning, E = error):

            I1203 09:38:01.512034  1 schedule_one.go:1012] "Unable to schedule pod"
                pod="production/worker-5f6d7-abcde" err="0/3 nodes are available"

        In managed clusters (EKS, GKE, AKS) these pods are often hidden,
        so this call may fail.
        """
        return self.api.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            container=container_name,
            tail_lines=tail_lines,
        )

    def get_node_logs(self, node_name: str, service_name: str, tail_lines: int = 100) -> str:
        """
        Returns the last log lines of a system service on a node
        (for example "kubelet" or "containerd") in the system journal format:

            Dec 03 09:40:12 worker-2 kubelet[1234]: E1203 09:40:12.481920  1234
                pod_workers.go:1301] "Error syncing pod, skipping"

        Works only if the cluster allows reading node logs.
        """
        return self.api_client.call_api(
            "/api/v1/nodes/{name}/proxy/logs/",
            "GET",
            path_params={"name": node_name},
            query_params=[("query", service_name), ("tailLines", tail_lines)],
            response_type="str",
            auth_settings=["BearerToken"],
            _return_http_data_only=True,
        )

    def close(self) -> None:
        # Nothing to close: this provider does not open its own connections.
        pass
