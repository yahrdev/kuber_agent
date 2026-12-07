from kubernetes import client


class Configuration:
    """
    Reads the settings (configuration) of Kubernetes objects.

    Status shows what is happening NOW (for example "the container was OOMKilled").
    Configuration shows how the object SHOULD work (for example "memory limit is 128Mi").
    Together they help the agent to find the reason of a problem.

    For now it works only with pods. Later we can add deployments here.
    """

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def get_pod_config(self, namespace: str, pod_name: str) -> dict:
        """
        Returns the settings of one pod: how it SHOULD work.

        Returns (example):
            {
                "name": "backend-7d9f8c-x2k4p",
                "namespace": "production",
                "restart_policy": "Always",
                "containers": [
                    {
                        "name": "backend",
                        "image": "registry/backend:1.4.2",
                        "requests": {"cpu": "100m", "memory": "64Mi"},
                        "limits": {"cpu": "500m", "memory": "128Mi"},
                        "ports": [{"port": 8080, "protocol": "TCP"}],
                        "liveness_probe": {
                            "check": "HTTP GET /health on port 8080",
                            "initial_delay_seconds": 5,
                            "period_seconds": 10,
                            "timeout_seconds": 1,
                            "failure_threshold": 3,
                        },
                        "readiness_probe": None,
                        "startup_probe": None,
                        "env_names": ["DATABASE_URL", "LOG_LEVEL"],
                        "env_from": ["backend-secrets"],
                    },
                ],
            }

        "requests", "limits" and the probes are None when they are not set.
        """
        # We use the "spec" part of the pod (the settings), not the "status" part.
        pod = self.api.read_namespaced_pod(name=pod_name, namespace=namespace)
        spec = pod.spec

        return {
            "name": pod.metadata.name,
            "namespace": pod.metadata.namespace,
            # What Kubernetes does when a container stops:
            # "Always" - start it again, "OnFailure" - only after an error, "Never".
            "restart_policy": spec.restart_policy,
            "containers": [self._container_config(c) for c in spec.containers],
        }

    def _container_config(self, container) -> dict:
        """Builds a short report about the settings of ONE container."""
        resources = container.resources

        return {
            "name": container.name,
            "image": container.image,   # which program and which version

            # requests - resources the container is GUARANTEED to get.
            # limits   - the MAXIMUM it can use. Above the memory limit
            #            Kubernetes kills the container (OOMKilled).
            # Example: {"cpu": "500m", "memory": "128Mi"}. None means "not set".
            "requests": resources.requests if resources else None,
            "limits": resources.limits if resources else None,

            # Ports where the program listens for requests.
            "ports": [
                {"port": p.container_port, "protocol": p.protocol}
                for p in (container.ports or [])
            ],

            # Regular checks that Kubernetes runs to see if the program is OK.
            "liveness_probe": self._describe_probe(container.liveness_probe),
            "readiness_probe": self._describe_probe(container.readiness_probe),
            "startup_probe": self._describe_probe(container.startup_probe),

            # Only the NAMES of environment variables, never the values:
            # values can contain passwords and keys, we must not send them to the LLM.
            "env_names": [e.name for e in (container.env or [])],

            # Environment variables can also come from a whole ConfigMap or Secret.
            # We keep only the names of these sources. If such a source does not
            # exist, the container cannot start - this helps to explain that error.
            "env_from": [
                (source.config_map_ref.name if source.config_map_ref else source.secret_ref.name)
                for source in (container.env_from or [])
            ],
        }

    @staticmethod
    def _describe_probe(probe) -> dict | None:
        """
        Turns a probe (a regular health check) into a short dictionary.
        Returns None if this probe is not set for the container.
        """
        if probe is None:
            return None

        # A probe can check the program in one of four ways.
        # Only ONE of them is set, like with container states.
        if probe.http_get:
            check = f"HTTP GET {probe.http_get.path} on port {probe.http_get.port}"
        elif probe.tcp_socket:
            check = f"TCP connection to port {probe.tcp_socket.port}"
        elif probe._exec:
            # The field is called "_exec" (with "_") because "exec"
            # was a reserved word in old Python versions.
            check = "run command: " + " ".join(probe._exec.command or [])
        elif probe.grpc:
            check = f"gRPC check on port {probe.grpc.port}"
        else:
            check = "unknown"

        return {
            "check": check,
            # How many seconds to wait after the start before the first check.
            "initial_delay_seconds": probe.initial_delay_seconds,
            # How often to check (in seconds).
            "period_seconds": probe.period_seconds,
            # How long to wait for an answer before the check fails.
            "timeout_seconds": probe.timeout_seconds,
            # How many failed checks in a row are needed to say "it is broken".
            "failure_threshold": probe.failure_threshold,
        }
