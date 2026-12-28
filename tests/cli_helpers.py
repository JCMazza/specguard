"""Shared helpers for driving the real CLI in-process against real git repositories."""

from pathlib import Path

from typer.testing import CliRunner

from specguard.adapters.cli import app
from specguard.adapters.cli_support import HEADLESS_APPROVAL_ENV
from tests.conftest import git

RUNNER = CliRunner()
WIDE = {"COLUMNS": "200"}
# The test runner has no terminal; the override stands in for the person at one.
PERSON = {**WIDE, HEADLESS_APPROVAL_ENV: "1"}
DONE = "def add(a: int, b: int) -> int:\n    return a + b\n"
# How a panel's last line starts; an old Windows console gets the square corner.
PANEL_CORNERS = ("╰", "└")
INTENT = ("--intent", "Do one thing.")


def run_cli(root: Path, *args: str) -> tuple[int, str]:
    """Invoke `specguard -C root <args>` with no terminal, as an agent's shell would."""
    result = RUNNER.invoke(app, ["-C", str(root), *args], env=WIDE)
    return result.exit_code, result.output


def run_as_person(root: Path, *args: str, answer: str | None = None) -> tuple[int, str]:
    """Invoke the CLI as a person at a terminal would, typing answer at any prompt."""
    result = RUNNER.invoke(app, ["-C", str(root), *args], env=PERSON, input=answer)
    return result.exit_code, result.output


def init_committed_spec(root: Path, *init_options: str) -> None:
    """Create the 'calc' spec touching calc.py with a trivial invariant, approve and commit it."""
    proposal = ("calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
    for code, out in (
        run_cli(root, "init", *proposal, *init_options),
        run_as_person(root, "approve", "--yes"),
    ):
        assert code == 0, out
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "spec")
