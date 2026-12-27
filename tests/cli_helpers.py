"""Shared helpers for driving the real CLI in-process against real git repositories."""

from pathlib import Path

from typer.testing import CliRunner

from specguard.adapters.cli import app
from tests.conftest import git

RUNNER = CliRunner()
WIDE = {"COLUMNS": "200"}
DONE = "def add(a: int, b: int) -> int:\n    return a + b\n"
INTENT = ("--intent", "Do one thing.")


def run_cli(root: Path, *args: str) -> tuple[int, str]:
    """Invoke `specguard -C root <args>` and return (exit code, combined output)."""
    result = RUNNER.invoke(app, ["-C", str(root), *args], env=WIDE)
    return result.exit_code, result.output


def init_committed_spec(root: Path) -> None:
    """Create the 'calc' spec touching calc.py with a trivial invariant, then commit it."""
    code, _ = run_cli(
        root, "init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version"
    )
    assert code == 0
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "spec")
