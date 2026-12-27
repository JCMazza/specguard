"""The verdict: how a run with warnings is counted, worded and turned into an exit code."""

import json
from pathlib import Path

import pytest
from rich.console import Console

from specguard.adapters.cli_support import EXIT_FAILED
from specguard.adapters.formatters import render_report
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.models import Mode
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from tests.cli_helpers import DONE, INTENT, run_as_person, run_cli
from tests.mcp_helpers import call

PASS, WARN, FAIL = RuleStatus.PASS, RuleStatus.WARN, RuleStatus.FAIL
TEST = "def test_add() -> None:\n    assert 1 + 1 == 2\n"


def _report(*statuses: RuleStatus) -> VerificationReport:
    """Build a report with one gate per status."""
    results = tuple(
        RuleResult(rule_id=f"gate-{i}", status=status, message="m")
        for i, status in enumerate(statuses)
    )
    return VerificationReport(spec_id="demo", mode=Mode.IMPLEMENTATION, results=results)


def _verdict(report: VerificationReport) -> str:
    """Render the scorecard and return its verdict line."""
    console = Console(record=True, width=200)
    render_report(console, report, as_json=False)
    (line,) = (row for row in console.export_text().splitlines() if row.startswith("VERDICT: "))
    return line


def test_a_report_counts_its_warnings_and_serialises_the_count() -> None:
    """Warnings never fail a report, but JSON and MCP consumers are told how many there are."""
    report = _report(PASS, WARN, WARN)
    assert (report.passed, report.warnings) == (True, 2)
    assert report.model_dump()["warnings"] == 2
    assert _report(PASS, FAIL).warnings == 0


def test_a_report_fails_on_any_failure_and_passes_when_nothing_failed() -> None:
    """A single FAIL fails the report, `passed` is serialised, and no results fail nothing."""
    failed = _report(PASS, WARN, FAIL)
    assert (failed.passed, failed.model_dump()["passed"]) == (False, False)
    assert _report().passed is True


@pytest.mark.parametrize(
    ("statuses", "line"),
    [
        ((PASS, PASS, PASS), "VERDICT: PASS - all 3 gates passed"),
        ((PASS, WARN, WARN), "VERDICT: PASS with 2 warning(s) - no gate failed; review them"),
        ((PASS, FAIL, PASS), "VERDICT: FAIL - 1 gate(s) failed"),
        ((FAIL, WARN, FAIL), "VERDICT: FAIL - 2 gate(s) failed"),
    ],
)
def test_the_verdict_line_says_what_the_gates_proved(
    statuses: tuple[RuleStatus, ...], line: str
) -> None:
    """Only a run without warnings is a plain PASS; a failure outranks any warning."""
    assert _verdict(_report(*statuses)) == line


def _calc_project(root: Path, *, with_test: bool) -> None:
    """Approve a spec for calc.py and its test, then do the work: with or without the test."""
    touches = ("-t", "calc.py", "-t", "test_calc.py") if with_test else ("-t", "calc.py")
    code, _ = run_cli(root, "init", "calc", *touches, *INTENT, "--check-cmd", "git --version")
    assert (code, run_as_person(root, "approve", "--yes")[0]) == (0, 0)
    (root / "calc.py").write_text(DONE, encoding="utf-8")
    if with_test:
        (root / "test_calc.py").write_text(TEST, encoding="utf-8")


def test_strict_turns_a_warning_into_exit_1(git_repo: Path) -> None:
    """Untested work passes with a warning and exit 0; under --strict the same run exits 1."""
    _calc_project(git_repo, with_test=False)
    lenient, strict = run_cli(git_repo, "check"), run_cli(git_repo, "check", "--strict")
    assert (lenient[0], strict[0]) == (0, EXIT_FAILED)
    assert "VERDICT: PASS with 1 warning(s) - no gate failed; review them" in lenient[1]
    assert "VERDICT: FAIL - 1 warning(s), which --strict does not allow" in strict[1]


def test_strict_leaves_a_run_without_warnings_at_exit_0(git_repo: Path) -> None:
    """With every gate passing, --strict changes nothing."""
    _calc_project(git_repo, with_test=True)
    code, out = run_cli(git_repo, "check", "--strict")
    assert (code, "VERDICT: PASS - all 8 gates passed" in out) == (0, True)


def test_json_and_mcp_results_carry_the_warning_count(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Under --strict the JSON agrees with exit code 1; the MCP tool is never strict."""
    _calc_project(git_repo, with_test=False)
    code, out = run_cli(git_repo, "check", "--json", "--strict")
    report = json.loads(out)
    assert (code, report["strict"], report["passed"]) == (EXIT_FAILED, True, False)
    assert report["warnings"] == 1
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    answer = call("verify_implementation")
    assert (answer["strict"], answer["passed"], answer["warnings"]) == (False, True, 1)
