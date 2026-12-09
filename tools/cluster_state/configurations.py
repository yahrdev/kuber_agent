from kubernetes import client


class Configuration:
    """
    Reads the configuration of pods: how they should work.

    Status shows what happens now (for example "OOMKilled"), configuration
    shows the settings (for example "memory limit is 128Mi"). Together they
    explain many problems.
    """

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def get_pod_config(self, namespace: str, pod_name: str) -> dict:
        """
        Returns the settings of one pod.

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
        pod = self.api.read_namespaced_pod(name=pod_name, namespace=namespace)
        spec = pod.spec

        return {
            "name": pod.metadata.name,
            "namespace": pod.metadata.namespace,
            # "Always", "OnFailure" or "Never".
            "restart_policy": spec.restart_policy,
            "containers": [self._container_config(c) for c in spec.containers],
        }

    def _container_config(self, container) -> dict:
        """Builds a short report about the settings of ONE container."""
        resources = container.resources

        return {
            "name": container.name,
            "image": container.image,
            # Above the memory limit the container is killed (OOMKilled).
            "requests": resources.requests if resources else None,
            "limits": resources.limits if resources else None,
            "ports": [
                {"port": p.container_port, "protocol": p.protocol}
                for p in (container.ports or [])
            ],
            "liveness_probe": self._describe_probe(container.liveness_probe),
            "readiness_probe": self._describe_probe(container.readiness_probe),
            "startup_probe": self._describe_probe(container.startup_probe),
            # Only the names of environment variables: values can contain secrets
            # and must not be sent to the model.
            "env_names": [e.name for e in (container.env or [])],
            # Names of ConfigMaps and Secrets used as env sources. A missing source
            # stops the container from starting.
            "env_from": [
                (source.config_map_ref.name if source.config_map_ref else source.secret_ref.name)
                for source in (container.env_from or [])
            ],
        }

    @staticmethod
    def _describe_probe(probe) -> dict | None:
        """
        Turns a probe (health check) into a short dict.
        Returns None if the probe is not set.
        """
        if probe is None:
            return None

        # Only one of the four check types is set.
        if probe.http_get:
            check = f"HTTP GET {probe.http_get.path} on port {probe.http_get.port}"
        elif probe.tcp_socket:
            check = f"TCP connection to port {probe.tcp_socket.port}"
        elif probe._exec:  # the client names this field "_exec", not "exec"
            check = "run command: " + " ".join(probe._exec.command or [])
        elif probe.grpc:
            check = f"gRPC check on port {probe.grpc.port}"
        else:
            check = "unknown"

        return {
            "check": check,
            "initial_delay_seconds": probe.initial_delay_seconds,
            "period_seconds": probe.period_seconds,
            "timeout_seconds": probe.timeout_seconds,
            "failure_threshold": probe.failure_threshold,
        }
