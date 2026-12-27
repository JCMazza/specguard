"""Files that are there but cannot be read: said so, never 'missing' and never a crash."""

from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.domain.exceptions import SpecNotFoundError, SpecValidationError
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.services.framing_service import FramingService
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import git
from tests.fake_runners import FakeRepoScanner

# What Windows PowerShell 5 writes for `"id: demo" > demo.spec.yaml`.
UTF_16 = "id: demo\n".encode("utf-16")
UNREADABLE = "Spec '{path}' is not a readable UTF-8 text file. Save it as UTF-8 text."


def test_a_spec_in_another_encoding_is_unreadable_not_missing(git_repo: Path) -> None:
    """The user can see the file, so 'does not exist' would send them looking elsewhere."""
    (git_repo / "demo.spec.yaml").write_bytes(UTF_16)
    with pytest.raises(SpecValidationError) as caught:
        FsSpecRepository(git_repo).load_spec("demo.spec.yaml")
    assert str(caught.value) == UNREADABLE.format(path="demo.spec.yaml")
    code, out = run_cli(git_repo, "use", "demo.spec.yaml")
    assert (code, "is not a readable UTF-8 text file" in out) == (EXIT_ERROR, True)


@pytest.mark.parametrize("path", ["specs", "specs/dir.spec.yaml", "."])
def test_a_directory_given_as_a_spec_is_named_as_one(git_repo: Path, path: str) -> None:
    """Advice to save it as UTF-8 would make no sense; the user left out the file name."""
    (git_repo / "specs" / "dir.spec.yaml").mkdir(parents=True)
    refusal = f"Spec '{path}' is a directory. Name a spec file, such as specs/<id>.spec.yaml."
    assert run_cli(git_repo, "use", path) == (EXIT_ERROR, f"error: {refusal}\n")


def test_a_symbolic_link_loop_reads_as_unavailable(tmp_path: Path) -> None:
    """Python 3.12 raises RuntimeError for a loop; a file or directory behind one is skipped."""
    try:
        for loop in ("loop.py", "loop.spec.yaml", "looped"):
            (tmp_path / loop).symlink_to(loop)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    repo = FsSpecRepository(tmp_path)
    assert [repo.read_file(path) for path in ("loop.py", "looped/a.py")] == [None, None]
    assert repo.read_source("loop.py", 100) is None
    frame = FramingService(FakeRepoScanner(("loop.py",)), repo).frame("fix the loop")
    assert [candidate.path for candidate in frame.candidates] == ["loop.py"]
    with pytest.raises(SpecNotFoundError, match="does not exist"):
        repo.load_spec("loop.spec.yaml")


@pytest.mark.parametrize("path", ["a\x00b.py", "pkg\x00/a.py"])
def test_a_path_with_a_nul_in_it_reads_as_unavailable(tmp_path: Path, path: str) -> None:
    """The OS answers such a path with ValueError; a hand-written `touches` entry can hold one."""
    repo = FsSpecRepository(tmp_path)
    assert (repo.read_file(path), repo.read_source(path, 100)) == (None, None)


def test_init_where_the_spec_directory_cannot_be_made_exits_2_in_one_line(git_repo: Path) -> None:
    """A filesystem refusal is the user's to fix: no traceback, and not the 'failed' exit code."""
    (git_repo / "specs").write_text("a file where the directory belongs\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "occupy specs")
    code, out = run_cli(git_repo, "init", "calc", "-t", "calc.py", *INTENT)
    assert (code, "Traceback" in out) == (EXIT_ERROR, False)
    assert out.startswith("error: ")
    assert "`specguard -v <command>` shows where it happened." in " ".join(out.split())
