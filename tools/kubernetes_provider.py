from collections.abc import Iterator
from contextlib import contextmanager

from kubernetes import client, config
from kubernetes.config.config_exception import ConfigException

from shared.errors import ClusterError


@contextmanager
def kubernetes_client(
    kubeconfig_path: str | None = None,
    context: str | None = None,
) -> Iterator[client.ApiClient]:
    """Opens one connection to the cluster and closes it on exit.

    All tools share this client and create light wrappers from it
    (CoreV1Api, AppsV1Api).

    kubeconfig_path: None means ~/.kube/config.
    context: None means the current context from the kubeconfig.
    """
    try:
        api_client = config.new_client_from_config(
            config_file=kubeconfig_path,
            context=context,
        )
    except (ConfigException, FileNotFoundError) as e:
        raise ClusterError(f"Cannot load Kubernetes config: {e}") from e

    # TODO: add a default request timeout. The client has no global timeout setting,
    # so a call to an unreachable cluster can hang. Read the value from config.py.
    try:
        yield api_client
    finally:
        api_client.close()
