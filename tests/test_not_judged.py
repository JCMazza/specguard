"""A passing implementation check says what it leaves to the reader: whether intent is met."""

import pytest
from rich.console import Console

from specguard.adapters.formatters import render_report
from specguard.domain.models import Mode
from specguard.domain.report import NOT_JUDGED, VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from tests.mcp_helpers import read_manual

PASS, WARN, FAIL = RuleStatus.PASS, RuleStatus.WARN, RuleStatus.FAIL


def _report(
    *statuses: RuleStatus, mode: Mode = Mode.IMPLEMENTATION, strict: bool = False
) -> VerificationReport:
    """Build a report with one gate per status."""
    results = tuple(RuleResult(rule_id="gate", status=status, message="m") for status in statuses)
    return VerificationReport(spec_id="demo", mode=mode, results=results, strict=strict)


def _printed(report: VerificationReport) -> list[str]:
    """Return the scorecard's lines in a terminal of 80 columns."""
    console = Console(record=True, width=80)
    render_report(console, report, as_json=False)
    return console.export_text().splitlines()


@pytest.mark.parametrize("statuses", [(PASS, PASS), (PASS, WARN)])
def test_a_pass_is_followed_by_what_no_gate_judges(statuses: tuple[RuleStatus, ...]) -> None:
    """One line right under the verdict for a person, one field for a program."""
    report = _report(*statuses)
    verdict, limit = _printed(report)[-2:]
    assert (verdict.startswith("VERDICT: PASS"), limit) == (True, NOT_JUDGED)
    assert report.model_dump()["not_judged"] == NOT_JUDGED


@pytest.mark.parametrize(
    "report",
    [_report(PASS, FAIL), _report(PASS, WARN, strict=True), _report(PASS, mode=Mode.AUTHORING)],
    ids=["failed", "strict", "authoring"],
)
def test_any_other_check_ends_with_its_verdict(report: VerificationReport) -> None:
    """A failure has its own next step, and while authoring there is no change to judge."""
    assert _printed(report)[-1].startswith("VERDICT: ")
    assert (report.not_judged, report.model_dump()["not_judged"]) == (None, None)


def test_an_agent_is_told_to_relay_it() -> None:
    """The field would be of little use if the agent kept it to itself."""
    assert "`not_judged` on a pass" in read_manual().tools["verify_implementation"].description
