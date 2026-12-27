"""How specguard calls git: one shared prefix, and what that prefix stops git from trusting."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.git_cli import GitCli, git_argv
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.conftest import git
from tests.fake_runners import FakeCommandRunner

PREFIX = ("git", "--no-replace-objects", "-c", "core.fsmonitor=false")
# The fsmonitor hook protocol: print a token, a NUL, then the changed paths. This one
# names none, which tells git that no file changed since it last looked.
QUIET_HOOK = "#!/bin/sh\nprintf 'token\\0'\n"


def _paths(root: Path, base: str = "HEAD") -> list[str]:
    """Return the paths specguard reports as changed since base, using real git."""
    changes = GitChangeSet(SubprocessRunner(root, max_output_bytes=None))
    return [change.path for change in changes.changes_since(base)]


def _commit_locked_test(root: Path, text: str) -> str:
    """Commit login.locked.test.py with the given text and return the new commit's sha."""
    (root / "login.locked.test.py").write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "locked test")
    return git(root, "rev-parse", "HEAD").strip()


def test_git_argv_puts_the_shared_prefix_before_the_subcommand() -> None:
    """Replace refs are ignored and fsmonitor is off for every command line."""
    assert git_argv("ls-files", "-z") == (*PREFIX, "ls-files", "-z")


def test_every_git_call_carries_the_prefix() -> None:
    """Ref, diff, listing and per-file hash lookups all go through git_argv."""
    flagged = CommandResult(exit_code=0, stdout="h a.py\0")
    runner = FakeCommandRunner({git_argv("ls-files", "-v", "-z"): flagged})
    GitChangeSet(runner).changes_since("HEAD")
    subcommands = [argv[len(PREFIX)] for argv, _ in runner.calls]
    assert all(argv[: len(PREFIX)] == PREFIX for argv, _ in runner.calls)
    assert subcommands == ["rev-parse", "diff", "ls-files", "ls-files", "hash-object", "rev-parse"]


def test_git_cli_returns_results_and_raises_only_when_output_is_required() -> None:
    """`run` hands back a failure as an answer; `output` turns it into an error."""
    failure = CommandResult(exit_code=1, stderr="fatal: no such thing\n")
    cli = GitCli(FakeCommandRunner({git_argv("show", "x"): failure}), timeout_s=7)
    assert cli.run("show", "x") == failure
    assert cli.output("status") == ""
    with pytest.raises(CommandExecutionError, match="git show failed: fatal: no such thing"):
        cli.output("show", "x")


def test_replace_ref_does_not_move_the_pinned_base(git_repo: Path) -> None:
    """Replacing the base commit with a later one hides the edits in between from plain git."""
    base = _commit_locked_test(git_repo, "assert True\n")
    weakened = _commit_locked_test(git_repo, "assert True  # weakened\n")
    git(git_repo, "replace", base, weakened)
    assert git(git_repo, "diff", "--name-only", base) == ""
    assert _paths(git_repo, base) == ["login.locked.test.py"]


def test_fsmonitor_hook_cannot_vouch_for_an_edited_file(git_repo: Path) -> None:
    """Git believes a hook that reports no changes; specguard's calls do not ask it."""
    _commit_locked_test(git_repo, "assert True\n")
    hook = git_repo / ".git" / "quiet-fsmonitor-hook"
    hook.write_text(QUIET_HOOK, encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    git(git_repo, "config", "core.fsmonitor", hook.as_posix())
    git(git_repo, "status")
    (git_repo / "login.locked.test.py").write_text("assert True  # weakened\n", encoding="utf-8")
    assert git(git_repo, "diff", "--name-only") == ""
    assert _paths(git_repo) == ["login.locked.test.py"]
