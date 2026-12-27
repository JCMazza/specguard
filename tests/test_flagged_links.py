"""Flagged index entries that are not plain files: symbolic links and submodules."""

from pathlib import Path

import pytest

from tests.conftest import change_set, git, init_repo

FLAGS = ["--skip-worktree", "--assume-unchanged"]


def _paths(root: Path) -> list[str]:
    """Return the paths reported as changed since HEAD, computed with real git."""
    return [change.path for change in change_set(root).changes_since("HEAD")]


def _link(path: Path, target: str) -> None:
    """Make path a symbolic link to target, replacing whatever file or link is there."""
    path.unlink(missing_ok=True)
    try:
        path.symlink_to(target)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")


def _commit_all(root: Path) -> None:
    """Commit everything in the work tree."""
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "more")


@pytest.fixture
def linked(git_repo: Path) -> Path:
    """Provide a repository with a committed link to a directory and one to a file."""
    (git_repo / "assets").mkdir()
    _link(git_repo / "current", "assets")
    _link(git_repo / "readme-link", "README.md")
    _commit_all(git_repo)
    return git_repo


@pytest.fixture
def with_submodule(git_repo: Path) -> Path:
    """Provide a repository with a committed submodule in sub/."""
    (git_repo / "sub").mkdir()
    init_repo(git_repo / "sub", commit=True)
    _commit_all(git_repo)
    return git_repo


@pytest.mark.parametrize("flag", FLAGS)
def test_untouched_flagged_links_are_not_changes(linked: Path, flag: str) -> None:
    """A link to a directory or a file is intact, also as the plain file some systems make it."""
    git(linked, "update-index", flag, "current", "readme-link")
    assert git(linked, "ls-files", "-s", "current").startswith("120000")
    assert _paths(linked) == []
    (linked / "readme-link").unlink()
    (linked / "readme-link").write_text("README.md", encoding="utf-8")
    assert _paths(linked) == []


def test_flagged_link_pointing_elsewhere_is_reported(linked: Path) -> None:
    """Retargeting a flagged link is invisible to git diff, yet reported."""
    git(linked, "update-index", "--assume-unchanged", "current", "readme-link")
    _link(linked / "current", "elsewhere")
    assert git(linked, "diff", "--name-only", "HEAD") == ""
    assert _paths(linked) == ["current"]


def test_flagged_file_replaced_by_a_link_is_reported(git_repo: Path) -> None:
    """A link in a file's place is a change, even one to a copy with the same content."""
    (git_repo / "copy.md").write_text("baseline\n", encoding="utf-8")
    git(git_repo, "update-index", "--assume-unchanged", "README.md")
    _link(git_repo / "README.md", "copy.md")
    assert (git_repo / "README.md").read_text(encoding="utf-8") == "baseline\n"
    assert _paths(git_repo) == ["README.md", "copy.md"]


def test_dangling_link_where_sparse_checkout_left_a_file_out_is_reported(git_repo: Path) -> None:
    """Something is on disk at the path, so the file is not merely left out."""
    for name in ("src/a.py", "docs/guide.md"):
        (git_repo / name).parent.mkdir()
        (git_repo / name).write_text("text\n", encoding="utf-8")
    _commit_all(git_repo)
    git(git_repo, "sparse-checkout", "set", "src")
    (git_repo / "docs").mkdir(exist_ok=True)
    _link(git_repo / "docs" / "guide.md", "nowhere")
    assert _paths(git_repo) == ["docs/guide.md"]


@pytest.mark.parametrize("flag", FLAGS)
def test_untouched_flagged_submodule_is_not_a_change(with_submodule: Path, flag: str) -> None:
    """The directory is the tracked entry: it has the commit checked out that the index holds."""
    git(with_submodule, "update-index", flag, "sub")
    assert git(with_submodule, "ls-files", "-s", "sub").startswith("160000")
    assert _paths(with_submodule) == []


def test_flagged_submodule_with_edits_or_another_commit_is_reported(with_submodule: Path) -> None:
    """Whatever makes git report an unflagged submodule makes a flagged one a change."""
    sub = with_submodule / "sub"
    git(with_submodule, "update-index", "--assume-unchanged", "sub")
    (sub / "new.txt").write_text("untracked\n", encoding="utf-8")
    assert _paths(with_submodule) == ["sub"]
    (sub / "new.txt").unlink()
    (sub / "README.md").write_text("edited\n", encoding="utf-8")
    assert _paths(with_submodule) == ["sub"]
    git(sub, "commit", "-q", "-a", "-m", "later")
    assert _paths(with_submodule) == ["sub"]


def test_flagged_submodule_that_was_never_checked_out_is_not_a_change(
    with_submodule: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """A plain clone leaves the submodule directory empty, which git reads as unchanged."""
    clone = tmp_path_factory.mktemp("clones") / "clone"
    git(with_submodule, "clone", "-q", with_submodule.as_uri(), str(clone))
    git(clone, "update-index", "--assume-unchanged", "sub")
    assert list((clone / "sub").iterdir()) == []
    assert _paths(clone) == []
