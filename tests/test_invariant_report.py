"""How one invariant run is described: status, command and, for a failure, its output."""

import pytest

from specguard.domain.models import Invariant
from specguard.domain.results import CommandResult
from specguard.rules.invariant_report import describe

UNIT = Invariant(id="unit", description="d", command="uv run pytest -q")


@pytest.mark.parametrize(
    ("outcome", "description"),
    [
        (CommandResult(exit_code=0, stdout="808 passed\n"), "unit: exit 0 (uv run pytest -q)"),
        (CommandResult(exit_code=3), "unit: exit 3 (uv run pytest -q)"),
        (
            CommandResult(exit_code=1, stdout="2 failed\n", stderr="warning: VIRTUAL_ENV\n"),
            "unit: exit 1 (uv run pytest -q)\n    2 failed\n    warning: VIRTUAL_ENV",
        ),
        (CommandResult(exit_code=-11), "unit: killed by signal 11 (uv run pytest -q)"),
        (
            CommandResult(exit_code=-9, stderr="Killed\n"),
            "unit: killed by signal 9 (uv run pytest -q)\n    Killed",
        ),
        (
            CommandResult(exit_code=124, timed_out=True, stdout="tests/test_slow.py .."),
            "unit: timed out (uv run pytest -q)\n    tests/test_slow.py ..",
        ),
        (CommandResult(exit_code=124, timed_out=True), "unit: timed out (uv run pytest -q)"),
    ],
)
def test_describe_states_how_the_command_ended_and_what_a_failure_printed(
    outcome: CommandResult, description: str
) -> None:
    """Success is stated bare; a failure carries its output, indented below."""
    assert describe(UNIT, outcome) == description
