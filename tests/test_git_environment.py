"""Child processes do not inherit the variables that tell git where a repository is."""

import sys
from pathlib import Path

import pytest

from specguard.adapters.cli import app
from specguard.infrastructure.environment import GIT_LOCATION_VARS, child_environment
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from tests.cli_helpers import DONE, INTENT, RUNNER, WIDE, run_as_person, run_cli
from tests.conftest import git, init_repo

TRACKED_HERE = "git ls-files --error-unmatch specs/calc.spec.yaml"


def test_child_environment_drops_only_the_repository_location() -> None:
    """Every location variable goes; configuration and everything else stays, input untouched."""
    parent = {name: "/hook/repo" for name in GIT_LOCATION_VARS}
    parent |= {"PATH": "/usr/bin", "GIT_CONFIG_COUNT": "1", "GIT_AUTHOR_NAME": "A"}
    child = child_environment(parent)
    assert child == {"PATH": "/usr/bin", "GIT_CONFIG_COUNT": "1", "GIT_AUTHOR_NAME": "A"}
    assert {"GIT_DIR", "GIT_INDEX_FILE", "GIT_WORK_TREE"} <= GIT_LOCATION_VARS
    assert "GIT_DIR" in parent


def test_runner_starts_commands_in_the_environment_it_was_given(tmp_path: Path) -> None:
    """The injected environment replaces the inherited one for every command."""
    code = "import os; print(os.environ.get('GIT_DIR'), os.environ.get('SPECGUARD_PROBE'))"
    env = child_environment({"GIT_DIR": "/hook/repo/.git", "SPECGUARD_PROBE": "kept"})
    result = SubprocessRunner(tmp_path, env=env).run([sys.executable, "-c", code], timeout_s=10)
    assert result.stdout == "None kept\n"


def test_check_is_not_redirected_by_a_hooks_git_variables(
    git_repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """With a hook's GIT_DIR, index and work tree exported, git and invariants still run here."""
    other = init_repo(tmp_path_factory.mktemp("other"), commit=True)
    init = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", TRACKED_HERE)
    assert run_cli(git_repo, *init)[0] == run_as_person(git_repo, "approve", "--yes")[0] == 0
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "spec")
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    hook = {
        "GIT_DIR": str(other / ".git"),
        "GIT_INDEX_FILE": str(other / ".git" / "index"),
        "GIT_WORK_TREE": str(other),
    }
    result = RUNNER.invoke(app, ["-C", str(git_repo), "check"], env={**WIDE, **hook})
    assert (result.exit_code, "VERDICT: PASS" in result.output) == (0, True)
