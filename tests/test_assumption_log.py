"""The assumption log: confined to the project root and written with LF line endings."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.fs_repository import FsSpecRepository
from tests.cli_helpers import init_committed_spec, run_cli

NOTE = Assumption(spec_id="demo", text="a guess", logged_at=datetime(2026, 1, 1, tzinfo=UTC))
LOG = ".specguard/assumptions.jsonl"
ESCAPES = "escapes the project root"


def _link(link: Path, target: Path) -> None:
    """Create a symlink, skipping the test where the OS account may not."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")


def _project_and_outside(tmp_path: Path) -> tuple[Path, Path]:
    """Create a project root and a sibling directory that is outside it."""
    root, outside = tmp_path / "project", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    return root, outside


def test_a_symlinked_state_directory_is_refused(tmp_path: Path) -> None:
    """A .specguard that points outside the project is refused for appends and for reads."""
    root, outside = _project_and_outside(tmp_path)
    stored = NOTE.model_dump_json() + "\n"
    (outside / "assumptions.jsonl").write_text(stored, encoding="utf-8")
    _link(root / ".specguard", outside)
    repo = FsSpecRepository(root)
    with pytest.raises(SpecValidationError, match=ESCAPES):
        repo.append_assumption(NOTE)
    with pytest.raises(SpecValidationError, match=ESCAPES):
        repo.list_assumptions()
    assert (outside / "assumptions.jsonl").read_text(encoding="utf-8") == stored


def test_a_symlinked_log_is_refused(tmp_path: Path) -> None:
    """A log linked to a file outside the project is neither appended to nor read."""
    root, outside = _project_and_outside(tmp_path)
    target = outside / "notes.txt"
    target.write_text("precious\n", encoding="utf-8")
    (root / ".specguard").mkdir()
    _link(root / LOG, target)
    repo = FsSpecRepository(root)
    with pytest.raises(SpecValidationError, match=ESCAPES):
        repo.append_assumption(NOTE)
    with pytest.raises(SpecValidationError, match=ESCAPES):
        repo.list_assumptions()
    assert target.read_text(encoding="utf-8") == "precious\n"


def test_cli_reports_an_escaping_log_in_one_line(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """`assumptions --add` through a linked log exits 2 without a traceback or a write."""
    init_committed_spec(git_repo)
    target = tmp_path_factory.mktemp("outside") / "notes.txt"
    target.write_text("precious\n", encoding="utf-8")
    (git_repo / ".specguard").mkdir(exist_ok=True)
    _link(git_repo / LOG, target)
    code, out = run_cli(git_repo, "assumptions", "--add", "appended through a link")
    assert (code, ESCAPES in out, "Traceback" in out) == (2, True, False)
    assert target.read_text(encoding="utf-8") == "precious\n"


def test_the_log_is_written_with_lf_line_endings(tmp_path: Path) -> None:
    """Each appended line ends in a bare LF on every OS, so Windows commits no CRLF."""
    repo = FsSpecRepository(tmp_path)
    repo.append_assumption(NOTE)
    repo.append_assumption(NOTE)
    raw = (tmp_path / LOG).read_bytes()
    assert (raw.count(b"\n"), raw.count(b"\r")) == (2, 0)
    assert repo.list_assumptions() == (NOTE, NOTE)
