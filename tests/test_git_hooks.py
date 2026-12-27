"""No hook of the repository runs when specguard asks git something."""

import os
from pathlib import Path

from tests.conftest import change_set, git


def _age(path: Path, seconds: int) -> None:
    """Give an unchanged file another time stamp, so that git refreshes its index."""
    os.utime(path, (seconds, seconds))


def test_the_hook_that_a_diff_calls_does_not_run(git_repo: Path) -> None:
    """`git diff` calls post-index-change once it has written back a refreshed index."""
    hook, ran = git_repo / ".git" / "hooks" / "post-index-change", git_repo / ".git" / "ran"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\ntouch .git/ran\n", encoding="utf-8", newline="\n")
    hook.chmod(0o755)
    _age(git_repo / "README.md", 1_000_000_000)
    assert change_set(git_repo).changes_since("HEAD") == ()
    assert not ran.exists()
    _age(git_repo / "README.md", 1_100_000_000)
    git(git_repo, "diff", "HEAD")
    assert ran.exists()
