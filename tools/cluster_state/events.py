from kubernetes import client


class Events:

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def get_events(
        self,
        namespace: str,
        object_name: str | None = None,
        only_warnings: bool = True,
    ) -> list[dict]:
        """
        Returns Kubernetes events: short messages that Kubernetes itself writes
        about its objects (pods, deployments, nodes...).
        For example: "the image could not be downloaded", "the container was restarted".

        object_name   - show events only about this object (for example a pod name).
        only_warnings - True: only problems ("Warning"), False: also normal events.

        Returns (example):
            [
                {
                    "type": "Warning",
                    "reason": "BackOff",
                    "message": "Back-off restarting failed container backend in pod backend-7d9f8c-x2k4p",
                    "object": "Pod/backend-7d9f8c-x2k4p",
                    "count": 12,
                    "last_seen": "2026-12-03 09:40:15+00:00",
                },
                {
                    "type": "Warning",
                    "reason": "FailedScheduling",
                    "message": "0/3 nodes are available: 3 Insufficient memory.",
                    "object": "Pod/worker-5f6d7-abcde",
                    "count": 3,
                    "last_seen": "2026-12-03 09:38:02+00:00",
                },
            ]

        Kubernetes keeps events only for about 1 hour. An empty list does NOT
        always mean "no problems" - the events may already be deleted.
        """

        # Ask Kubernetes to filter on ITS side - so it doesn't send us everything
        selectors = []
        if object_name:
            selectors.append(f"involvedObject.name={object_name}")
        if only_warnings:
            selectors.append("type=Warning")

        response = self.api.list_namespaced_event(
            namespace=namespace,
            field_selector=",".join(selectors) or None,
        )

        # Keep only what the LLM actually needs
        return [
            {
                "type": e.type,
                "reason": e.reason,
                "message": e.message,
                "object": f"{e.involved_object.kind}/{e.involved_object.name}",
                "count": e.count,
                "last_seen": str(e.last_timestamp or e.event_time),
            }
            for e in response.items
        ]