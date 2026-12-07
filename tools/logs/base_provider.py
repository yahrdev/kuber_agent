from abc import abstractmethod, ABC

from kubernetes import client


class BaseLogger(ABC):

    @classmethod
    @abstractmethod
    def from_settings(
        cls,
        settings: dict,
        k8s_client: client.ApiClient
    ) -> "BaseLogger":
        """
        Creates the provider from settings.

        Each provider takes only what it needs:
        - KubernetesLogger uses the shared k8s_client;
        - LokiLogger / ElasticLogger will take their URL, token, etc. from settings
          and open their own connection.
        """
        pass

    @abstractmethod
    def get_application_logs(self):
        pass

    @abstractmethod
    def get_control_plane_logs(self):
        pass

    @abstractmethod
    def get_node_logs(self):
        pass

    @abstractmethod
    def get_audit_logs(self):
        pass

    @abstractmethod
    def close(self):
        """
        Closes ONLY the connections the provider opened itself.
        The shared k8s_client must not be closed here - it is not owned by the provider.
        """
        pass
