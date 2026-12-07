from kubernetes import client
from tools.logs.base_provider import BaseLogger


class KubernetesLogger(BaseLogger):

    def __init__(self, api_client: client.ApiClient):
        # Shared connection to the cluster. It does NOT belong to the logger:
        # whoever created it is responsible for opening/closing it.
        self.api_client = api_client
        # Lightweight wrapper over api_client - does not open a new connection
        self.api = client.CoreV1Api(api_client)

    @classmethod
    def from_settings(
        cls,
        settings: dict,
        k8s_client: client.ApiClient
    ) -> "KubernetesLogger":
        # Kubernetes logs need nothing but the shared cluster connection
        return cls(k8s_client)



    def get_application_logs(
        self,
        namespace: str,
        pod_name: str,
        container_name: str,
        tail_lines: int = 100
    ) -> str:
        """
        Returns the last lines of the logs of our application
        (one container inside one pod).

        Returns (example) - ONE long string, each log record is on its own line.
        The format of each line depends on the application: plain text or JSON.

            2026-12-03T09:40:01Z INFO  Starting server on port 8080
            2026-12-03T09:40:02Z INFO  Connecting to database...
            2026-12-03T09:40:07Z ERROR Connection to PostgreSQL timed out
            {"time": "2026-12-03T09:40:08Z", "level": "error", "msg": "Shutting down"}

        The string is raw: it is not normalized yet (see base_log_normalizer.py).
        """

        return self.api.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            container=container_name,
            tail_lines=tail_lines
        )


    def get_control_plane_logs(
        self,
        pod_name: str,
        container_name: str,
        tail_lines: int = 100,
        namespace: str = "kube-system"
    ) -> str:
        """
        Returns the last lines of the logs of a Kubernetes system component
        (the "brain" of the cluster): kube-scheduler, kube-apiserver,
        kube-controller-manager, etcd. They run as pods in "kube-system".

        Returns (example) - ONE long string, each log record is on its own line.
        This is the standard Kubernetes log format: level letter (I = info,
        W = warning, E = error), date, time, file name, then the message.

            I1203 09:38:01.512034       1 schedule_one.go:1012] "Unable to schedule pod" pod="production/worker-5f6d7-abcde" err="0/3 nodes are available: 3 Insufficient memory."
            W1203 09:38:05.104511       1 reflector.go:561] failed to list *v1.Pod: the server was unable to return a response in the time allotted

        The string is raw: it is not normalized yet (see base_log_normalizer.py).
        In managed clusters (EKS, GKE, AKS) these pods are often hidden,
        so this method may return an error.
        """

        return self.api.read_namespaced_pod_log(
            name=pod_name,
            namespace=namespace,
            container=container_name,
            tail_lines=tail_lines
        )



    def get_node_logs(
        self,
        node_name: str,
        service_name: str,
        tail_lines: int = 100
    ) -> str:
        """
        Returns the last lines of the logs of a system service on the node
        (the server itself), for example "kubelet" or "containerd".

        Returns (example) - ONE long string in the system journal format:
        date, node name, service name, then the message.

            Dec 03 09:40:12 worker-2 kubelet[1234]: E1203 09:40:12.481920    1234 pod_workers.go:1301] "Error syncing pod, skipping" pod="production/backend-7d9f8c-x2k4p"
            Dec 03 09:40:15 worker-2 kubelet[1234]: I1203 09:40:15.003117    1234 eviction_manager.go:369] "Eviction manager: attempting to reclaim" resourceName="ephemeral-storage"

        The string is raw: it is not normalized yet (see base_log_normalizer.py).
        Works only if the cluster allows reading node logs (a newer Kubernetes
        feature); otherwise this method returns an error.
        """

        return self.api_client.call_api(
            "/api/v1/nodes/{name}/proxy/logs/",
            "GET",
            path_params={"name": node_name},
            query_params=[
                ("query", service_name),
                ("tailLines", tail_lines)
            ],
            response_type="str",
            auth_settings=["BearerToken"],
            _return_http_data_only=True
        )



    def get_audit_logs(
        self,
        tail_lines: int = 100
    ) -> str:
        """
        Audit logs record WHO did WHAT in the cluster
        (for example "user alice deleted deployment backend").

        Returns: nothing - this method always raises NotImplementedError.
        Kubernetes writes audit logs to files on the control plane servers,
        not to the API. We can read them later through Loki or Elasticsearch.
        """

        raise NotImplementedError(
            "Audit logs are not directly available "
            "through the Kubernetes API."
        )

    def close(self):
        # Nothing to close: the logger did not open any connections of its own.
        # The shared api_client is closed by whoever created it (open_agent_tools).
        pass



