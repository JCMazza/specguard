"""A spec that declares a directory could never pass, so it is refused when it is created."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.services.spec_service import SpecService
from tests.builders import make_draft
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import NO_SYMLINKS, change_set, git, init_repo
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeRepository


@pytest.fixture
def project(git_repo: Path) -> Path:
    """Provide a repository with a tracked src/ship.py."""
    (git_repo / "src").mkdir()
    (git_repo / "src" / "ship.py").write_text("x = 1\n", encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "source")
    return git_repo


def test_init_refuses_a_directory_and_leaves_no_spec_behind() -> None:
    """The refusal reads like the one for `src/`, and the same id can be used again."""
    repo, store = FakeRepository(), FakeApprovalStore()
    service = SpecService(repo, store, FakeChangeSet(directories=["src"]))
    refusal = r"^Invalid spec 'x': touches\.1: 'src' is not a .*: it names a directory\."
    with pytest.raises(SpecValidationError, match=refusal):
        service.init_spec(make_draft(touches=("a.py", "src")))
    assert (repo.files, store.active) == ({}, None)


@pytest.mark.parametrize("declared", ["src", "src/"])
def test_a_directory_is_refused_with_and_without_a_final_slash(
    project: Path, declared: str
) -> None:
    """The slash is not what makes it a directory."""
    code, out = run_cli(project, "init", "a", "-t", declared, *INTENT, "--check-cmd", "git -v")
    assert (code, "it names a directory. Declare each file" in out) == (2, True)


def test_only_a_directory_git_looks_into_is_one(project: Path) -> None:
    """A file and a path that does not exist yet can both be declared."""
    changes = change_set(project)
    paths = ("src", "src/ship.py", "src/new.py")
    assert [changes.is_directory(path) for path in paths] == [True, False, False]


def test_a_submodule_is_one_path_to_git(project: Path) -> None:
    """Git reports its new commit under exactly that path, so a spec can declare it."""
    (project / "vendored").mkdir()
    init_repo(project / "vendored", commit=True)
    git(project, "add", "vendored")
    assert not change_set(project).is_directory("vendored")


def test_a_link_to_a_directory_is_one_path_to_git(project: Path) -> None:
    """What git stores is the link."""
    try:
        (project / "link").symlink_to("src", target_is_directory=True)
    except OSError:
        pytest.skip(NO_SYMLINKS)
    assert not change_set(project).is_directory("link")
