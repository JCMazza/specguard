"""MCP plumbing kept out of mcp_server.py: the error boundary around every tool."""

import functools
import logging
from collections.abc import Callable

from fastmcp.exceptions import ToolError

from specguard.domain.exceptions import SpecGuardError

logger = logging.getLogger(__name__)


def guarded[R](tool: Callable[..., R]) -> Callable[..., R]:
    """Wrap a tool so an expected SpecGuardError reaches the agent as its one-line message.

    This is the MCP server's single error boundary. A refusal such as "no active spec"
    is an answer, not a crash: FastMCP logs a ToolError without a traceback and sends
    its text as it is. Any other exception is a bug and keeps FastMCP's full report.
    functools.wraps keeps the signature and docstring FastMCP builds the tool from.
    """

    @functools.wraps(tool)
    def wrapper(*args: object, **kwargs: object) -> R:
        """Call the tool, translating domain errors into tool errors."""
        try:
            return tool(*args, **kwargs)
        except SpecGuardError as exc:
            logger.info("%s refused: %s", wrapper.__name__, exc)
            raise ToolError(str(exc)) from exc

    return wrapper
