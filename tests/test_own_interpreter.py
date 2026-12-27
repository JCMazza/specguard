"""A check command that ran in specguard's own Python: the output says why a module is missing."""

import sys
from pathlib import Path

import pytest

from specguard.adapters.wiring import build_services
from specguard.domain.models import Mode
from specguard.domain.results import CommandResult
from specguard.infrastructure.own_interpreter import HINT, OwnInterpreterHint
from specguard.rules.output_excerpt import MAX_LINE_CHARS
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.fake_runners import FakeCommandRunner

ARGV = ("python3", "-m", "pytest")
OWN = Path("/tools/specguard/bin")
MISSING = f"{OWN / 'python3'}: No module named pytest\n"


def _stderr(stderr: str, exit_code: int = 1) -> str:
    """Return what the wrapped runner reports when the command ended like this."""
    outcome = CommandResult(exit_code=exit_code, stderr=stderr)
    runner = OwnInterpreterHint(FakeCommandRunner({ARGV: outcome}), OWN)
    return runner.run(ARGV, 5).stderr


def test_a_module_missing_from_specguards_own_python_gets_the_reason() -> None:
    """The hint follows what Python said, on a line the excerpt does not cut."""
    assert _stderr(MISSING) == f"{MISSING}{HINT}\n"
    assert _stderr(f"make: entering\n{MISSING}make: *** [test] Error 1") == (
        f"make: entering\n{MISSING}make: *** [test] Error 1\n{HINT}\n"
    )
    assert len(HINT) <= MAX_LINE_CHARS


@pytest.mark.parametrize(
    ("stderr", "exit_code"),
    [
        ("/project/.venv/bin/python3: No module named pytest\n", 1),
        ("ModuleNotFoundError: No module named 'requests'\n", 1),
        ("2 failed\n", 1),
        (MISSING, 0),
    ],
)
def test_any_other_outcome_is_passed_on_as_it_is(stderr: str, exit_code: int) -> None:
    """The project's own Python, a failing test and a command that succeeded need no hint."""
    assert _stderr(stderr, exit_code) == stderr


def test_the_scorecard_shows_the_hint_for_the_python_that_runs_specguard(git_repo: Path) -> None:
    """End to end: the interpreter running this test has no module of that name."""
    command = f'"{sys.executable}" -m no_such_module_here'
    assert run_cli(git_repo, "init", "x", "-t", "a.py", *INTENT, "--check-cmd", command)[0] == 0
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    invariants = build_services(git_repo).verifier.verify(Mode.IMPLEMENTATION).results[-1]
    assert HINT in invariants.findings[0]
