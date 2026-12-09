from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from tools.cluster_state.configurations import Configuration
from tools.cluster_state.deployments import Deployments
from tools.cluster_state.events import Events
from tools.cluster_state.nodes import Nodes
from tools.cluster_state.pods import Pods
from tools.cluster_state.search import ClusterSearch
from tools.kubernetes_provider import kubernetes_client
from tools.logs.base_provider import BaseLogger
from tools.logs.providers import get_logger_provider


@dataclass
class AgentTools:
    """All read-only tools that share one cluster connection.

    Create it only with open_agent_tools().
    """
    logger: BaseLogger
    pods: Pods
    events: Events
    nodes: Nodes
    deployments: Deployments
    configuration: Configuration
    search: ClusterSearch


@contextmanager
def open_agent_tools(settings) -> Iterator[AgentTools]:
    """Opens the cluster connection and closes it when the `with` block ends.

        with open_agent_tools(settings) as tools:
            logs = tools.logger.get_application_logs(...)

    Use `tools` only inside the `with` block.
    """
    with kubernetes_client(
        kubeconfig_path=settings.kubernetes.kubeconfig_path,
        context=settings.kubernetes.context,
    ) as k8s:
        logger = get_logger_provider(settings, k8s)
        # These classes only wrap the shared client, so they need no closing.
        pods = Pods(k8s)
        events = Events(k8s)
        nodes = Nodes(k8s)
        deployments = Deployments(k8s)
        configuration = Configuration(k8s)
        search = ClusterSearch(k8s)

        try:
            yield AgentTools(
                logger=logger,
                pods=pods,
                events=events,
                nodes=nodes,
                deployments=deployments,
                configuration=configuration,
                search=search,
            )
        finally:
            # The logger closes only the connections it opened itself.
            # The shared k8s client is closed by kubernetes_client().
            logger.close()
