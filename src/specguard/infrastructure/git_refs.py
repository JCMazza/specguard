"""Says why a ref names no commit, so that the advice fits the repository at hand."""

from pathlib import Path

from specguard.domain.commit_id import is_full_id
from specguard.domain.outside_git import outside_git
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_cli import GitCli, failure, failure_detail
from specguard.infrastructure.state_location import display_path
from specguard.infrastructure.subprocess_runner import EXIT_NOT_FOUND
from specguard.infrastructure.work_tree import enclosing_work_tree

_NOT_STARTED = "git could not be started ({detail}). Install git; check the project root exists."
_UNKNOWN_ID = (
    "Base commit {ref} is not in this repository. Check the id for a typing mistake, or "
    "fetch the branch that holds the commit."
)
_CUT_OFF = (
    "Base commit {ref} is not in this repository, which is a shallow clone without its older "
    "history. Run `git fetch --unshallow`."
)
_UNKNOWN_NAME = (
    "Base ref '{ref}' does not resolve to a commit: this repository has no such branch, tag or "
    "commit. Check the spelling; a branch that exists only on a remote needs `git fetch` first."
)
_NO_COMMITS = (
    "Base ref '{ref}' does not resolve to a commit: HEAD has no commit yet. Make an initial "
    "commit (git add -A && git commit -m baseline), then try again."
)


def commit_query(ref: str) -> tuple[str, ...]:
    """Return the git subcommand that prints the commit ref names, or exits with status 1.

    ^{commit} rejects refs that exist but are not commits (e.g. annotated-tag trees).
    """
    return ("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")


def why_unresolved(git: GitCli, root: Path, ref: str, result: CommandResult) -> str:
    """Say why commit_query did not name a commit, and what to do next.

    Args:
        git: Runs git in the project root.
        root: The resolved project root.
        ref: What was asked for: a full commit id, a branch, HEAD.
        result: How git answered commit_query(ref).
    """
    detail = failure_detail(result)
    if detail:
        return _no_answer(root, result, detail)
    explain = _missing_id if is_full_id(ref) else _missing_name
    return explain(git).format(ref=ref)


def _no_answer(root: Path, result: CommandResult, detail: str) -> str:
    """Describe a lookup that failed before git could say whether the ref exists."""
    if result.exit_code == EXIT_NOT_FOUND:
        return _NOT_STARTED.format(detail=detail)
    if enclosing_work_tree(root) is None:
        return outside_git(display_path(root))
    return str(failure("rev-parse", result))


def _missing_id(git: GitCli) -> str:
    """Explain a full id: it was written down when the commit existed, so it is not here.

    It was mistyped, or the history that holds it was not fetched.
    """
    shallow = git.probe("rev-parse", "--is-shallow-repository") == "true"
    return _CUT_OFF if shallow else _UNKNOWN_ID


def _missing_name(git: GitCli) -> str:
    """Explain a name: an initial commit is the advice only where HEAD has none."""
    return _NO_COMMITS if git.probe(*commit_query("HEAD")) is None else _UNKNOWN_NAME
