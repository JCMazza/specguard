"""The assumption log: a regular file in a real directory, written with LF line endings."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.infrastructure.fs_repository import FsSpecRepository
from tests.cli_helpers import init_committed_spec, run_cli
from tests.conftest import git

NOTE = Assumption(spec_id="demo", text="a guess", logged_at=datetime(2026, 1, 1, tzinfo=UTC))
STORED = NOTE.model_dump_json() + "\n"
DIRECTORY = ".specguard"
LOG = f"{DIRECTORY}/assumptions.jsonl"


def _link(link: Path, target: Path) -> None:
    """Create a symlink, skipping the test where the OS account may not."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")


def _assert_refused(root: Path, linked: str) -> None:
    """Assert that appending and reading both fail in one line that names the linked path."""
    repo = FsSpecRepository(root)
    for operation in (lambda: repo.append_assumption(NOTE), repo.list_assumptions):
        with pytest.raises(SpecValidationError, match=re.escape(f"'{linked}' is a symbolic link")):
            operation()


@pytest.mark.parametrize("target", ["../outside", "notes", ".git"])
def test_a_linked_log_directory_is_refused(tmp_path: Path, target: str) -> None:
    """A .specguard that is a link is refused, whether it leaves the project or stays inside."""
    root = tmp_path / "project"
    destination = (root / target).resolve()
    for directory in (root, destination):
        directory.mkdir()
    (destination / "assumptions.jsonl").write_text(STORED, encoding="utf-8")
    _link(root / DIRECTORY, destination)
    _assert_refused(root, DIRECTORY)
    assert [path.name for path in destination.iterdir()] == ["assumptions.jsonl"]
    assert (destination / "assumptions.jsonl").read_text(encoding="utf-8") == STORED


@pytest.mark.parametrize("target", ["../outside.txt", "calc.py", ".git/hooks/pre-commit"])
def test_a_linked_log_is_refused(tmp_path: Path, target: str) -> None:
    """A log that is a link is refused: an append would land in the file it points at."""
    root = tmp_path / "project"
    destination = (root / target).resolve()
    for directory in (root / DIRECTORY, destination.parent):
        directory.mkdir(parents=True, exist_ok=True)
    destination.write_text("precious\n", encoding="utf-8")
    _link(root / LOG, destination)
    _assert_refused(root, LOG)
    assert destination.read_text(encoding="utf-8") == "precious\n"


def test_a_dangling_or_looping_log_link_is_refused(tmp_path: Path) -> None:
    """A link to nothing, or to itself, is refused the same way and creates no file."""
    (tmp_path / DIRECTORY).mkdir()
    for target in (tmp_path / "missing.txt", tmp_path / LOG):
        (tmp_path / LOG).unlink(missing_ok=True)
        _link(tmp_path / LOG, target)
        _assert_refused(tmp_path, LOG)
    assert not (tmp_path / "missing.txt").exists()


def test_cli_refuses_to_append_through_a_log_linked_to_a_git_hook(git_repo: Path) -> None:
    """`assumptions --add` exits 2 in one line and the hook keeps its content."""
    init_committed_spec(git_repo)
    hook = git_repo / ".git" / "hooks" / "pre-commit"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\n", encoding="utf-8")
    (git_repo / DIRECTORY).mkdir()
    _link(git_repo / LOG, hook)
    code, out = run_cli(git_repo, "assumptions", "--add", "$(touch HOOKED)")
    assert (code, "is a symbolic link" in out, "Traceback" in out) == (2, True, False)
    assert hook.read_text(encoding="utf-8") == "#!/bin/sh\n"


def test_the_log_is_written_with_lf_line_endings(tmp_path: Path) -> None:
    """Each appended line ends in a bare LF on every OS, so Windows commits no CRLF."""
    repo = FsSpecRepository(tmp_path)
    repo.append_assumption(NOTE)
    repo.append_assumption(NOTE)
    raw = (tmp_path / LOG).read_bytes()
    assert (raw.count(b"\n"), raw.count(b"\r")) == (2, 0)
    assert repo.list_assumptions() == (NOTE, NOTE)


def test_this_repository_merges_two_branches_of_the_log(git_repo: Path) -> None:
    """Under the .gitattributes shipped here, assumptions logged on two branches both survive."""
    shipped = Path(__file__).resolve().parents[1] / ".gitattributes"
    (git_repo / ".gitattributes").write_bytes(shipped.read_bytes())
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "attributes")
    init_committed_spec(git_repo)
    for branch in ("left", "right"):
        git(git_repo, "checkout", "-q", "-b", branch, "main")
        assert run_cli(git_repo, "assumptions", "--add", f"{branch} guess")[0] == 0
        git(git_repo, "add", "-A")
        git(git_repo, "commit", "-q", "-m", branch)
    git(git_repo, "merge", "-q", "--no-edit", "left")
    code, out = run_cli(git_repo, "assumptions", "--all")
    assert (code, "left guess" in out, "right guess" in out) == (0, True, True)
