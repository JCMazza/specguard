"""Logging configuration for entry points. Library modules only create named loggers."""

import logging
import sys

from rich.console import Console
from rich.logging import RichHandler

PACKAGE_LOGGER = "specguard"
PLAIN_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"


def level_from_name(name: str | None, default: int = logging.INFO) -> int:
    """Map a level name such as 'debug' to its numeric value.

    Unknown or missing names fall back to default instead of raising, so a typo in
    an environment variable never stops the MCP server from starting.
    """
    return logging.getLevelNamesMapping().get((name or "").strip().upper(), default)


def configure_logging(level: int, *, rich: bool) -> None:
    """Send specguard logs to stderr, keeping stdout clean for output and MCP stdio.

    Replaces any previously installed handler, so calling it twice is safe.

    Args:
        level: Minimum level for the 'specguard' logger.
        rich: Use Rich's colourised handler (CLI) instead of plain text (MCP server).
    """
    handler: logging.Handler
    if rich:
        handler = RichHandler(console=Console(stderr=True), show_path=False)
    else:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(logging.Formatter(PLAIN_FORMAT))
    logger = logging.getLogger(PACKAGE_LOGGER)
    logger.handlers[:] = [handler]
    logger.setLevel(level)
