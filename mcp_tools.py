import logging
from typing import Callable

from mcp.server.mcpserver import Context
from mcp.server.mcpserver.exceptions import ToolError

from config import settings
from shared.tool_output import describe_error, result_to_text
from tools.agent_tools import AgentTools

log = logging.getLogger(__name__)


# How every tool here works:
# - The parameters that the MODEL fills in come first.
# - `ctx: Context` is filled in by the MCP library, the model does not see it.
#   It goes BEFORE the optional parameters (with "= ..."),
#   because Python wants optional parameters at the end.
# - `ctx.request_context.lifespan_context` is the AgentTools box
#   that lifespan() in mcp_server.py gave us with `yield`.
# - The docstring is what the model reads to decide when to use the tool.
# - Every tool calls the real function through _run() (see below),
#   so the result is cut if it is too long and errors are short and clear.


def _run(function: Callable, *args) -> str:
    """
    Calls one function from tools/ and turns its answer into text for the model.

    - Too long results are cut (the same rules as in the agent:
      logs keep the end, JSON keeps the beginning).
    - If the function fails, we raise ToolError with a short clear message.
      Why ToolError: for any OTHER error the MCP library hides the text
      and the model sees only "Error executing tool ...", so it cannot
      understand what went wrong and try another way.
    """
    try:
        result = function(*args)
    except Exception as error:
        # For the developer: the full error with the traceback, in agent.log.
        log.exception("Tool %s failed. Input: %s", function.__name__, args)
        # For the model: a short message, e.g. "(404) Not Found: ...".
        raise ToolError(describe_error(error)) from error
    return result_to_text(result, settings.llm.max_tool_result_chars)


# ---------------------------------------------------------------------------
# Search: find where an application lives (namespace and kind)
# ---------------------------------------------------------------------------

def find_workloads(name: str, ctx: Context) -> str:
    """
    Searches the WHOLE cluster (all namespaces) for applications whose name
    contains the given text, case-insensitive. Looks in Deployments,
    StatefulSets and DaemonSets. For each match returns: kind, name, namespace,
    ready pods vs wanted pods (e.g. "0/1") and pod_selector.
    Use this FIRST when the user names an application but not its namespace:
    never guess the namespace. Then pass the namespace to other tools and
    pod_selector to list_pods as label_selector.
    Returns an empty list if nothing matches; then try a shorter part of the
    name (e.g. "pay" instead of "payment service").

    name: part of the application name, one word, e.g. "loki" or "backend".
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.search.find_workloads, name)


# ---------------------------------------------------------------------------
# Pods
# ---------------------------------------------------------------------------

def list_pods(namespace: str, ctx: Context, label_selector: str | None = None) -> str:
    """
    Returns a short summary of all pods in a Kubernetes namespace:
    name, phase, how many containers are ready, total restarts
    and the main problem (for example CrashLoopBackOff, ImagePullBackOff, OOMKilled).
    Use this FIRST when you do not know the exact pod name,
    to find which pods have problems. Pod names have random suffixes
    (e.g. backend-7d9f8c-x2k4p), so the user usually does not know them.
    Then call get_pod_status for a problematic pod. Returns an empty list
    if there are no pods.

    namespace: Kubernetes namespace, e.g. "production".
    label_selector: optional label filter, e.g. "app=backend" or
        "app=backend,tier=api". Use pod_selector from find_workloads or
        get_deployment_status to see the pods of one application.
        Omit it to get all pods in the namespace.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.pods.list_pods, namespace, label_selector)


