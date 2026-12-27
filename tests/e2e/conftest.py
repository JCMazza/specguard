"""Fixtures of the end-to-end journeys: a sandbox, the sample project, a terminal."""

import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.e2e.sample_project import committed
from tests.e2e.sandbox import Sandbox, new_sandbox

# A skip here costs no coverage: the journeys run the programs as processes of their own,
# which the suite's coverage does not measure.
NO_PTY = "this platform has no pseudo-terminal to stand in for the person's terminal"


@pytest.fixture
def sandbox(tmp_path: Path) -> Sandbox:
    """Provide a sandbox whose project directory is empty and not a git repository."""
    return new_sandbox(tmp_path)


@pytest.fixture
def project(sandbox: Sandbox) -> Sandbox:
    """Provide a sandbox whose project is the calculator, committed."""
    return committed(sandbox)


@pytest.fixture
def terminal() -> Iterator[tuple[int, int]]:
    """Provide a pseudo-terminal: the end a person types into, then the end a program reads.

    What is typed waits in the terminal until the program asks, so a test types first
    and never has to time its answer.
    """
    if sys.platform == "win32":
        pytest.skip(NO_PTY)
    keyboard, tty = os.openpty()
    yield keyboard, tty
    os.close(keyboard)
    os.close(tty)
