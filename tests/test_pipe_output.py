"""What a program or a log reads from the CLI: clean JSON, whole paths, one-line errors."""

import io
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from rich.console import Console

from specguard.adapters.cli import app
from specguard.adapters.formatters import render_assumptions, render_error, render_report
from specguard.adapters.frame_formatter import render_frame
from specguard.domain.framing import CandidateFile, TaskFrame
from specguard.domain.models import Assumption, Mode
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from tests.cli_helpers import DONE, RUNNER, WIDE, init_committed_spec
from tests.conftest import git

DEEP = "packages/billing/src/invoices/renderers/pdf_invoice_renderer_for_the_archive.py"
COLOURED = {**WIDE, "FORCE_COLOR": "1"}
NOW = datetime(2026, 1, 1, tzinfo=UTC)
FRAME = TaskFrame(
    raw_idea="archive invoices",
    slug="archive-invoices",
    keywords=("archive",),
    candidates=(CandidateFile(path=DEEP, score=3, matched_terms=("archive",)),),
    triage_template=(),
    agent_instruction="Ask.",
)
REPORT = VerificationReport(
    spec_id="demo",
    mode=Mode.IMPLEMENTATION,
    results=(RuleResult(rule_id="r", status=RuleStatus.WARN, message="m", findings=(DEEP,)),),
)


def _column(console: Console, index: int) -> str:
    """Return one column of the table a recording console printed, its rows joined."""
    rows = (line.split("│") for line in console.export_text().splitlines() if "│" in line)
    return "".join(row[index].strip() for row in rows)


@pytest.mark.parametrize("command", [("check", "--json"), ("frame", "calc sum", "--json")])
def test_json_is_never_coloured(git_repo: Path, command: tuple[str, ...]) -> None:
    """FORCE_COLOR, common in CI, must not put escape sequences into machine output."""
    init_committed_spec(git_repo)
    result = RUNNER.invoke(app, ["-C", str(git_repo), *command], env=COLOURED)
    assert "\x1b" not in result.stdout
    assert result.stdout.startswith("{\n  ")
    assert isinstance(json.loads(result.stdout), dict)


def test_json_is_written_past_rich_as_ascii() -> None:
    """The text is json.dumps output, ASCII only, ending in one newline."""
    out = io.StringIO()
    note = RuleResult(rule_id="r", status=RuleStatus.PASS, message="naïve → [bold]x[/]")
    report = VerificationReport(spec_id="demo", mode=Mode.AUTHORING, results=(note,))
    render_report(Console(file=out, force_terminal=True), report, as_json=True)
    render_frame(Console(file=out, force_terminal=True), FRAME, as_json=True)
    first, second = out.getvalue().split("\n{\n")
    assert out.getvalue().isascii()
    assert json.loads(first)["results"][0]["message"] == "naïve → [bold]x[/]"
    assert json.loads("{" + second)["slug"] == "archive-invoices"


def test_at_80_columns_a_long_path_is_folded_not_cropped() -> None:
    """Every character of the path is printed: in the scorecard, the frame and a logged guess."""
    report, frame, guesses = (
        Console(record=True, width=80, legacy_windows=False) for _ in range(3)
    )
    render_report(report, REPORT, as_json=False)
    render_frame(frame, FRAME, as_json=False)
    render_assumptions(guesses, [Assumption(spec_id="demo", text=DEEP, logged_at=NOW)])
    assert [_column(report, 3), _column(frame, 2), _column(guesses, 3)] == [
        f"m-{DEEP}",
        DEEP,
        DEEP,
    ]
    assert "…" not in report.export_text() + frame.export_text() + guesses.export_text()


def test_read_from_a_pipe_a_report_keeps_a_deep_path_on_one_line(git_repo: Path) -> None:
    """With no terminal and no COLUMNS, as in CI, the file to look at is printed unbroken."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    deep = git_repo / DEEP
    deep.parent.mkdir(parents=True)
    deep.write_text("x = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    result = RUNNER.invoke(app, ["-C", str(git_repo), "check"], env={"COLUMNS": None})
    assert f"- {DEEP} " in result.stdout


def test_an_error_is_one_line_however_long_it_is() -> None:
    """Neither a narrow console nor a line break in a name may hide half from `grep '^error:'`."""
    out = io.StringIO()
    render_error(Console(file=out, width=40), ValueError("word " * 40 + DEEP))
    render_error(Console(file=out, width=40), ValueError("Spec 'a\nb.spec.yaml' does not exist."))
    first, second = out.getvalue().splitlines()
    assert first == "error: " + "word " * 40 + DEEP
    assert second == "error: Spec 'a b.spec.yaml' does not exist."
