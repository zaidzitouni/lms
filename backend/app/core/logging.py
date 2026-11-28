"""Minimal, consistent logging configuration.

Logs stay in English: they are read by developers, not by learners.
"""

import logging

LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"


def configure_logging(level: str) -> None:
    """Configure the root logger once, at application start-up."""
    logging.basicConfig(level=level.upper(), format=LOG_FORMAT, force=True)
    # SQLAlchemy's own logger is controlled by DATABASE_ECHO, not by LOG_LEVEL.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
