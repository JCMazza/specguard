"""Nobody is there: real processes without a terminal, in a suite run with the override set."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_DECLINED, HEADLESS_APPROVAL_ENV
from tests.cli_helpers import INTENT, init_committed_spec, run_as_person, run_cli

# What the `specguard` console script runs.
RUN = "from specguard.adapters.cli import app; app()"
INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
REFUSAL = (
    "Approval needs an interactive terminal, and this command has none. A person runs "
    "`specguard approve` directly in a terminal; an agent asks the user to do so."
)
# Writes what a process makes of its own standard input to the file named as its argument.
PROBE = (
    "import pathlib, sys; from specguard.adapters.terminal import is_terminal; "
    "pathlib.Path(sys.argv[1]).write_text(str(is_terminal(sys.stdin, sys.platform)))"
)
# Runs its arguments as a command that has no standard input at all.
NO_STDIN = ("sh", "-c", 'exec "$@" <&-', "sh")


@pytest.fixture(scope="module", autouse=True)
def override_exported() -> Iterator[None]:
    """Export the override around this module, as a CI job or a dogfooding shell has it."""
    with pytest.MonkeyPatch.context() as shell:
        shell.setenv(HEADLESS_APPROVAL_ENV, "1")
        yield


def _specguard(root: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    """Run the real CLI in a process of its own, with the null device as standard input."""
    command = [sys.executable, "-c", RUN, "-C", str(root), *args]
    settings = os.environ | {"COLUMNS": "200", "PYTHONIOENCODING": "utf-8"} | env
    return subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        encoding="utf-8",
        env=settings,
        check=False,
    )


def test_a_test_does_not_inherit_the_override_from_the_shell(git_repo: Path) -> None:
    """With the override exported around the suite, a test's bare shell still holds nobody."""
    assert HEADLESS_APPROVAL_ENV not in os.environ
    assert run_cli(git_repo, *INIT)[0] == 0
    code, out = run_cli(git_repo, "approve", "--yes")
    assert (code, REFUSAL in out) == (2, True)


def test_approve_with_the_null_device_as_input_records_nothing(git_repo: Path) -> None:
    """`approve --yes < NUL`, the way agent harnesses start commands, is refused on every OS."""
    assert run_cli(git_repo, *INIT)[0] == 0
    refused = _specguard(git_repo, "approve", "--yes")
    assert (refused.returncode, REFUSAL in refused.stderr) == (2, True)
    assert "Approval: NOT APPROVED" in _specguard(git_repo, "show").stdout


def test_use_with_the_null_device_as_input_keeps_no_stored_approval(git_repo: Path) -> None:
    """Switching to an approved spec from such a process activates it unapproved, and says so."""
    init_committed_spec(git_repo)
    used = _specguard(git_repo, "use", "specs/calc.spec.yaml")
    assert (used.returncode, "Approval: NOT APPROVED" in used.stdout) == (0, True)
    assert "no stored approval was kept" in used.stdout
    assert "Approval: NOT APPROVED" in run_as_person(git_repo, "show")[1]


def test_the_override_with_the_null_device_declines_at_the_prompt(git_repo: Path) -> None:
    """Let through by the override, a question that meets the end of input is a no."""
    assert run_cli(git_repo, *INIT)[0] == 0
    declined = _specguard(git_repo, "approve", **{HEADLESS_APPROVAL_ENV: "1"})
    assert declined.returncode == EXIT_DECLINED
    assert declined.stdout.rstrip().endswith("Not approved. Nothing was recorded.")


@pytest.mark.skipif(sys.platform == "win32", reason="needs a POSIX shell to close standard input")
def test_the_override_without_any_standard_input_declines_cleanly(git_repo: Path) -> None:
    """`approve <&-` under the override says no in one line: no question, no traceback."""
    assert run_cli(git_repo, *INIT)[0] == 0
    command = [*NO_STDIN, sys.executable, "-c", RUN, "-C", str(git_repo), "approve"]
    settings = os.environ | {HEADLESS_APPROVAL_ENV: "1"}
    ran = subprocess.run(command, capture_output=True, encoding="utf-8", env=settings, check=False)
    assert (ran.returncode, "Traceback" in ran.stderr) == (EXIT_DECLINED, False)
    assert ran.stdout.rstrip().endswith("Not approved. Nothing was recorded.")
    assert "Approve this contract" not in ran.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows tells a console from a tty")
def test_a_windows_console_is_still_a_terminal(tmp_path: Path) -> None:
    """A process given a console of its own finds a person there, so people can still approve."""
    answer = tmp_path / "answer.txt"
    own_console = subprocess.CREATE_NEW_CONSOLE if sys.platform == "win32" else 0
    command = [sys.executable, "-c", PROBE, str(answer)]
    subprocess.run(command, creationflags=own_console, check=True)
    assert answer.read_text(encoding="utf-8") == "True"
