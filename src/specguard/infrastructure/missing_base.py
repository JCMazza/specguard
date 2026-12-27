"""Why a ref names no commit here, in one line that says what to do about it."""

from specguard.domain.commit_id import is_full_id
from specguard.domain.system_ports import CommandRunnerPort

_NO_COMMIT = (
    "Base ref '{ref}' does not resolve to a commit. Make sure the project is "
    "a git repository with an initial commit (git add -A && git commit -m baseline)."
)
_UNKNOWN_ID = (
    "Base commit {ref} is not in this repository. Check the id for a typing mistake, or "
    "fetch the branch that holds the commit."
)
_CUT_OFF = (
    "Base commit {ref} is not in this repository, which is a shallow clone without its older "
    "history. Run `git fetch --unshallow`."
)


def why_missing(runner: CommandRunnerPort, timeout_s: float, ref: str) -> str:
    """Explain why git found no commit for ref.

    A full id was written down when the commit existed, so its absence is about this
    repository: the id was mistyped, or the history that holds it was not fetched.

    Args:
        runner: Executes git in the project root.
        timeout_s: Timeout for the git call.
        ref: What was asked for: a full commit id, a branch, HEAD.
    """
    shallow = runner.run(("git", "rev-parse", "--is-shallow-repository"), timeout_s)
    if not (is_full_id(ref) and shallow.ok):
        return _NO_COMMIT.format(ref=ref)
    reason = _CUT_OFF if shallow.stdout.strip() == "true" else _UNKNOWN_ID
    return reason.format(ref=ref)