def get_pod_status(namespace: str, pod_name: str, ctx: Context) -> str:
    """
    Returns a detailed status report about ONE pod: phase, node, start time,
    failed conditions, and for each container: image, ready flag,
    restart count, current state and last state.
    Important: phase "Running" does NOT mean the pod is healthy; check the
    container states. The "last_state" field often shows the real reason of
    a crash (e.g. terminated with reason OOMKilled, exit code 137), while
    "state" may only show waiting/CrashLoopBackOff.
    Use the container names from this result when calling get_application_logs.

    namespace: Kubernetes namespace of the pod.
    pod_name: exact pod name, e.g. "backend-7d9f8c-x2k4p". Get it from list_pods.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.pods.get_pod_status, namespace, pod_name)


def get_pod_config(namespace: str, pod_name: str, ctx: Context) -> str:
    """
    Returns the settings of ONE pod (how it SHOULD work): restart policy and,
    for each container, image, resource requests and limits (CPU, memory),
    ports, liveness/readiness/startup probes, names of environment variables
    (values are never returned) and names of ConfigMaps/Secrets used as
    environment sources.
    Use it together with get_pod_status to find the cause of a problem,
    for example: status says OOMKilled and config says the memory limit is
    128Mi; or a liveness probe starts too early and kills a slow-starting
    container.

    namespace: Kubernetes namespace of the pod.
    pod_name: exact pod name. Get it from list_pods.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.configuration.get_pod_config, namespace, pod_name)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

def get_events(
    namespace: str,
    ctx: Context,
    object_name: str | None = None,
    only_warnings: bool = True,
) -> str:
    """
    Returns Kubernetes events: short messages that Kubernetes writes about
    its objects, e.g. failed scheduling (not enough memory on nodes),
    image pull errors, failed health checks, container restarts.
    Each event has type, reason, message, the object it is about
    (e.g. Pod/backend-7d9f8c-x2k4p), how many times it happened and when it
    was last seen. Kubernetes keeps events only for about 1 hour, so an empty
    result does NOT prove there were no problems.

    namespace: Kubernetes namespace.
    object_name: optional. Return only events about the object with this
        exact name (e.g. a pod name or a deployment name). Omit it to get
        events about all objects in the namespace.
    only_warnings: true (default): only Warning events (problems).
        false: also Normal events, e.g. Killing, Pulled, Scheduled.
        Use false when the warnings alone do not explain what happened.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.events.get_events, namespace, object_name, only_warnings)


# ---------------------------------------------------------------------------
# Nodes
# ---------------------------------------------------------------------------

def list_nodes(ctx: Context) -> str:
    """
    Returns a short summary of all nodes (servers) in the cluster: name,
    ready status ("True", "False" or "Unknown"), whether new pods can be
    placed on it, and names of current problems (MemoryPressure,
    DiskPressure, PIDPressure, NetworkUnavailable).
    Use it when pods are Pending, Evicted, Unknown, or when many pods fail
    at the same time. Nodes have no namespace. May fail if there is no
    cluster-wide read access.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.nodes.list_nodes)


def get_node_status(node_name: str, ctx: Context) -> str:
    """
    Returns a detailed report about ONE node: ready status and message,
    whether it accepts new pods, problems with reason and message,
    taints ("no entry" signs that block pods, often the reason a pod is
    stuck in Pending), CPU/memory/pod capacity, allocatable resources and
    kubelet version.

    node_name: exact node name, e.g. "worker-2". Get it from list_nodes or
        from the "node" field of get_pod_status.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.nodes.get_node_status, node_name)


# ---------------------------------------------------------------------------
# Deployments
# ---------------------------------------------------------------------------

def list_deployments(namespace: str, ctx: Context) -> str:
    """
    Returns a short summary of all deployments in a namespace: name,
    ready pods vs desired pods (e.g. "1/3"), how many pods already run the
    new version, and the rollout state: "complete", "in progress" or "stuck".
    Use it to find a deployment with missing pods or a failed update,
    especially when the user says something broke after a deploy.

    namespace: Kubernetes namespace.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.deployments.list_deployments, namespace)


