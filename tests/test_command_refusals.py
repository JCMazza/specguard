"""A command that needs a shell is refused wherever a spec's command is written or read."""

import json
from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.wiring import ROOT_ENV
from tests.cli_helpers import INTENT, init_committed_spec, run_as_person, run_cli
from tests.mcp_helpers import Arguments, call

CALC = "specs/calc.spec.yaml"
INVALID = "Invalid spec 'calc': command: Value error"
NO_SHELL = (
    "{word!r} is shell syntax: commands run without a shell; "
    'use `sh -c "..."` or `env NAME=value ...` (quote the word to pass it literally)'
)
# Each line would do something else than it says, or nothing, when no shell reads it.
SHELL_LINES = [
    ("echo ok;pytest -q", "ok;pytest"),
    ("pytest -q || true", "||"),
    ("FOO=1 pytest", "FOO=1"),
    ("echo `whoami`", "`whoami`"),
    ("echo $(whoami)", "$(whoami)"),
]
every_shell_line = pytest.mark.parametrize(("line", "word"), SHELL_LINES)


@every_shell_line
def test_cli_init_refuses_it_and_writes_no_spec(git_repo: Path, line: str, word: str) -> None:
    """The refusal names the word and the `sh -c` way out, on one line."""
    code, out = run_cli(git_repo, "init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", line)
    assert (code, out.count("\n"), (git_repo / CALC).exists()) == (EXIT_ERROR, 1, False)
    assert out == f"error: {INVALID}, {NO_SHELL.format(word=word)}\n"


@every_shell_line
def test_mcp_init_spec_refuses_it_and_writes_no_spec(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, line: str, word: str
) -> None:
    """An agent's proposal gets the same words as a person's."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    proposal: Arguments = {"spec_id": "calc", "touches": ["calc.py"], "intent": INTENT[1]}
    with pytest.raises(ToolError) as refused:
        call("init_spec", {**proposal, "check_cmd": line})
    assert str(refused.value) == f"{INVALID}, {NO_SHELL.format(word=word)}"
    assert not (git_repo / CALC).exists()


@every_shell_line
def test_a_spec_edited_by_hand_is_refused_by_every_command_that_reads_it(
    git_repo: Path, line: str, word: str
) -> None:
    """use, show, approve and check all stop at the same line; none approves or runs it."""
    init_committed_spec(git_repo)
    spec = git_repo / CALC
    approved = spec.read_text("utf-8")
    spec.write_text(approved.replace('"git --version"', json.dumps(line)), encoding="utf-8")
    refusal = (
        f"error: {CALC}: invalid spec - invariants.0.command: Value error, "
        f"{NO_SHELL.format(word=word)}\n"
    )
    answers = [
        run_cli(git_repo, "use", CALC),
        run_cli(git_repo, "show"),
        run_as_person(git_repo, "approve", "--yes"),
        run_cli(git_repo, "check"),
    ]
    assert answers == [(EXIT_ERROR, refusal)] * 4
