"""Why a ref names no commit: the advice depends on where git was asked."""

import pytest

from specguard.domain.results import CommandResult
from specguard.infrastructure.git_refs import commit_query, unresolved
from tests.fake_runners import FakeCommandRunner

PLACE = ("git", "rev-parse", "--is-inside-work-tree")
SHALLOW = ("git", "rev-parse", "--is-shallow-repository")
FAILED = CommandResult(exit_code=128)
ADVICE = "Run specguard inside a git repository, or pass -C <repository>."


def _error(results: dict[tuple[str, ...], CommandResult], ref: str = "nope") -> str:
    """Return the message for ref when git answers as scripted, else succeeds."""
    return str(unresolved(FakeCommandRunner(results), ref, 1))


def test_a_repository_with_history_is_not_told_to_make_a_first_commit() -> None:
    """HEAD resolves, so the ref is a typo or was never fetched."""
    assert _error({}) == (
        "Base ref 'nope' does not resolve to a commit: this repository has no such branch, tag "
        "or commit. Check the spelling; a branch that exists only on a remote needs `git fetch` "
        "first."
    )


def test_a_repository_without_a_commit_is_told_how_to_make_one() -> None:
    """Whatever ref was named, nothing can resolve before HEAD does."""
    assert _error({commit_query("HEAD"): FAILED}) == (
        "Base ref 'nope' does not resolve to a commit: HEAD has no commit yet. Make an initial "
        "commit (git add -A && git commit -m baseline), then try again."
    )


@pytest.mark.parametrize(
    ("stderr", "detail"),
    [
        ("command not found on PATH: git", "command not found on PATH: git"),
        (
            "fatal: dubious ownership\nTo add:\n\tgit config\n",
            "fatal: dubious ownership To add: git config",
        ),
        ("", "it did not answer"),
    ],
)
def test_where_git_cannot_work_its_own_reason_is_quoted_on_one_line(
    stderr: str, detail: str
) -> None:
    """No repository, no git or an owner git distrusts: advice about the ref would mislead."""
    failed = CommandResult(exit_code=128, stderr=stderr)
    assert _error({PLACE: failed}) == f"git cannot read the project: {detail}. {ADVICE}"


@pytest.mark.parametrize(
    ("shallow", "advice"),
    [("true\n", "Run `git fetch --unshallow`."), ("false\n", "Check the id for a typing mistake")],
)
def test_a_full_id_is_missing_from_this_repository_whether_or_not_head_has_a_commit(
    shallow: str, advice: str
) -> None:
    """An id is never a spelling of a branch, so neither a fetch by name nor a commit helps."""
    results = {
        commit_query("HEAD"): FAILED,
        SHALLOW: CommandResult(exit_code=0, stdout=shallow),
    }
    message = _error(results, "a" * 40)
    assert message.startswith(f"Base commit {'a' * 40} is not in this repository")
    assert advice in message
