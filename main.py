import logging
from config import settings
from llm.anthropic_agent import AnthropicAgent
from request import request
from shared.errors import AppError


# Set up Python logging ONCE, here, at the start of the program.
# All files get their own logger with logging.getLogger(__name__),
# and all of them will write to the same place with this format.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    # The file is created in the folder you START the program from.
    # Remove this line to see the messages in the console instead.
    filename=settings.storage.logs_file,
    encoding="utf-8",
)



try:
    llmprovider = AnthropicAgent(settings=settings, question=request)
    print(llmprovider.run_agent())
except AppError as e:
    # Our "expected" errors (no API key, no cluster, model unavailable...):
    # a short clear message for the user, details go to the log file.
    logging.exception("The agent stopped with an error")
    print(f"Error: {e}")