"""
Log normalization.

Why do we need it?
Logs come from different providers (Kubernetes, Loki, later maybe Elasticsearch),
and each provider returns them in its own format:

- Kubernetes gives us one big string. Each line is one log record,
  and the line itself can be plain text or JSON - it depends on the application.
- Loki gives us a JSON response with "streams", labels and timestamps
  in nanoseconds.

The rest of our code (filtering, grouping, removing duplicates, sending to the LLM)
should not care where the logs came from. So a normalizer takes the "raw" logs
of ONE provider and turns them into ONE common format that is the same for everyone.

Short example:

    Kubernetes (raw string):
        '2026-11-29T14:05:12Z ERROR Connection to PostgreSQL timed out\\n'

    Loki (raw JSON, simplified):
        {"stream": {"pod": "backend-7d9f"},
         "values": [["1795961112000000000", "ERROR Connection to PostgreSQL timed out"]]}

    After normalization both look the same:
        LogEntry(
            timestamp=datetime(2026, 11, 29, 14, 5, 12),
            level="ERROR",
            message="Connection to PostgreSQL timed out",
            source="backend-7d9f",
        )

How it works:
- Each provider has its own normalizer (KubernetesLogNormalizer, LokiLogNormalizer),
  because only it knows its provider's format.
- All normalizers inherit from BaseLogNormalizer, so they all have
  the same methods and return the same common format.

Pipeline:
    provider (raw logs) -> normalizer (common format) -> filtering / grouping -> LLM
"""

from abc import abstractmethod, ABC


class BaseLogNormalizer(ABC):
    """
    Base class for all log normalizers.
    Turns the raw logs of one provider into the common format (see the module docs above).
    """
    pass
