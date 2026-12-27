"""Logging configuration for entry points. Library modules only create named loggers."""

import logging
import sys

from rich.logging import RichHandler

from specguard.adapters.consoles import stderr_console
from specguard.adapters.formatters import visible

PACKAGE_LOGGER = "specguard"
PLAIN_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
# RichHandler adds the time and the level itself.
RICH_FORMAT = "%(message)s"


class VisibleFormatter(logging.Formatter):
    """Formats a record, then drops what `visible` drops.

    A logged path, command or error text may come from a file an agent wrote, and a log
    record goes to the same terminal as everything else.
    """

    def format(self, record: logging.LogRecord) -> str:
        """Return the formatted record, traceback included, without invisible characters."""
        return visible(super().format(record))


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
        rich: Use Rich's colourised handler, which lays a record out in columns as wide
            as the terminal. Only a terminal has that width: for a pipe, a file and the
            MCP server's log pass False, and each record is one plain line.
    """
    handler: logging.Handler
    if rich:
        handler = RichHandler(console=stderr_console(), show_path=False)
    else:
        handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(VisibleFormatter(RICH_FORMAT if rich else PLAIN_FORMAT))
    logger = logging.getLogger(PACKAGE_LOGGER)
    logger.handlers[:] = [handler]
    logger.setLevel(level)
