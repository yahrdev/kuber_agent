from kubernetes import client

from shared.errors import ConfigError
from tools.logs.kuber.kubernetes_logs import KubernetesLogger
from tools.logs.base_provider import BaseLogger

loggers = {"kubernetes": KubernetesLogger}


DEFAULT_PROVIDER = "kubernetes"


def get_logger_provider(settings, k8s_client: client.ApiClient) -> BaseLogger:
    # settings is our Settings object from config.py (not a dict),
    # so we read the value with dots, not with .get().
    provider_name = settings.kuber.logs_provider or DEFAULT_PROVIDER
    provider_class = loggers.get(provider_name)
    if provider_class is None:
        raise ConfigError(
            f"Unknown logger provider: '{provider_name}'. "
            f"Available: {', '.join(loggers)}"
        )
    # Each provider decides for itself what it needs from settings / k8s_client
    return provider_class.from_settings(settings, k8s_client)


