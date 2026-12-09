import logging


def setup_logging(log_file: str) -> None:
    """Sends all log messages of the app to one file."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=log_file,
        encoding="utf-8",
    )
