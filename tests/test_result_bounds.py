"""How much one gate may say: a bounded list of bounded findings, wherever it is read."""

import io
import json

import pytest
from rich.console import Console

from specguard.adapters.formatters import render_report
from specguard.domain.models import Mode
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleStatus
from specguard.rules.result import MAX_FINDING_CHARS, MAX_FINDINGS, result
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import make_ctx, make_spec
from tests.fake_base import UNCOMPARED

# An un-ignored build directory: what a formatter run or `npm install` leaves behind.
BUILD_OUTPUT = [f"node_modules/pkg{number:04}/index.js" for number in range(3000)]


def _listed(count: int) -> tuple[str, ...]:
    """Return the findings a gate reports when it found count of them."""
    found = (f"src/file{number}.py" for number in range(count))
    return result("gate", RuleStatus.WARN, "Too many.", found).findings


@pytest.mark.parametrize("count", [0, 1, MAX_FINDINGS])
def test_up_to_the_limit_every_finding_is_listed_as_found(count: int) -> None:
    """Nothing is added or reordered while the list fits."""
    assert _listed(count) == tuple(f"src/file{number}.py" for number in range(count))


def test_past_the_limit_the_first_are_kept_and_the_rest_are_counted() -> None:
    """A thousand findings become the first fifty and one entry saying how many more."""
    listed = _listed(1000)
    assert listed[:MAX_FINDINGS] == _listed(MAX_FINDINGS)
    assert listed[MAX_FINDINGS:] == ("... and 950 more",)
    assert _listed(MAX_FINDINGS + 1)[-1] == "... and 1 more"


def test_one_enormous_finding_is_clipped_and_says_by_how_much() -> None:
    """A minified line or a megabyte of command output cannot fill the report by itself."""
    exact, huge = "x" * MAX_FINDING_CHARS, "y" * 100_000
    listed = result("gate", RuleStatus.FAIL, "Slop.", [exact, huge]).findings
    assert listed[0] == exact
    assert listed[1] == "y" * MAX_FINDING_CHARS + "... (99700 more characters)"


def test_a_flood_of_changed_files_leaves_a_report_an_agent_can_still_read() -> None:
    """The real scope gate, the scorecard and the JSON an MCP client receives all stay small."""
    spec = make_spec(touches=["src/app.py"])
    verdict = TouchedFilesRule(UNCOMPARED).evaluate(
        make_ctx(spec, changed=["src/app.py", *BUILD_OUTPUT])
    )
    report = VerificationReport(spec_id="demo", mode=Mode.IMPLEMENTATION, results=(verdict,))
    assert verdict.findings[-1] == "... and 2950 more"
    out = io.StringIO()
    render_report(Console(file=out, width=200), report, as_json=False)
    render_report(Console(file=out, width=200), report, as_json=True)
    assert "- ... and 2950 more" in out.getvalue()
    assert len(out.getvalue().splitlines()) < 150
    assert len(json.dumps(report.model_dump(mode="json"))) < 5000
