"""The assumptions block as a scorecard prints it: between the gates and the verdict."""

import pytest
from rich.console import Console

from specguard.adapters.formatters import render_report
from specguard.domain.models import Mode
from specguard.domain.report import NOT_JUDGED, VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from tests.assumption_log import logged

GATE = RuleResult(rule_id="gate", status=RuleStatus.PASS, message="fine")


def test_a_scorecard_lists_the_latest_five() -> None:
    """There the block is a reminder, and the gates above it must stay on the screen."""
    report = VerificationReport(
        spec_id="demo",
        mode=Mode.IMPLEMENTATION,
        results=(GATE,),
        assumptions=logged(*(f"guess {number}" for number in range(1, 7))),
    )
    console = Console(record=True, width=200)
    render_report(console, report, as_json=False)
    shown = console.export_text()
    assert ("guess 1" in shown, "guess 2" in shown, "(1 earlier" in shown) == (False, True, True)


@pytest.mark.parametrize(
    ("texts", "block"),
    [((), ["No assumptions logged."]), (("UTC",), ["Assumptions logged (1):", "  - UTC"])],
)
def test_the_scorecard_prints_the_block_between_the_gates_and_the_verdict(
    texts: tuple[str, ...], block: list[str]
) -> None:
    """The assumptions sit right above the verdict, which only its own limit follows."""
    report = VerificationReport(
        spec_id="demo", mode=Mode.IMPLEMENTATION, results=(GATE,), assumptions=logged(*texts)
    )
    console = Console(record=True, width=200)
    render_report(console, report, as_json=False)
    lines = [line.rstrip() for line in console.export_text().splitlines()]
    ending = [*block, "VERDICT: PASS - all 1 gates passed", NOT_JUDGED]
    assert lines[-len(ending) - 1].startswith("└")
    assert lines[-len(ending) :] == ending
