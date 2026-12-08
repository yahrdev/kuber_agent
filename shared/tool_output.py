# shared/tool_output.py
#
# Turns what a tool gave us into text for the model.
# Used by BOTH the agent (llm/anthropic_agent.py) and the MCP server (mcp_tools.py),
# so the model gets the same results in both places.

import json

from kubernetes.client.exceptions import ApiException


def result_to_text(result, limit: int) -> str:
    """
    The model gets tool results as text.
    Logs are already a string - we give them as they are, so the line breaks stay.
    Dicts and lists we turn into JSON text.
    Too long results are cut to `limit` characters
    (settings.llm.max_tool_result_chars in config.py).
    """
    # Logs: cut the TOP (old lines) and keep the BOTTOM,
    # because the newest lines (and the error) are at the bottom.
    if isinstance(result, str):
        if not result:
            # An empty string can confuse the model, so we say it clearly.
            return "(no log lines)"
        if len(result) <= limit:
            return result
        # [-limit:] = the LAST `limit` characters.
        text = result[-limit:]
        # The first line is probably cut in the middle - drop it.
        text = text.split("\n", 1)[-1]
        return (f"(cut: the logs were {len(result)} chars, only the last part is shown. "
                f"Ask for fewer lines with tail_lines.)\n" + text)

    # Lists and dicts: FIRST turn them into text, THEN measure and cut.
    # (len() of a list counts items, not characters, so we cannot cut before.)
    # default=str turns things JSON cannot handle (for example dates) into strings.
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return text
    # JSON is not sorted by time, so we keep the BEGINNING here.
    return (text[:limit]
            + f"\n... (cut: the result was {len(text)} chars, only the first {limit} are shown. "
              f"Ask for less: use namespace, label_selector or object_name.)")


def describe_error(error: Exception) -> str:
    """
    Turns an error into a short, clear message for the model.
    For Kubernetes errors we add a hint about what to do next.
    """
    if isinstance(error, ApiException):
        message = _kubernetes_message(error)
        if error.status == 404:
            return f"(404) Not Found: {message}. Check the name with a list_... tool."
        if error.status == 403:
            return f"(403) Forbidden: the agent has no permission for this. {message}"
        return f"({error.status}) {error.reason}: {message}"

    # Any other error: its type and text,
    # for example "TypeError: missing argument 'pod_name'".
    return f"{type(error).__name__}: {error}"


def _kubernetes_message(error: ApiException) -> str:
    """
    Kubernetes puts the useful explanation inside the error body (JSON),
    in the "message" field. If we cannot read it, we use the short reason.
    """
    try:
        return json.loads(error.body).get("message", error.reason)
    except (TypeError, ValueError, AttributeError):
        return error.reason
