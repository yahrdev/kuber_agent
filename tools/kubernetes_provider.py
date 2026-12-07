from contextlib import contextmanager
from typing import Iterator

from kubernetes import client, config
from kubernetes.config.config_exception import ConfigException

from shared.errors import ClusterError


@contextmanager
def kubernetes_client(
    kubeconfig_path: str | None = None,
    context: str | None = None,
) -> Iterator[client.ApiClient]:
    """
    Opens ONE connection to the Kubernetes cluster (ApiClient) and closes it on exit.

    Should be called only once - at the agent's entry point.
    All components (logs, pods, events) receive this api_client
    and create their own lightweight wrappers from it (CoreV1Api, AppsV1Api, ...).

    kubeconfig_path: None = the standard file ~/.kube/config
    context:         None = the current cluster from the kubeconfig
    """
    try:
        api_client = config.new_client_from_config(
            config_file=kubeconfig_path,
            context=context,
        )
    except (ConfigException, FileNotFoundError) as e:
        # No kubeconfig file, or no such context in it.
        # Without a cluster the agent cannot work at all, so we stop here.
        raise ClusterError(f"Cannot load Kubernetes config: {e}") from e

    try:
        yield api_client
    finally:
        api_client.close()
