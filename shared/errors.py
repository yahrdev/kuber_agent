class AppError(Exception):
    """Base class for all expected errors. main.py catches this one."""


class ConfigError(AppError):
    """Wrong settings: no API key, unknown model, unknown log provider."""


class ClusterError(AppError):
    """The cluster cannot be used at all: no kubeconfig, wrong context.

    An error in one tool call (for example "pod not found") is not a ClusterError:
    it goes back to the model as a tool result, so the model can try another way.
    """


class LLMError(AppError):
    """Any problem with the Claude API."""


class LLMUnavailableError(LLMError):
    """The API is temporarily unavailable: no connection, rate limit, server error."""


class LLMBadAnswerError(LLMError):
    """The model answered, but the answer cannot be used (for example, it was cut off)."""
