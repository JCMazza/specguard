"""Robustness at the edges: corrupt state, hostile text, CRLF files, missing metadata."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from rich.console import Console

import specguard
from specguard.adapters.formatters import render_error, render_report
from specguard.adapters.frame_formatter import render_frame
from specguard.adapters.spec_panel import render_review
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.invariant import Invariant
from specguard.domain.models import Assumption, Mode
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleResult, RuleStatus
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.services.approval_service import SpecReview
from specguard.services.framing_service import FramingService
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import YAML_BASE, make_loaded, make_spec
from tests.cli_helpers import init_committed_spec, run_cli
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository

ESCAPE = "\x1b[2J\x1b]0;pwned\x07"
NOW = datetime(2026, 1, 1, tzinfo=UTC)
SPEC = "id: crlf\ntitle: t\nintent: i\ntouches: [a.py]\n" + YAML_BASE


def test_corrupt_assumption_line_is_a_clean_error(git_repo: Path) -> None:
    """A merge-conflict line in the log names its line and exits 2, without a traceback."""
    init_committed_spec(git_repo)
    run_cli(git_repo, "assumptions", "--add", "first")
    log = git_repo / ".specguard" / "assumptions.jsonl"
    log.write_text(log.read_text("utf-8") + "<<<<<<< HEAD\n", encoding="utf-8")
    with pytest.raises(SpecValidationError, match=r"assumptions\.jsonl line 2 is corrupt"):
        FsSpecRepository(git_repo).list_assumptions()
    code, out = run_cli(git_repo, "assumptions")
    assert (code, "line 2 is corrupt" in out, "Traceback" in out) == (2, True, False)


def test_terminal_control_characters_never_reach_the_console() -> None:
    """Escape sequences in findings, specs, guesses, errors and frames never reach it raw."""
    console = Console(record=True, width=200)
    finding = RuleResult(rule_id="r", status=RuleStatus.FAIL, message=ESCAPE, findings=(ESCAPE,))
    report = VerificationReport(spec_id="d", mode=Mode.AUTHORING, results=(finding,))
    render_report(console, report, as_json=False)
    hostile = make_loaded(make_spec().model_copy(update={"title": f"T{ESCAPE}"}))
    review = SpecReview(
        loaded=hostile,
        approved=False,
        base_is_head=True,
        legacy_approval_file=False,
        locked=(),
        logged=SpecAssumptions(entries=(Assumption(spec_id="d", text=ESCAPE, logged_at=NOW),)),
    )
    render_review(console, review)
    render_error(console, ValueError(ESCAPE))
    files = {f"cart{ESCAPE}.py": "x = 1\n"}
    frame = FramingService(FakeRepoScanner(tuple(files)), FakeRepository(files=files)).frame("cart")
    render_frame(console, frame, as_json=False)
    text = console.export_text()
    assert "\x1b" not in text
    assert "\x07" not in text
    assert "[2J" in text  # the harmless remainder is still shown, so nothing is hidden


def test_crlf_spec_loads_with_the_same_fingerprint_as_lf(tmp_path: Path) -> None:
    """A spec checked out with Windows line endings is the same contract."""
    (tmp_path / "lf.spec.yaml").write_bytes(SPEC.encode())
    (tmp_path / "crlf.spec.yaml").write_bytes(SPEC.replace("\n", "\r\n").encode())
    repo = FsSpecRepository(tmp_path)
    lf, crlf = repo.load_spec("lf.spec.yaml"), repo.load_spec("crlf.spec.yaml")
    assert (crlf.spec, crlf.line_count, crlf.fingerprint) == (lf.spec, 5, lf.fingerprint)


def test_version_falls_back_when_not_installed() -> None:
    """Missing package metadata yields a placeholder version instead of an import crash."""
    assert specguard.installed_version("definitely-not-an-installed-dist") == "0+unknown"
    assert specguard.__version__ == specguard.installed_version()


def test_invariant_argv_keeps_backslashes_on_every_platform() -> None:
    """Windows paths survive splitting; quotes still group words; '#' is not a comment."""
    inv = Invariant(
        id="i", description="d", command='python scripts\\check.py "C:\\work dir\\x" #1'
    )
    assert inv.argv == ("python", "scripts\\check.py", "C:\\work dir\\x", "#1")
