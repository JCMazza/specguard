"""Says why a ref names no commit, so that the advice fits the repository at hand."""

from specguard.domain.commit_id import is_full_id
from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.system_ports import CommandRunnerPort

_UNREADABLE = (
    "git cannot read the project: {detail}. "
    "Run specguard inside a git repository, or pass -C <repository>."
)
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
    """Return the git command that prints the commit ref names, or fails.

    ^{commit} rejects refs that exist but are not commits (e.g. annotated-tag trees).
    """
    return ("git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")


def unresolved(runner: CommandRunnerPort, ref: str, timeout_s: float) -> CommandExecutionError:
    """Build the error for a ref that commit_query could not resolve.

    Args:
        runner: Executes git in the project root.
        ref: What was asked for: a full commit id, a branch, HEAD.
        timeout_s: Timeout for each git call.
    """
    place = runner.run(("git", "rev-parse", "--is-inside-work-tree"), timeout_s)
    if not place.ok:
        detail = " ".join(place.stderr.split()) or "it did not answer"
        return CommandExecutionError(_UNREADABLE.format(detail=detail))
    explain = _missing_id if is_full_id(ref) else _missing_name
    return CommandExecutionError(explain(runner, timeout_s).format(ref=ref))


def _missing_id(runner: CommandRunnerPort, timeout_s: float) -> str:
    """Explain a full id: it was written down when the commit existed, so it is not here.

    It was mistyped, or the history that holds it was not fetched.
    """
    shallow = runner.run(("git", "rev-parse", "--is-shallow-repository"), timeout_s)
    return _CUT_OFF if shallow.stdout.strip() == "true" else _UNKNOWN_ID


def _missing_name(runner: CommandRunnerPort, timeout_s: float) -> str:
    """Explain a name: an initial commit is the advice only where HEAD has none."""
    return _UNKNOWN_NAME if runner.run(commit_query("HEAD"), timeout_s).ok else _NO_COMMITS
