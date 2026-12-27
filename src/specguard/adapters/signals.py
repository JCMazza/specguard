"""Which ending signals each entry point turns into a cleanup of the commands it runs."""

from contextlib import AbstractContextManager

from specguard.infrastructure.termination import commands_end_with


def cli_signals() -> AbstractContextManager[None]:
    """Return the CLI's cleanup. Ctrl+C needs none: Python raises it where the CLI waits."""
    return commands_end_with("SIGTERM", "SIGHUP")


def server_signals() -> AbstractContextManager[None]:
    """Return the MCP server's cleanup.

    A tool runs in a worker thread, so Ctrl+C would neither stop its command nor the server.
    """
    return commands_end_with("SIGINT", "SIGTERM", "SIGHUP")