def get_deployment_status(namespace: str, deployment_name: str, ctx: Context) -> str:
    """
    Returns a detailed report about ONE deployment: pod counters (desired,
    current, ready, updated, available, unavailable), rollout state
    ("complete", "in progress", "stuck"), the image versions it wants to run,
    a pod_selector string and problems from its conditions
    (e.g. ProgressDeadlineExceeded).
    Pass pod_selector to list_pods as label_selector to see the pods of this
    deployment and find the real cause.

    namespace: Kubernetes namespace of the deployment.
    deployment_name: exact deployment name, e.g. "backend".
        Get it from list_deployments.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.deployments.get_deployment_status, namespace, deployment_name)


# ---------------------------------------------------------------------------
# Logs (get_audit_logs is not here: it always raises an error)
# ---------------------------------------------------------------------------

def get_application_logs(
    namespace: str,
    pod_name: str,
    container_name: str,
    ctx: Context,
    tail_lines: int = 100,
) -> str:
    """
    Returns the last lines of logs of one container of an application pod,
    as one raw text string (one log record per line; plain text or JSON,
    depending on the application). Use it to find the error the application
    itself wrote before it failed.
    Note: for a container in CrashLoopBackOff these are the logs of the
    CURRENT start, which may be almost empty.

    namespace: Kubernetes namespace of the pod.
    pod_name: exact pod name. Get it from list_pods.
    container_name: container name inside the pod. Get it from the
        "containers" list of get_pod_status.
    tail_lines: how many last lines to return. Default 100. Ask for more
        only if needed: more lines cost more tokens.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.logger.get_application_logs, namespace, pod_name, container_name, tail_lines)


def get_control_plane_logs(
    pod_name: str,
    container_name: str,
    ctx: Context,
    tail_lines: int = 100,
    namespace: str = "kube-system",
) -> str:
    """
    Returns the last lines of logs of a Kubernetes system component
    (kube-scheduler, kube-apiserver, kube-controller-manager, etcd) as one
    raw text string in the standard Kubernetes log format
    (I = info, W = warning, E = error).
    Use it when the problem looks like it is in the cluster itself, e.g. pods
    are not scheduled and events do not explain why. In managed clusters
    (EKS, GKE, AKS) these pods are usually hidden, so this tool may return
    an error.

    pod_name: exact name of the system pod, e.g. "kube-scheduler-control-plane".
        Get it with list_pods(namespace="kube-system").
    container_name: container name inside the system pod, usually the same as
        the component name, e.g. "kube-scheduler".
    tail_lines: how many last lines to return. Default 100.
    namespace: namespace of the system pods. Default "kube-system".
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.logger.get_control_plane_logs, pod_name, container_name, tail_lines, namespace)


def get_node_logs(
    node_name: str,
    service_name: str,
    ctx: Context,
    tail_lines: int = 100,
) -> str:
    """
    Returns the last lines of logs of a system service running on a node
    (the server itself), e.g. "kubelet" or "containerd", as one raw text
    string in the system journal format.
    Use it when a node is NotReady or has pressure problems, or when
    containers fail to start for reasons not visible in events.
    Works only if the cluster allows reading node logs; otherwise returns
    an error.

    node_name: exact node name. Get it from list_nodes or from the "node"
        field of get_pod_status.
    service_name: system service on the node, e.g. "kubelet" or "containerd".
    tail_lines: how many last lines to return. Default 100.
    """
    tools: AgentTools = ctx.request_context.lifespan_context
    return _run(tools.logger.get_node_logs, node_name, service_name, tail_lines)


# All tools of the server, in one list.
# mcp_server.py puts every function from this list on the "menu".
# Wrote a new tool above? Add it here too, or the model will not see it.
ALL_TOOLS = [
    find_workloads,
    list_pods,
    get_pod_status,
    get_pod_config,
    get_events,
    list_nodes,
    get_node_status,
    list_deployments,
    get_deployment_status,
    get_application_logs,
    get_control_plane_logs,
    get_node_logs,
]
