from kubernetes import client


class Events:
    """Reads Kubernetes events."""

    def __init__(self, k8s_client: client.ApiClient):
        self.api = client.CoreV1Api(k8s_client)

    def get_events(
        self,
        namespace: str,
        object_name: str | None = None,
        only_warnings: bool = True,
    ) -> list[dict]:
        """
        Returns events: short messages that Kubernetes writes about its objects,
        for example "image pull failed" or "container restarted".

        object_name   - return only events about this object (for example a pod name).
        only_warnings - True: only "Warning" events, False: also "Normal" events.

        Returns (example):
            [
                {
                    "type": "Warning",
                    "reason": "BackOff",
                    "message": "Back-off restarting failed container backend ...",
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

        Kubernetes keeps events for about 1 hour, so an empty list does not
        always mean "no problems".
        """
        # Kubernetes filters on its side, so we do not download everything.
        selectors = []
        if object_name:
            selectors.append(f"involvedObject.name={object_name}")
        if only_warnings:
            selectors.append("type=Warning")

        response = self.api.list_namespaced_event(
            namespace=namespace,
            field_selector=",".join(selectors) or None,
        )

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
