# shared/errors.py
#
# Our own error types for the whole agent.
# They all come from ONE base class (AppError), so the entry point
# can catch every "expected" problem with one line: except AppError.


class AppError(Exception):
    """Base for all errors of the agent. The entry point (main.py) catches this one."""


class ConfigError(AppError):
    """Wrong settings: no API key, wrong model name, unknown log provider."""


class ClusterError(AppError):
    """Cannot work with the Kubernetes cluster at all:
    no kubeconfig file, the cluster is not reachable, wrong credentials.

    Note: a problem with ONE tool call (for example "pod not found")
    is NOT this error. That one goes back to the model as a tool result,
    so the model can try another way.
    """


class LLMError(AppError):
    """Any problem with the language model (Claude)."""


class LLMUnavailable(LLMError):
    """The model is temporarily unavailable: no internet, rate limit, server down.
    Usually it helps to try again a bit later."""


class LLMBadAnswer(LLMError):
    """The model answered, but we cannot use the answer:
    it was cut off (max_tokens), the model refused, or the stop reason is unknown."""
