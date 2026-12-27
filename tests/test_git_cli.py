"""How specguard calls git: one shared prefix, and what that prefix stops git from trusting."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.git_cli import GitCli, failure_detail, git_argv
from tests.conftest import change_set, git
from tests.fake_runners import FakeCommandRunner, fake_git

PREFIX = (
    *("git", "--no-replace-objects", "-c", "core.fsmonitor=false"),
    *("-c", "core.hooksPath=/dev/null", "-c", "core.trustctime=true"),
    *("-c", "core.checkStat=default"),
)
# The fsmonitor hook protocol: print a token, a NUL, then the changed paths. This one
# names none, which tells git that no file changed since it last looked.
QUIET_HOOK = "#!/bin/sh\nprintf 'token\\0'\n"


def _paths(root: Path, base: str = "HEAD") -> list[str]:
    """Return the paths specguard reports as changed since base, using real git."""
    return [change.path for change in change_set(root).changes_since(base)]


def _commit_locked_test(root: Path, text: str) -> str:
    """Commit login.locked.test.py with the given text and return the new commit's sha."""
    (root / "login.locked.test.py").write_text(text, encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "locked test")
    return git(root, "rev-parse", "HEAD").strip()


def test_git_argv_puts_the_shared_prefix_before_the_subcommand() -> None:
    """No replace ref, no hook and no lax stat check decides anything on any command line."""
    assert git_argv("ls-files", "-z") == (*PREFIX, "ls-files", "-z")


def test_every_git_call_carries_the_prefix(tmp_path: Path) -> None:
    """Ref, diff, listing and hash lookups all go through git_argv."""
    flagged = CommandResult(exit_code=0, stdout=f"h 100644 {'b' * 40} 0\ta.py\0")
    runner = fake_git(tmp_path, {git_argv("ls-files", "-v", "-s", "-z"): flagged})
    (tmp_path / "a.py").write_text("a = 1\n", encoding="utf-8")
    GitChangeSet(runner, tmp_path).changes_since("HEAD")
    subcommands = [argv[len(PREFIX)] for argv, _ in runner.calls]
    assert all(argv[: len(PREFIX)] == PREFIX for argv, _ in runner.calls)
    assert subcommands[:2] == ["rev-parse", "rev-parse"]
    assert subcommands[2:6] == ["config", "ls-files", "diff", "ls-files"]
    assert subcommands[6:] == ["config", "ls-files", "ls-files", "ls-files", "hash-object"]


def test_git_cli_returns_results_and_raises_only_when_output_is_required() -> None:
    """`run` hands back a failure as an answer; `output` turns it into an error."""
    failure = CommandResult(exit_code=1, stderr="fatal: no such thing\n")
    cli = GitCli(FakeCommandRunner({git_argv("show", "x"): failure}), timeout_s=7)
    assert cli.run("show", "x") == failure
    assert cli.output("status") == ""
    with pytest.raises(CommandExecutionError, match="git show failed: fatal: no such thing"):
        cli.output("show", "x")


def test_failure_detail_is_one_line() -> None:
    """Git's multi-line advice is folded into one line; a timeout needs no stderr."""
    advice = "fatal: detected dubious ownership\nTo add an exception, call:\n\n\tgit config x\n"
    assert failure_detail(CommandResult(exit_code=128, stderr=advice)) == (
        "fatal: detected dubious ownership To add an exception, call: git config x"
    )
    assert failure_detail(CommandResult(exit_code=124, timed_out=True)) == "timed out"
    assert failure_detail(CommandResult(exit_code=1)) == ""


def test_probe_takes_exit_1_as_no_and_any_other_failure_as_an_error() -> None:
    """A lookup that times out or crashes is not a "no": treating it as one would hide changes."""
    results = {
        git_argv("rev-parse", "yes"): CommandResult(exit_code=0, stdout="abc123\n"),
        git_argv("rev-parse", "no"): CommandResult(exit_code=1),
        git_argv("rev-parse", "slow"): CommandResult(exit_code=124, timed_out=True),
        git_argv("rev-parse", "broken"): CommandResult(exit_code=128, stderr="fatal: bad\n"),
    }
    cli = GitCli(FakeCommandRunner(results))
    assert (cli.probe("rev-parse", "yes"), cli.probe("rev-parse", "no")) == ("abc123", None)
    with pytest.raises(CommandExecutionError, match="git rev-parse failed: timed out"):
        cli.probe("rev-parse", "slow")
    with pytest.raises(CommandExecutionError, match="git rev-parse failed: fatal: bad"):
        cli.probe("rev-parse", "broken")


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
