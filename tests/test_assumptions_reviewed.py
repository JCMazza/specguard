"""Assumptions where a spec is decided on: in the agent's answers and under `show` and `approve`."""

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.models import Assumption
from tests.cli_helpers import PANEL_CORNERS, init_committed_spec, run_as_person, run_cli
from tests.mcp_helpers import Arguments, call

LOG = ".specguard/assumptions.jsonl"
CONFLICTED = b'{"spec_id":"calc","text":"a","logged_at":"2026-01-01T00:00:00Z"}\n<<<<<<< HEAD\n'
CORRUPT = f"{LOG} line 2 is corrupt (not valid JSON)"
CART: Arguments = {
    "spec_id": "cart",
    "touches": ["c.py"],
    "intent": "I.",
    "check_cmd": "git status",
}
ENTRIES = TypeAdapter(tuple[Assumption, ...])


@pytest.fixture
def project(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Provide a committed project with an approved active spec, exposed via $SPECGUARD_ROOT."""
    init_committed_spec(git_repo)
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    return git_repo


def test_the_agent_is_told_what_is_logged_without_reading_the_log(project: Path) -> None:
    """log_assumption answers with the record and the count; get_active_spec lists them all."""
    assert call("get_active_spec")["assumptions"] == []
    first, second = (call("log_assumption", {"text": text}) for text in ("UTC", "Ints only"))
    status, proposal = call("get_active_spec"), call("init_spec", CART)
    assert (first["logged_for_spec"], second["logged_for_spec"]) == (1, 2)
    assert set(second) == {"assumption", "logged_for_spec"}
    assert status["assumptions"] == [first["assumption"], second["assumption"]]
    assert [entry.text for entry in ENTRIES.validate_python(status["assumptions"])] == [
        "UTC",
        "Ints only",
    ]
    assert (status["assumption_log_error"], proposal["assumptions"]) == (None, [])


def test_show_and_approve_print_the_assumptions_under_the_panel(project: Path) -> None:
    """The person sees the agent's guesses before the question, and in `show` at any time."""
    assert "No assumptions logged." in run_cli(project, "show")[1]
    run_cli(project, "assumptions", "--add", "Ints only [not floats]")
    shown = [line.rstrip() for line in run_cli(project, "show")[1].splitlines()]
    code, asked = run_as_person(project, "approve", answer="n\n")
    assert shown[-3].startswith(PANEL_CORNERS)
    assert shown[-2:] == ["Assumptions logged (1):", "  - Ints only [not floats]"]
    assert (code, "No assumptions" in asked) == (3, False)
    assert asked.index("  - Ints only [not floats]") < asked.index("Approve this contract")


def test_a_corrupt_log_is_named_to_agent_and_reviewer_and_stops_neither(project: Path) -> None:
    """Status, show, approve and a new proposal all still work, each naming the bad line."""
    (project / ".specguard").mkdir()
    (project / LOG).write_bytes(CONFLICTED)
    status = call("get_active_spec")
    assert (status["approved"], status["assumptions"]) == (True, [])
    assert str(status["assumption_log_error"]).startswith(CORRUPT)
    for code, out in (run_cli(project, "show"), run_as_person(project, "approve", "--yes")):
        assert (code, f"Assumptions not shown: {CORRUPT}" in out) == (0, True)
    assert call("init_spec", CART)["assumption_log_error"] == status["assumption_log_error"]
    assert (project / "specs/cart.spec.yaml").is_file()
