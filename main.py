import argparse
import logging

from config import settings
from llm.anthropic_agent import AnthropicAgent
from shared.errors import AppError
from shared.logging_setup import setup_logging


def main() -> None:
    parser = argparse.ArgumentParser(description="Kubernetes troubleshooting agent")
    parser.add_argument("question", help='for example: "Why is Loki not working?"')
    args = parser.parse_args()

    setup_logging(settings.storage.log_file)

    try:
        agent = AnthropicAgent(question=args.question, settings=settings)
        print(agent.run())
    except AppError as error:
        # Expected problems (no API key, cluster not reachable, ...):
        # a short message for the user, the details go to the log file.
        logging.exception("The agent stopped with an error")
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
