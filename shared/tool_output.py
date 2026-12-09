"""Turns tool results and errors into text for the model.

Used by the MCP server, so every MCP client gets the same output.
"""

import json

from kubernetes.client.exceptions import ApiException


def result_to_text(result, limit: int) -> str:
    """Returns a tool result as text, cut to `limit` characters.

    Strings (logs) are returned as they are, so line breaks stay readable.
    Dicts and lists are returned as JSON.
    """
    if isinstance(result, str):
        if not result:
            return "(no log lines)"
        if len(result) <= limit:
            return result
        # The newest lines and the error are usually at the end of the logs,
        # so we keep the end and drop the first line, which is probably cut.
        text = result[-limit:].split("\n", 1)[-1]
        return (
            f"(cut: the logs were {len(result)} chars, only the last part is shown. "
            f"Ask for fewer lines with tail_lines.)\n{text}"
        )

    # default=str handles values that JSON does not support, for example datetime.
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return text
    return (
        text[:limit]
        + f"\n... (cut: the result was {len(text)} chars, only the first {limit} are shown. "
        f"Ask for less: use namespace, label_selector or object_name.)"
    )


def describe_error(error: Exception) -> str:
    """Returns a short error message for the model, with a hint for Kubernetes errors."""
    if isinstance(error, ApiException):
        message = _kubernetes_message(error)
        if error.status == 404:
            return f"(404) Not Found: {message}. Check the name with a list_... tool."
        if error.status == 403:
            return f"(403) Forbidden: the agent has no permission for this. {message}"
        return f"({error.status}) {error.reason}: {message}"
    return f"{type(error).__name__}: {error}"


def _kubernetes_message(error: ApiException) -> str:
    """Kubernetes puts the useful explanation into the "message" field of the JSON body."""
    try:
        return json.loads(error.body).get("message", error.reason)
    except (TypeError, ValueError, AttributeError):
        return error.reason
