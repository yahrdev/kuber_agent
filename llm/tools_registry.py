from typing import Callable

from tools.agent_tools import AgentTools


def build_tool_registry(tools: AgentTools) -> dict[str, Callable]:
    """
    Connects the tool names that the LLM sees (in the tools JSON)
    with the real Python methods.

    The keys MUST be exactly the same as the "name" fields in the tools JSON.
    The parameter names in the JSON "properties" MUST be exactly the same
    as the parameter names of these methods.

    Call it only inside `with open_agent_tools(settings) as tools:`,
    because the methods need an open connection to the cluster.
    """
    # Note: there are no brackets after the method names.
    # We do not CALL the methods here, we only SAVE them to call later.
    # Each saved method already "remembers" its object (self),
    # so later we can call it without the object.
    return {
        # Search: find where an application lives (namespace and kind)
        "find_workloads": tools.search.find_workloads,

        # Status: pods
        "list_pods": tools.pods.list_pods,
        "get_pod_status": tools.pods.get_pod_status,

        # Configuration
        "get_pod_config": tools.configuration.get_pod_config,

        # Events
        "get_events": tools.events.get_events,

        # Status: nodes
        "list_nodes": tools.nodes.list_nodes,
        "get_node_status": tools.nodes.get_node_status,

        # Status: deployments
        "list_deployments": tools.deployments.list_deployments,
        "get_deployment_status": tools.deployments.get_deployment_status,

        # Logs (get_audit_logs is not here: it always raises an error)
        "get_application_logs": tools.logger.get_application_logs,
        "get_control_plane_logs": tools.logger.get_control_plane_logs,
        "get_node_logs": tools.logger.get_node_logs,
    }