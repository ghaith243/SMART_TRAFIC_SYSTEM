"""One logging setup for the API and the workers.

Messages never include credentials: connection URLs, tokens and passwords are not logged anywhere in
the code base, and the format below only carries the message text.
"""
import logging

from .config.settings import LOG_LEVEL

_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def configure_logging() -> None:
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=LOG_LEVEL, format=_FORMAT)
    root.setLevel(LOG_LEVEL)
    # Chatty third-party loggers.
    for name in ("ultralytics", "urllib3", "pika"):
        logging.getLogger(name).setLevel(max(logging.WARNING, logging.getLogger().level))
