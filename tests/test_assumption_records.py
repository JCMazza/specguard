"""The assumption log's records: what was written reads back, and a bad line is named first."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.fs_repository import FsSpecRepository
from tests.cli_helpers import init_committed_spec, run_cli
from tests.mcp_helpers import call

LOG = ".specguard/assumptions.jsonl"
KEPT = b'{"spec_id":"calc","text":"kept","logged_at":"2026-01-01T00:00:00Z"}'
NAIVE = b'{"spec_id":"calc","text":"a","logged_at":"2026-01-01T00:00:00"}'
CONFLICTED = KEPT + b"\n<<<<<<< HEAD\n"


def _note(text: str) -> Assumption:
    """Build an assumption for the calc spec with a fixed timestamp."""
    return Assumption(spec_id="calc", text=text, logged_at=datetime(2026, 1, 2, tzinfo=UTC))


def _log_holding(root: Path, content: bytes) -> Path:
    """Write content as the project's assumption log, byte for byte."""
    log = root / LOG
    log.parent.mkdir(exist_ok=True)
    log.write_bytes(content)
    return log


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\x85"])
def test_a_text_with_a_unicode_line_separator_is_still_one_record(
    tmp_path: Path, separator: str
) -> None:
    """JSON leaves these characters unescaped, and only LF ends a record."""
    repo, notes = FsSpecRepository(tmp_path), (_note(f"first{separator}second"), _note("after"))
    for note in notes:
        repo.append_assumption(note)
    assert repo.list_assumptions() == notes
    assert (tmp_path / LOG).read_bytes().count(b"\n") == 2


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        (b"<<<<<<< HEAD", "not valid JSON"),
        (b'{"text":"caf\xe9"}', "not valid JSON"),
        (b"[]", "Input should be an object"),
        (b'{"spec_id":"calc","text":"a"}', "logged_at: Field required"),
        (NAIVE, "logged_at: Input should have timezone info"),
        (KEPT[:-1] + b',"by":"me"}', "by: Extra inputs are not permitted"),
        (KEPT.replace(b"kept", b" "), "text: must not be blank"),
    ],
)
def test_a_corrupt_line_is_named_with_its_reason_and_its_repair(
    tmp_path: Path, line: bytes, reason: str
) -> None:
    """The error is one line: which line of the log, what is wrong with it, what to do."""
    _log_holding(tmp_path, KEPT + b"\n\n" + line + b"\n")
    with pytest.raises(SpecValidationError) as caught:
        FsSpecRepository(tmp_path).list_assumptions()
    assert str(caught.value) == (
        f"{LOG} line 3 is corrupt ({reason}). Fix or remove that line; "
        "`merge=union` in .gitattributes avoids merge conflicts."
    )


def test_nothing_is_appended_to_a_corrupt_log(tmp_path: Path) -> None:
    """The older bad line is reported before the write, so a retry leaves no duplicates."""
    log = _log_holding(tmp_path, CONFLICTED)
    with pytest.raises(SpecValidationError, match="line 2 is corrupt"):
        FsSpecRepository(tmp_path).append_assumption(_note("new"))
    assert log.read_bytes() == CONFLICTED


@pytest.mark.parametrize("ending", [b"", b"\n", b"\r\n", b"\n  "])
def test_an_appended_record_starts_on_a_line_of_its_own(tmp_path: Path, ending: bytes) -> None:
    """A log saved by hand, without its final newline or with CRLF, stays one record a line."""
    log, repo = _log_holding(tmp_path, KEPT + ending), FsSpecRepository(tmp_path)
    repo.append_assumption(_note("new"))
    assert [note.text for note in repo.list_assumptions()] == ["kept", "new"]
    assert log.read_bytes().startswith(KEPT + ending)
    assert log.read_bytes().count(b"\n\n") == 0


def test_no_command_writes_to_a_corrupt_log(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`assumptions --add` exits 2 and log_assumption refuses, in one line; nothing is stored."""
    init_committed_spec(git_repo)
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    log = _log_holding(git_repo, CONFLICTED)
    code, out = run_cli(git_repo, "assumptions", "--add", "a new guess")
    assert (code, "line 2 is corrupt (not valid JSON)" in out, "Traceback" in out) == (
        2,
        True,
        False,
    )
    with pytest.raises(ToolError, match=r"line 2 is corrupt \(not valid JSON\)") as refused:
        call("log_assumption", {"text": "a new guess"})
    assert "\n" not in str(refused.value)
    assert log.read_bytes() == CONFLICTED


def test_a_guess_with_a_line_separator_can_be_logged_and_listed(git_repo: Path) -> None:
    """The log stays usable after such a text, for this entry and for the next one."""
    init_committed_spec(git_repo)
    for text in ("first\u2028second", "third"):
        assert run_cli(git_repo, "assumptions", "--add", text)[0] == 0
    code, out = run_cli(git_repo, "assumptions")
    assert (code, "first" in out, "third" in out) == (0, True, True)
