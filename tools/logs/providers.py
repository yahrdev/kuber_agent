from kubernetes import client

from shared.errors import ConfigError
from tools.logs.base_provider import BaseLogger
from tools.logs.kubernetes_logs import KubernetesLogger

LOG_PROVIDERS: dict[str, type[BaseLogger]] = {
    "kubernetes": KubernetesLogger,
}


def get_logger_provider(settings, k8s_client: client.ApiClient) -> BaseLogger:
    """Creates the log provider chosen in settings.kubernetes.logs_provider."""
    provider_name = settings.kubernetes.logs_provider
    provider_class = LOG_PROVIDERS.get(provider_name)
    if provider_class is None:
        raise ConfigError(
            f"Unknown logs provider: '{provider_name}'. "
            f"Available: {', '.join(LOG_PROVIDERS)}"
        )
    return provider_class.from_settings(settings, k8s_client)


