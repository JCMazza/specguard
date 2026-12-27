"""A strict run: the report, the verdict line and the exit code give one answer."""

import json
from pathlib import Path

import pytest
from rich.console import Console

from specguard.adapters.formatters import render_report
from specguard.domain.models import Mode
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from specguard.services.verifier_service import VerifierService
from tests.builders import make_loaded
from tests.cli_helpers import DONE, init_committed_spec, run_cli
from tests.fake_rules import StaticRule, gate_set
from tests.fake_runners import FakeChangeSet
from tests.fake_state import active_fakes

TWO_WARNINGS = "VERDICT: FAIL - 2 warning(s), which --strict does not allow"
PASS, WARN, FAIL = RuleStatus.PASS, RuleStatus.WARN, RuleStatus.FAIL


def _strict_report(*statuses: RuleStatus) -> VerificationReport:
    """Build the report of a strict run with one gate per status."""
    results = tuple(
        RuleResult(rule_id=f"gate-{i}", status=status, message="m")
        for i, status in enumerate(statuses)
    )
    return VerificationReport(
        spec_id="demo", mode=Mode.IMPLEMENTATION, results=results, strict=True
    )


@pytest.mark.parametrize(
    ("statuses", "passed", "line"),
    [
        ((PASS, PASS), True, "VERDICT: PASS - all 2 gates passed"),
        ((PASS, WARN, WARN), False, f"{TWO_WARNINGS}: gate-1, gate-2"),
        ((WARN, FAIL), False, "VERDICT: FAIL - 1 gate(s) failed"),
    ],
)
def test_a_strict_report_fails_on_a_warning_and_its_verdict_says_why(
    statuses: tuple[RuleStatus, ...], passed: bool, line: str
) -> None:
    """A failed gate is still named first: it fails the run whether strict or not."""
    report = _strict_report(*statuses)
    console = Console(record=True, width=200)
    render_report(console, report, as_json=False)
    assert (report.passed, line in console.export_text().splitlines()) == (passed, True)


def test_the_report_says_whether_the_run_was_strict() -> None:
    """A reader of the JSON can tell why `passed` is false although no gate failed."""
    strict = _strict_report(PASS, WARN).model_dump()
    assert (strict["strict"], strict["passed"], strict["warnings"]) == (True, False, 1)
    lenient = VerificationReport(spec_id="demo", mode=Mode.AUTHORING, results=()).model_dump()
    assert (lenient["strict"], lenient["passed"]) == (False, True)


def test_the_report_names_the_gates_that_failed_the_run() -> None:
    """No gate of a strict run may have failed, and still the run did because of one."""
    strict = _strict_report(PASS, WARN, FAIL)
    lenient = strict.model_copy(update={"strict": False})
    assert strict.model_dump()["failed_by"] == ("gate-1", "gate-2")
    assert (lenient.failed_by, lenient.passed) == (("gate-2",), False)
    assert _strict_report(PASS).failed_by == ()


def test_the_verifier_judges_strictly_only_when_asked() -> None:
    """The same warning passes a plain run and fails a strict one."""
    repo, store = active_fakes(make_loaded())
    verifier = VerifierService(repo, store, FakeChangeSet(), gate_set(StaticRule("unsure", WARN)))
    plain = verifier.verify(Mode.IMPLEMENTATION)
    strict = verifier.verify(Mode.IMPLEMENTATION, strict=True)
    assert (plain.strict, plain.passed) == (False, True)
    assert (strict.strict, strict.passed) == (True, False)


def test_a_plain_check_reports_that_it_was_not_strict(git_repo: Path) -> None:
    """Untested work warns: without --strict the JSON says so and the run passes."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    code, out = run_cli(git_repo, "check", "--json")
    report = json.loads(out)
    assert (code, report["strict"], report["passed"], report["warnings"]) == (0, False, True, 1)
