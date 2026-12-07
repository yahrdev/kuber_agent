from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator

from tools.cluster_state.configurations import Configuration
from tools.cluster_state.deployments import Deployments
from tools.cluster_state.events import Events
from tools.cluster_state.nodes import Nodes
from tools.cluster_state.pods import Pods
from tools.cluster_state.search import ClusterSearch
from tools.kubernetes_provider import kubernetes_client
from tools.logs.base_provider import BaseLogger
from tools.logs.logs_providers_register import get_logger_provider


@dataclass
class AgentTools:
    """
    A "box" with everything the agent works with.
    You get it only from open_agent_tools() and use its fields with a dot:
    tools.logger, tools.pods, tools.events, tools.nodes,
    tools.deployments, tools.configuration, tools.search.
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
    """
    The only place where we open and close all connections.

    How to use it:
        with open_agent_tools(settings) as tools:
            logs = tools.logger.get_application_logs(...)

    `tools` is what `yield` gives us (the AgentTools box).
    Use `tools` ONLY inside the `with` block:
    after the block ends, the connection is already closed.
    """
    # Open the connection to Kubernetes.
    # When we leave this `with` block, kubernetes_client() closes the connection.
    # Which kubeconfig file and which cluster to use - from config.py.
    with kubernetes_client(
        kubeconfig_path=settings.kuber.kubeconfig_path,
        context=settings.kuber.context,
    ) as k8s:

        # Create the logger.
        # We pass the Kubernetes client (k8s) into get_logger_provider so that
        # if it is a Kubernetes logger, it will use it.
        # Other loggers (e.g. Loki) ignore k8s and open their own connection.
        logger = get_logger_provider(settings, k8s)

        # Pods, events, nodes, deployments, configuration and search use the same
        # k8s client. They do not open anything of their own,
        # so they need no closing.
        pods = Pods(k8s)
        events = Events(k8s)
        nodes = Nodes(k8s)
        deployments = Deployments(k8s)
        configuration = Configuration(k8s)
        search = ClusterSearch(k8s)

        try:
            # We return the dataclass with all the tools inside.
            # yield, not return: yield helps us stay connected to Kubernetes.
            # Why: with `return` the function would finish, Python would leave
            # the `with` block above and the connection would close immediately -
            # the agent would get a logger with a dead connection.
            # `yield` pauses the function INSIDE the `with` block,
            # so the connection stays open while the agent is working.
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
            # If something breaks somewhere, or everything simply finishes,
            # we close the logger.
            # For the Kubernetes logger close() is just `pass`, because we passed
            # the client into it and we keep working with this client:
            # it is used not only for logs (pods and events use it too).
            # The rule: whoever opened the connection closes it.
            # The logger did not open k8s, so the outer `with` closes it right after this.
            logger.close()
