"""Changes git reports without line counts, against real repositories."""

from pathlib import Path

import pytest

from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.rules.diff_budget_rule import DiffBudgetRule
from tests.builders import make_ctx, make_spec
from tests.conftest import change_set, git, init_repo


def _commit(root: Path, path: str, text: str) -> None:
    """Commit one file with the given text."""
    (root / path).write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", path)


def test_diff_attribute_cannot_zero_the_line_budget(git_repo: Path) -> None:
    """`-diff` in .git/info/attributes changes no path, yet git stops counting the file's lines."""
    _commit(git_repo, "big.py", "x = 1\n")
    (git_repo / ".git" / "info").mkdir(exist_ok=True)
    (git_repo / ".git" / "info" / "attributes").write_text("*.py -diff\n", encoding="utf-8")
    (git_repo / "big.py").write_text("x = 1\n" * 40, encoding="utf-8")
    changes = change_set(git_repo).changes_since("HEAD")
    spec = make_spec().model_copy(update={"policy": Policy(max_diff_lines=10)})
    result = DiffBudgetRule(FsSpecRepository(git_repo)).evaluate(make_ctx(spec, diff=changes))
    assert git(git_repo, "diff", "--numstat", "HEAD") == "-\t-\tbig.py\n"
    assert changes == (FileChange(path="big.py", binary=True),)
    assert (result.status, result.findings) == (RuleStatus.FAIL, ("changed lines: 40 > 10",))


@pytest.mark.parametrize("separate_git_dir", [False, True])
def test_nested_repository_is_one_path_ending_in_a_slash(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory, separate_git_dir: bool
) -> None:
    """Git does not look inside a directory with its own .git, be it a directory or a gitfile."""
    (git_repo / "vendor").mkdir()
    (git_repo / "vendor" / "lib.py").write_text("x = 1\n" * 500, encoding="utf-8")
    elsewhere = tmp_path_factory.mktemp("elsewhere") / "vendor.git"
    location = ("--separate-git-dir", str(elsewhere)) if separate_git_dir else ()
    git(git_repo / "vendor", "init", "-q", *location)
    assert (git_repo / "vendor" / ".git").is_file() is separate_git_dir
    assert change_set(git_repo).changes_since("HEAD") == (
        FileChange(path="vendor/", untracked=True),
    )


def test_submodule_change_cannot_be_hidden_by_configuration(git_repo: Path) -> None:
    """`diff.ignoreSubmodules=all` silences plain git diff; specguard's diff overrides it."""
    (git_repo / "sub").mkdir()
    init_repo(git_repo / "sub", commit=True)
    git(git_repo, "add", "sub")
    git(git_repo, "commit", "-q", "-m", "submodule")
    _commit(git_repo / "sub", "more.txt", "more\n")
    git(git_repo, "config", "diff.ignoreSubmodules", "all")
    assert git(git_repo, "diff", "--name-only", "HEAD") == ""
    assert change_set(git_repo).changes_since("HEAD") == (
        FileChange(path="sub", added=1, deleted=1),
    )
