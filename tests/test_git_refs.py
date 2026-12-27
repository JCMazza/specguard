"""Why a ref names no commit: the advice depends on where git was asked."""

from pathlib import Path

import pytest

from specguard.domain.results import CommandResult
from specguard.infrastructure.git_cli import GitCli, git_argv
from specguard.infrastructure.git_refs import commit_query, why_unresolved
from tests.fake_runners import FakeCommandRunner

UNKNOWN = CommandResult(exit_code=1)
SHALLOW = git_argv("rev-parse", "--is-shallow-repository")
NO_HEAD = {git_argv(*commit_query("HEAD")): UNKNOWN}


def _why(
    results: dict[tuple[str, ...], CommandResult],
    ref: str = "nope",
    answer: CommandResult = UNKNOWN,
    root: Path = Path("/"),
) -> str:
    """Explain git's answer about ref, where git answers the later queries as scripted."""
    return why_unresolved(GitCli(FakeCommandRunner(results)), root, ref, answer)


def test_a_repository_with_history_is_not_told_to_make_a_first_commit() -> None:
    """HEAD resolves, so the ref is a typo or was never fetched."""
    assert _why({}) == (
        "Base ref 'nope' does not resolve to a commit: this repository has no such branch, tag "
        "or commit. Check the spelling; a branch that exists only on a remote needs `git fetch` "
        "first."
    )


def test_a_repository_without_a_commit_is_told_how_to_make_one() -> None:
    """Whatever ref was named, nothing can resolve before HEAD does."""
    assert _why(NO_HEAD) == (
        "Base ref 'nope' does not resolve to a commit: HEAD has no commit yet. Make an initial "
        "commit (git add -A && git commit -m baseline), then try again."
    )


@pytest.mark.parametrize(
    ("shallow", "advice"),
    [("true\n", "Run `git fetch --unshallow`."), ("false\n", "Check the id for a typing mistake")],
)
def test_a_full_id_is_missing_from_this_repository_whether_or_not_head_has_a_commit(
    shallow: str, advice: str
) -> None:
    """An id is never a spelling of a branch, so neither a fetch by name nor a commit helps."""
    results = NO_HEAD | {SHALLOW: CommandResult(exit_code=0, stdout=shallow)}
    message = _why(results, "a" * 40)
    assert message.startswith(f"Base commit {'a' * 40} is not in this repository")
    assert advice in message


def test_outside_a_repository_nothing_is_said_about_the_ref(tmp_path: Path) -> None:
    """Git's own reason is replaced by the words every command uses for such a root."""
    refused = CommandResult(exit_code=128, stderr="fatal: not a git repository")
    message = _why({}, answer=refused, root=tmp_path)
    assert message.startswith(f"Project root '{tmp_path}' is not in a git repository, and")
    assert "nope" not in message
