tools_schemas = [
  {
    "name": "find_workloads",
    "description": "Searches the WHOLE cluster (all namespaces) for applications whose name contains the given text, case-insensitive. Looks in Deployments, StatefulSets and DaemonSets. For each match returns: kind, name, namespace, ready pods vs wanted pods (e.g. \"0/1\") and pod_selector. Use this FIRST when the user names an application but not its namespace: never guess the namespace. Then pass the namespace to other tools and pod_selector to list_pods as label_selector. Returns an empty list if nothing matches; then try a shorter part of the name (e.g. \"pay\" instead of \"payment service\").",
    "input_schema": {
      "type": "object",
      "properties": {
        "name": {
          "type": "string",
          "description": "Part of the application name, one word, e.g. \"loki\" or \"backend\"."
        }
      },
      "required": ["name"]
    }
  },
  {
    "name": "list_pods",
    "description": "Returns a short summary of all pods in a Kubernetes namespace: name, phase, how many containers are ready, total restarts and the main problem (for example CrashLoopBackOff, ImagePullBackOff, OOMKilled). Use this FIRST when you do not know the exact pod name, to find which pods have problems. Pod names have random suffixes (e.g. backend-7d9f8c-x2k4p), so the user usually does not know them. Then call get_pod_status for a problematic pod. Returns an empty list if there are no pods.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace, e.g. \"production\"."
        },
        "label_selector": {
          "type": "string",
          "description": "Optional label filter, e.g. \"app=backend\" or \"app=backend,tier=api\". Use the pod_selector from get_deployment_status to see the pods of one deployment. Omit to get all pods in the namespace."
        }
      },
      "required": ["namespace"]
    }
  },
  {
    "name": "get_pod_status",
    "description": "Returns a detailed status report about ONE pod: phase, node, start time, failed conditions, and for each container: image, ready flag, restart count, current state and last state. Important: phase \"Running\" does NOT mean the pod is healthy; check the container states. The \"last_state\" field often shows the real reason of a crash (e.g. terminated with reason OOMKilled, exit code 137), while \"state\" may only show waiting/CrashLoopBackOff. Use the container names from this result when calling get_application_logs.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace of the pod."
        },
        "pod_name": {
          "type": "string",
          "description": "Exact pod name, e.g. \"backend-7d9f8c-x2k4p\". Get it from list_pods."
        }
      },
      "required": ["namespace", "pod_name"]
    }
  },
  {
    "name": "get_pod_config",
    "description": "Returns the settings of ONE pod (how it SHOULD work): restart policy and, for each container, image, resource requests and limits (CPU, memory), ports, liveness/readiness/startup probes, names of environment variables (values are never returned) and names of ConfigMaps/Secrets used as environment sources. Use it together with get_pod_status to find the cause of a problem, for example: status says OOMKilled and config says the memory limit is 128Mi; or a liveness probe starts too early and kills a slow-starting container.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace of the pod."
        },
        "pod_name": {
          "type": "string",
          "description": "Exact pod name. Get it from list_pods."
        }
      },
      "required": ["namespace", "pod_name"]
    }
  },
  {
    "name": "get_events",
    "description": "Returns Kubernetes events: short messages that Kubernetes writes about its objects, e.g. failed scheduling (not enough memory on nodes), image pull errors, failed health checks, container restarts. Each event has type, reason, message, the object it is about (e.g. Pod/backend-7d9f8c-x2k4p), how many times it happened and when it was last seen. Kubernetes keeps events only for about 1 hour, so an empty result does NOT prove there were no problems.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace."
        },
        "object_name": {
          "type": "string",
          "description": "Optional. Return only events about the object with this exact name (e.g. a pod name or a deployment name). Omit to get events about all objects in the namespace."
        },
        "only_warnings": {
          "type": "boolean",
          "description": "true (default): only Warning events (problems). false: also Normal events, e.g. Killing, Pulled, Scheduled. Use false when the warnings alone do not explain what happened."
        }
      },
      "required": ["namespace"]
    }
  },
  {
    "name": "list_nodes",
    "description": "Returns a short summary of all nodes (servers) in the cluster: name, ready status (\"True\", \"False\" or \"Unknown\"), whether new pods can be placed on it, and names of current problems (MemoryPressure, DiskPressure, PIDPressure, NetworkUnavailable). Use it when pods are Pending, Evicted, Unknown, or when many pods fail at the same time. Nodes have no namespace. May fail if the agent has no cluster-wide read access.",
    "input_schema": {
      "type": "object",
      "properties": {}
    }
  },
  {
    "name": "get_node_status",
    "description": "Returns a detailed report about ONE node: ready status and message, whether it accepts new pods, problems with reason and message, taints (\"no entry\" signs that block pods, often the reason a pod is stuck in Pending), CPU/memory/pod capacity, allocatable resources and kubelet version. Get the node name from list_nodes or from the \"node\" field of get_pod_status.",
    "input_schema": {
      "type": "object",
      "properties": {
        "node_name": {
          "type": "string",
          "description": "Exact node name, e.g. \"worker-2\"."
        }
      },
      "required": ["node_name"]
    }
  },
  {
    "name": "list_deployments",
    "description": "Returns a short summary of all deployments in a namespace: name, ready pods vs desired pods (e.g. \"1/3\"), how many pods already run the new version, and the rollout state: \"complete\", \"in progress\" or \"stuck\". Use it to find a deployment with missing pods or a failed update, especially when the user says something broke after a deploy.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace."
        }
      },
      "required": ["namespace"]
    }
  },
  {
    "name": "get_deployment_status",
    "description": "Returns a detailed report about ONE deployment: pod counters (desired, current, ready, updated, available, unavailable), rollout state (\"complete\", \"in progress\", \"stuck\"), the image versions it wants to run, a pod_selector string and problems from its conditions (e.g. ProgressDeadlineExceeded). Pass pod_selector to list_pods as label_selector to see the pods of this deployment and find the real cause.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace of the deployment."
        },
        "deployment_name": {
          "type": "string",
          "description": "Exact deployment name, e.g. \"backend\". Get it from list_deployments."
        }
      },
      "required": ["namespace", "deployment_name"]
    }
  },
  {
    "name": "get_application_logs",
    "description": "Returns the last lines of logs of one container of an application pod, as one raw text string (one log record per line; plain text or JSON, depending on the application). Use it to find the error the application itself wrote before it failed. Note: for a container in CrashLoopBackOff these are the logs of the CURRENT start, which may be almost empty.",
    "input_schema": {
      "type": "object",
      "properties": {
        "namespace": {
          "type": "string",
          "description": "Kubernetes namespace of the pod."
        },
        "pod_name": {
          "type": "string",
          "description": "Exact pod name. Get it from list_pods."
        },
        "container_name": {
          "type": "string",
          "description": "Container name inside the pod. Get it from the \"containers\" list of get_pod_status."
        },
        "tail_lines": {
          "type": "integer",
          "minimum": 1,
          "description": "How many last lines to return. Default 100. Ask for more only if needed: more lines cost more tokens."
        }
      },
      "required": ["namespace", "pod_name", "container_name"]
    }
  },
  {
    "name": "get_control_plane_logs",
    "description": "Returns the last lines of logs of a Kubernetes system component (kube-scheduler, kube-apiserver, kube-controller-manager, etcd) as one raw text string in the standard Kubernetes log format (I = info, W = warning, E = error). Use it when the problem looks like it is in the cluster itself, e.g. pods are not scheduled and events do not explain why. In managed clusters (EKS, GKE, AKS) these pods are usually hidden, so this tool may return an error.",
    "input_schema": {
      "type": "object",
      "properties": {
        "pod_name": {
          "type": "string",
          "description": "Exact name of the system pod, e.g. \"kube-scheduler-control-plane\". Get it with list_pods(namespace=\"kube-system\")."
        },
        "container_name": {
          "type": "string",
          "description": "Container name inside the system pod, usually the same as the component name, e.g. \"kube-scheduler\"."
        },
        "tail_lines": {
          "type": "integer",
          "minimum": 1,
          "description": "How many last lines to return. Default 100."
        },
        "namespace": {
          "type": "string",
          "description": "Namespace of the system pods. Default \"kube-system\"."
        }
      },
      "required": ["pod_name", "container_name"]
    }
  },
  {
    "name": "get_node_logs",
    "description": "Returns the last lines of logs of a system service running on a node (the server itself), e.g. \"kubelet\" or \"containerd\", as one raw text string in the system journal format. Use it when a node is NotReady or has pressure problems, or when containers fail to start for reasons not visible in events. Works only if the cluster allows reading node logs; otherwise returns an error.",
    "input_schema": {
      "type": "object",
      "properties": {
        "node_name": {
          "type": "string",
          "description": "Exact node name. Get it from list_nodes or from the \"node\" field of get_pod_status."
        },
        "service_name": {
          "type": "string",
          "description": "System service on the node, e.g. \"kubelet\" or \"containerd\"."
        },
        "tail_lines": {
          "type": "integer",
          "minimum": 1,
          "description": "How many last lines to return. Default 100."
        }
      },
      "required": ["node_name", "service_name"]
    }
  }
]


