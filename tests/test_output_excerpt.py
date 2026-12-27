"""The excerpt of a failed command's output: short, and likely to hold the failure."""

import json
import sys
from pathlib import Path

import pytest

from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.results import CommandResult
from specguard.rules.output_excerpt import MAX_LINE_CHARS, MAX_LINES, excerpt
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git
from tests.mcp_helpers import call

PASSED = [f"ok {number} - passes" for number in range(2, 30)]
TOTALS = ["# fail 1", "# skipped 0", "# todo 0", "# duration_ms 146.5"]


def _lines(stdout: str = "", stderr: str = "") -> tuple[str, ...]:
    """Return the excerpt of a command that exited 1 with this output."""
    return excerpt(CommandResult(exit_code=1, stdout=stdout, stderr=stderr))


def test_short_output_is_shown_whole_without_its_blank_lines() -> None:
    """The indentation inside the output is kept; blank lines and trailing spaces go."""
    out = "\n--- FAIL: TestA (0.00s)\n\n\ta_test.go:3: got 1, want 2  \r\nFAIL\n"
    assert _lines(out) == ("--- FAIL: TestA (0.00s)", "        a_test.go:3: got 1, want 2", "FAIL")
    assert _lines(" \n") == ()


def test_both_streams_are_read_standard_output_first() -> None:
    """`npm test` names the script on stdout while jest reports the failure on stderr."""
    assert _lines("> jest\n", "FAIL a.test.js\n") == ("> jest", "FAIL a.test.js")


def test_long_output_without_a_named_failure_keeps_its_last_lines() -> None:
    """Most tools end with what went wrong."""
    assert _lines("\n".join(PASSED)) == tuple(PASSED[-MAX_LINES:])


@pytest.mark.parametrize(
    "failure",
    [
        "not ok 1 - adds tags",
        "    not ok 1 - adds tags in a suite",
        "--- FAIL: TestRefill (0.00s)",
        "thread 'a' (11393) panicked at src/lib.rs:1:17:",
        "FAILED tests/test_a.py::test_a - AssertionError",
        " FAIL  src/tags.test.ts > adds tags",
    ],
)
def test_a_failure_named_above_the_last_lines_is_not_lost(failure: str) -> None:
    """The first failure and what follows it are shown, then a gap, then the totals.

    Of node's totals the counters at zero and the duration are left out.
    """
    shown = _lines("\n".join(["setup", failure, *PASSED, *TOTALS]))
    assert shown == (failure, *PASSED[:9], "[...]", *PASSED[-3:], "# fail 1")
    assert len(shown) == MAX_LINES


@pytest.mark.parametrize("line", ["# fail 0", "error: retrying", "it was not ok", "0 FAILED"])
def test_a_line_that_only_mentions_failure_does_not_move_the_excerpt(line: str) -> None:
    """A passing test may log an error; the end of the output is the better guess then."""
    assert _lines("\n".join([line, *PASSED])) == tuple(PASSED[-MAX_LINES:])


def test_colour_codes_are_removed_before_a_line_is_read() -> None:
    """A runner that forces colour is excerpted like one that does not, links included."""
    link = "\x1b]8;;file:///a.ts\x1b\\a.ts\x1b]8;;\x07"
    shown = _lines("\n".join([f"\x1b[1;31m FAIL \x1b[0m {link}", "\x1b[2K", *PASSED]))
    assert (shown[0], shown[1]) == (" FAIL  a.ts", PASSED[0])


def test_no_other_control_code_survives_either() -> None:
    """Character sets, a bell and an unfinished sequence say nothing about the failure."""
    assert _lines("done\x1b(B\x1b[m\nbe\x07ep\x00 \x1b\n\x1b[?25h\n") == ("done", "beep")
    assert _lines("\x1b]0;a title without an end\nerror: boom\n") == ("error: boom",)


def test_an_enormous_line_is_cut() -> None:
    """A minified bundle in an error message cannot fill an agent's context."""
    exact, longer = "x" * MAX_LINE_CHARS, "y" * 5000
    assert _lines(f"{exact}\n{longer}") == (exact, "y" * MAX_LINE_CHARS + "...")


def test_the_scorecard_the_json_and_the_mcp_result_show_the_failure(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real failing command: every reader sees its output under the finding."""
    program = "print('--- FAIL: TestA'); print('  got 1, want 2'); raise SystemExit(3)"
    command = f'"{Path(sys.executable).as_posix()}" -c "{program}"'
    run_cli(git_repo, "init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", command)
    run_as_person(git_repo, "approve", "--yes")
    git(git_repo, "add", "-A")
    card = run_cli(git_repo, "check")[1]
    report = json.loads(run_cli(git_repo, "check", "--json")[1])
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    (finding,) = report["results"][-1]["findings"]
    assert finding.startswith("checks-pass: exit 3 (")
    assert finding.endswith("\n    --- FAIL: TestA\n      got 1, want 2")
    assert "│     --- FAIL: TestA " in card
    assert "│       got 1, want 2 " in card
    assert call("verify_implementation")["results"] == report["results"]
