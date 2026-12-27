"""Invariant: what a command may contain, given that no shell ever reads it."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.domain.invariant import Invariant
from tests.cli_helpers import INTENT, run_cli

NO_SHELL = 'commands run without a shell; use `sh -c "..."` or `env NAME=value ...`'


def _invariant(command: str = "pytest -q", inv_id: str = "i") -> Invariant:
    """Build an invariant, by default a valid one."""
    return Invariant(id=inv_id, description="d", command=command)


@pytest.mark.parametrize("command", ["   ", 'echo "unbalanced'])
def test_invariant_rejects_unparsable_commands(command: str) -> None:
    """Blank commands and unbalanced quotes are rejected at validation time."""
    with pytest.raises(ValidationError):
        _invariant(command)


@pytest.mark.parametrize(
    ("command", "word"),
    [
        ("echo ok && pytest -q", "&&"),
        ("cd web && npm test", "&&"),
        ("echo ok&&pytest -q", "ok&&pytest"),
        ("make test || true", "||"),
        ("make test||true", "test||true"),
        ("pytest -q | tee log", "|"),
        ("pytest -q ; ruff check .", ";"),
        ("pytest -q; ruff check .", "-q;"),
        ("pytest -q &", "&"),
        ("echo ok ;pytest -q", ";pytest"),
        ("echo ok |tee log", "|tee"),
        ("pytest -q| tee log", "-q|"),
        ("echo ok |& tee log", "|&"),
        ("echo ok &pytest", "&pytest"),
        ("pytest -q&", "-q&"),
        ("echo ok;pytest -q", "ok;pytest"),
        ("echo ok|tee log", "ok|tee"),
        ("echo a&b", "a&b"),
        ("pytest -k 'a'|'b'", "'a'|'b'"),
        ("java -cp a.jar;b.jar Main", "a.jar;b.jar"),
        ("curl http://localhost/?a=1&b=2", "http://localhost/?a=1&b=2"),
        ("grep -E a|b notes.txt", "a|b"),
        ("pytest -q > out.txt", ">"),
        ("pytest -q >>out.txt", ">>out.txt"),
        ('pytest -q >"my log.txt"', '>"my log.txt"'),
        ("pytest -q 2>&1", "2>&1"),
        ("pytest -q &>log", "&>log"),
        ("sort < names.txt", "<"),
        ("CI=1 pytest -q", "CI=1"),
        ('NAME="a b" pytest -q', 'NAME="a b"'),
    ],
)
def test_shell_syntax_is_rejected_by_name(command: str, word: str) -> None:
    """Operators, redirections and env prefixes would be literal arguments, so they are refused."""
    with pytest.raises(ValidationError) as caught:
        _invariant(command)
    assert caught.value.errors()[0]["msg"] == (
        f"Value error, {word!r} is shell syntax: {NO_SHELL} (quote the word to pass it literally)"
    )


@pytest.mark.parametrize(
    ("command", "argv"),
    [
        ('sh -c "a && b"', ("sh", "-c", "a && b")),
        ('pytest -k "a or b"', ("pytest", "-k", "a or b")),
        ('pytest --deselect="a && b"', ("pytest", "--deselect=a && b")),
        ("pip install pkg>=1", ("pip", "install", "pkg>=1")),
        ("env FOO=1 pytest", ("env", "FOO=1", "pytest")),
        ("grep -E 'a|b' \"x > y\"", ("grep", "-E", "a|b", "x > y")),
        ('find . -exec rm {} ";"', ("find", ".", "-exec", "rm", "{}", ";")),
        ("pytest --cov=specguard", ("pytest", "--cov=specguard")),
        ("./run=fast.sh", ("./run=fast.sh",)),
        ('java -cp "a.jar;b.jar" Main', ("java", "-cp", "a.jar;b.jar", "Main")),
        ("curl 'http://localhost/?a=1&b=2'", ("curl", "http://localhost/?a=1&b=2")),
        ('grep -E a"|"b notes.txt', ("grep", "-E", "a|b", "notes.txt")),
        ("echo 'it''s' \"<ok>\"", ("echo", "its", "<ok>")),
    ],
)
def test_quoted_operators_stay_legal(command: str, argv: tuple[str, ...]) -> None:
    """Quoted operators are text, and so are `=` and `>` after the start of a word."""
    assert _invariant(command).argv == argv


@pytest.mark.parametrize("field", ["id", "description", "command"])
def test_only_real_strings_are_accepted(field: str) -> None:
    """Bytes are not decoded into text: what validates is what the spec file shows."""
    raw: dict[str, object] = {"id": "i", "description": "d", "command": "pytest -q", field: b"true"}
    with pytest.raises(ValidationError, match="Input should be a valid string"):
        Invariant.model_validate(raw)


def test_init_refuses_a_command_that_needs_a_shell(git_repo: Path) -> None:
    """The rule is stated where a command is typed: in the help and in the refusal."""
    assert "run without a shell" in run_cli(git_repo, "init", "--help")[1]
    proposal = ("calc", "-t", "calc.py", *INTENT, "--check-cmd", "echo ok && pytest")
    code, out = run_cli(git_repo, "init", *proposal)
    assert code == EXIT_ERROR
    assert f"command: Value error, '&&' is shell syntax: {NO_SHELL}" in out
    assert not (git_repo / "specs").exists()
