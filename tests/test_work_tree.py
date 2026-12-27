"""Where the project's repository is, and the work trees specguard refuses to measure."""

import os
from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.infrastructure.work_tree import enclosing_work_tree
from tests.conftest import change_set, git, init_repo
from tests.fake_runners import WORK_TREE, FakeCommandRunner, fake_git, work_tree_answer

REDIRECTED = "git's work tree is '.*', not the repository that holds '.*project'"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Provide a committed repository in tmp_path/project, next to an empty tmp_path/shadow."""
    (tmp_path / "project" / "inner").mkdir(parents=True)
    (tmp_path / "shadow").mkdir()
    return init_repo(tmp_path / "project", commit=True)


def test_the_enclosing_work_tree_is_the_nearest_directory_holding_a_git_entry(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """The search starts at the root itself and walks up; outside any repository it finds none."""
    (git_repo / "pkg" / "deep").mkdir(parents=True)
    assert enclosing_work_tree(git_repo) == git_repo
    assert enclosing_work_tree(git_repo / "pkg" / "deep") == git_repo
    assert enclosing_work_tree(tmp_path_factory.mktemp("plain")) is None


@pytest.mark.parametrize("target", ["shadow", ".", "project/inner"])
def test_core_worktree_redirect_fails_closed(project: Path, target: str) -> None:
    """A sibling copy, the parent directory or a subdirectory: git would describe the wrong tree."""
    (project / "README.md").write_text("rewritten where git is not looking\n", encoding="utf-8")
    git(project, "config", "core.worktree", (project.parent / target).as_posix())
    with pytest.raises(CommandExecutionError, match=REDIRECTED):
        change_set(project).changes_since("HEAD")


def test_inherited_git_work_tree_fails_closed(project: Path) -> None:
    """A runner that lets GIT_WORK_TREE through is caught by the same check."""
    env = {**os.environ, "GIT_WORK_TREE": str(project.parent / "shadow")}
    runner = SubprocessRunner(project, max_output_bytes=None, env=env)
    with pytest.raises(CommandExecutionError, match=REDIRECTED):
        GitChangeSet(runner, project).changes_since("HEAD")


def test_work_tree_that_cannot_be_matched_to_the_repository_fails_closed(tmp_path: Path) -> None:
    """No .git above the root, a way up that leads nowhere, or a root outside the work tree."""
    project = tmp_path / "project"
    project.mkdir()
    here = work_tree_answer("true", "", project)
    with pytest.raises(CommandExecutionError, match=REDIRECTED):
        GitChangeSet(FakeCommandRunner({WORK_TREE: here}), project).changes_since("HEAD")
    nowhere = work_tree_answer("true", "nowhere/", project / "nowhere")
    outside = work_tree_answer("false", "", project)
    for answer in (nowhere, outside):
        with pytest.raises(CommandExecutionError, match=REDIRECTED):
            GitChangeSet(fake_git(project, {WORK_TREE: answer}), project).changes_since("HEAD")


def test_work_tree_check_does_not_compare_the_path_git_prints(tmp_path: Path) -> None:
    """A directory name that is not UTF-8 arrives with U+FFFD in it; the way up holds no name."""
    project = tmp_path / "project"
    project.mkdir()
    garbled = work_tree_answer("true", "", "/somewhere/caf\ufffd-proj")
    runner = fake_git(project, {WORK_TREE: garbled})
    assert GitChangeSet(runner, project).changes_since("HEAD") == ()


def test_core_worktree_naming_the_repository_itself_is_accepted(project: Path) -> None:
    """Submodules and `git init --separate-git-dir` set core.worktree to their own directory."""
    git(project, "config", "core.worktree", project.as_posix())
    (project / "README.md").write_text("edited\n", encoding="utf-8")
    assert change_set(project).changes_since("HEAD") == (
        FileChange(path="README.md", added=1, deleted=1),
    )


def test_linked_worktree_is_accepted(project: Path) -> None:
    """A linked worktree's `.git` is a file; its own directory is still its work tree."""
    linked = project.parent / "linked"
    git(project, "worktree", "add", "-q", "-b", "side", str(linked))
    (linked / "new.py").write_text("x = 1\n", encoding="utf-8")
    assert change_set(linked).changes_since("HEAD") == (FileChange(path="new.py", untracked=True),)
