from abc import ABC, abstractmethod

from kubernetes import client


class BaseLogger(ABC):
    """Common interface for log providers (Kubernetes API now, Loki or Elasticsearch later)."""

    @classmethod
    @abstractmethod
    def from_settings(cls, settings, k8s_client: client.ApiClient) -> "BaseLogger":
        """Creates the provider. Each provider takes only what it needs:
        KubernetesLogger uses the shared k8s_client, other providers can open
        their own connection with a URL and a token from settings.
        """

    @abstractmethod
    def get_application_logs(
        self, namespace: str, pod_name: str, container_name: str, tail_lines: int = 100
    ) -> str:
        """Returns the last log lines of one container of an application pod."""

    @abstractmethod
    def get_control_plane_logs(
        self,
        pod_name: str,
        container_name: str,
        tail_lines: int = 100,
        namespace: str = "kube-system",
    ) -> str:
        """Returns the last log lines of a Kubernetes system component."""

    @abstractmethod
    def get_node_logs(self, node_name: str, service_name: str, tail_lines: int = 100) -> str:
        """Returns the last log lines of a system service on a node."""

    @abstractmethod
    def close(self) -> None:
        """Closes only the connections the provider opened itself.

        The shared k8s_client is not owned by the provider and must not be closed here.
        """
