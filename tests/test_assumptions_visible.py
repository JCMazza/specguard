"""Assumptions where a reader meets them: on the scorecard, in its JSON and over MCP."""

import json
from pathlib import Path

import pytest

from specguard.adapters.wiring import ROOT_ENV
from tests.cli_helpers import DONE, init_committed_spec, run_cli
from tests.mcp_helpers import call

LOG = ".specguard/assumptions.jsonl"
CONFLICTED = b'{"spec_id":"calc","text":"a","logged_at":"2026-01-01T00:00:00Z"}\n<<<<<<< HEAD\n'
CORRUPT = f"{LOG} line 2 is corrupt (not valid JSON)"
UNREADABLE = f"{LOG} cannot be read"


@pytest.fixture
def project(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a project whose approved 'calc' spec is implemented, exposed via $SPECGUARD_ROOT."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    return git_repo


def _check(root: Path) -> tuple[int, list[str]]:
    """Run `specguard check` and return its exit code and its lines without padding."""
    code, out = run_cli(root, "check")
    return code, [line.rstrip() for line in out.splitlines()]


def test_check_lists_the_assumptions_right_above_an_unchanged_verdict(project: Path) -> None:
    """A logged guess shows on the scorecard and moves neither the verdict nor the exit code."""
    code, silent = _check(project)
    assert run_cli(project, "assumptions", "--add", "Ints only [not floats]")[0] == 0
    assert _check(project) == (
        code,
        [*silent[:-3], "Assumptions logged (1):", "  - Ints only [not floats]", *silent[-2:]],
    )
    assert (code, silent[-3]) == (0, "No assumptions logged.")
    assert silent[-2].startswith("VERDICT: PASS")


def test_json_and_the_mcp_result_carry_every_assumption_in_full(project: Path) -> None:
    """Machines get all of them, uncut: the display limits are for the terminal only."""
    texts = [f"guess {number}: {'x' * 400}" for number in range(7)]
    for text in texts:
        call("log_assumption", {"text": text})
    report = json.loads(run_cli(project, "check", "--json")[1])
    assert [entry["text"] for entry in report["assumptions"]] == texts
    assert set(report["assumptions"][0]) == {"spec_id", "text", "logged_at"}
    assert report["assumption_log_error"] is None
    assert call("verify_implementation")["assumptions"] == report["assumptions"]


def test_a_corrupt_log_is_named_on_the_scorecard_and_changes_no_verdict(project: Path) -> None:
    """The gates run as before; the report says in one line why it shows no assumptions."""
    code, clean = _check(project)
    (project / ".specguard").mkdir()
    (project / LOG).write_bytes(CONFLICTED)
    corrupt_code, corrupt = _check(project)
    assert (corrupt_code, corrupt[-2:], corrupt[:-3]) == (code, clean[-2:], clean[:-3])
    assert corrupt[-3].startswith(f"Assumptions not shown: {CORRUPT}. Fix or remove that line;")
    report = json.loads(run_cli(project, "check", "--json")[1])
    assert (report["passed"], report["assumptions"]) == (True, [])
    assert report["assumption_log_error"].startswith(CORRUPT)
    assert call("verify_implementation")["assumption_log_error"] == report["assumption_log_error"]


def test_a_directory_in_place_of_the_log_is_one_line_and_stops_no_check(project: Path) -> None:
    """Listing and logging exit 2 without a traceback; `check` still reaches its verdict."""
    (project / LOG).mkdir(parents=True)
    for arguments in (("assumptions",), ("assumptions", "--add", "a guess")):
        code, out = run_cli(project, *arguments)
        assert (code, UNREADABLE in out, "Traceback" in out) == (2, True, False)
    code, lines = _check(project)
    assert (code, lines[-2].startswith("VERDICT: PASS")) == (0, True)
    assert lines[-3].startswith(f"Assumptions not shown: {UNREADABLE}")
