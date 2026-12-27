"""Says why a ref names no commit, so that the advice fits the repository at hand."""

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.system_ports import CommandRunnerPort


def commit_query(ref: str) -> tuple[str, ...]:
    """Return the git command that prints the commit ref names, or fails.

    ^{commit} rejects refs that exist but are not commits (e.g. annotated-tag trees).
    """
    return ("git", "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")


def unresolved(runner: CommandRunnerPort, ref: str, timeout_s: float) -> CommandExecutionError:
    """Build the error for a ref that commit_query could not resolve.

    An initial commit is the advice only where HEAD has none; in a repository with history
    the ref itself is wrong, and outside a repository neither would help.
    """
    place = runner.run(("git", "rev-parse", "--is-inside-work-tree"), timeout_s)
    if not place.ok:
        detail = " ".join(place.stderr.split()) or "it did not answer"
        advice = "Run specguard inside a git repository, or pass -C <repository>."
        return CommandExecutionError(f"git cannot read the project: {detail}. {advice}")
    if runner.run(commit_query("HEAD"), timeout_s).ok:
        reason = (
            "this repository has no such branch, tag or commit. Check the spelling; "
            "a branch that exists only on a remote needs `git fetch` first."
        )
    else:
        reason = (
            "HEAD has no commit yet. Make an initial commit "
            "(git add -A && git commit -m baseline), then try again."
        )
    return CommandExecutionError(f"Base ref '{ref}' does not resolve to a commit: {reason}")
