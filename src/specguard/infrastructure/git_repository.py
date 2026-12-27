"""Where the project's repository is: its top directory, its work tree, its missing refs."""

from pathlib import Path

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_cli import GitCli, failure_detail
from specguard.infrastructure.subprocess_runner import EXIT_NOT_FOUND

BASELINE = "git add -A && git commit -m baseline"


def repository_top(root: Path) -> Path | None:
    """Return the nearest directory at or above root that holds a `.git` entry, if any."""
    return next((d for d in (root, *root.parents) if (d / ".git").exists()), None)


def _same_directory(one: Path, other: Path) -> bool:
    """Return True if both paths name one existing directory, however each is spelled."""
    try:
        return one.samefile(other)
    except OSError:
        return False


def require_project_work_tree(git: GitCli, root: Path) -> None:
    """Fail closed unless git's work tree is the repository directory that holds root.

    `core.worktree` and GIT_WORK_TREE point git at another directory. Its diff and file
    listings would then describe that directory, while rules read files and invariant
    commands run in the project root.

    Raises:
        CommandExecutionError: The work tree is redirected, or git has none.
    """
    answer = git.output("rev-parse", "--is-inside-work-tree", "--show-cdup", "--show-toplevel")
    inside, way_up, reported = [*answer.splitlines(), "", "", ""][:3]
    top = repository_top(root)
    # The way up from root is a run of `../`, so the decision never rests on the path git
    # prints. That path is decoded, and a directory name that is not UTF-8 does not
    # survive decoding; it only serves the message.
    if inside == "true" and top is not None and _same_directory(root / way_up, top):
        return
    msg = (
        f"git's work tree is '{reported}', not the repository that holds '{root}'. "
        "Unset core.worktree (git config --unset core.worktree) and GIT_WORK_TREE."
    )
    raise CommandExecutionError(msg)


def explain_unresolved(git: GitCli, root: Path, ref: str, result: CommandResult) -> str:
    """Say why `git rev-parse` did not resolve ref to a commit, and what to do next."""
    detail = failure_detail(result)
    if detail:
        return _no_answer(root, result, detail)
    unresolved = f"Base ref '{ref}' does not resolve to a commit"
    if ref == "HEAD":
        return f"{unresolved}: the repository has no initial commit yet. Create one ({BASELINE})."
    if git.probe("rev-parse", "--is-shallow-repository") == "true":
        return f"{unresolved}: this clone is shallow. Fetch the history (git fetch --unshallow)."
    return f"{unresolved}: check the name, or fetch the branch that contains it."


def _no_answer(root: Path, result: CommandResult, detail: str) -> str:
    """Describe a lookup that failed before git could say whether the ref exists."""
    if result.exit_code == EXIT_NOT_FOUND:
        return f"git could not be started ({detail}). Install git; check the project root exists."
    if repository_top(root) is None:
        return f"'{root}' is not inside a git repository. Run `git init`, then {BASELINE}."
    return f"git rev-parse failed: {detail}"
