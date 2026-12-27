"""Invariant: what a command may contain, given that no shell ever reads it."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.domain.invariant import Invariant
from tests.cli_helpers import run_cli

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
        ("java -cp a.jar;b.jar Main", ("java", "-cp", "a.jar;b.jar", "Main")),
        ("curl http://localhost/?a=1&b=2", ("curl", "http://localhost/?a=1&b=2")),
        ("echo 'it''s' \"<ok>\"", ("echo", "its", "<ok>")),
    ],
)
def test_quoted_and_embedded_operators_stay_legal(command: str, argv: tuple[str, ...]) -> None:
    """Quoted operators are text, and so are `;`, `|`, `&` and `>` inside a longer word."""
    assert _invariant(command).argv == argv


@pytest.mark.parametrize("line_break", ["\n", "\r", "\r\n", "\v", "\f", "\x85", "\u2028", "\u2029"])
@pytest.mark.parametrize("field", ["command", "inv_id"])
def test_ids_and_commands_must_be_single_line(field: str, line_break: str) -> None:
    """A line break would let one value pose as several lines of the contract a human approves."""
    forged = {field: f"true{line_break}Invariants: pytest -q"}
    with pytest.raises(ValidationError, match="must be a single line"):
        _invariant(**forged)


def test_a_trailing_line_break_is_rejected_too() -> None:
    """A YAML block scalar ends in a newline unless written with `|-` or `>-`."""
    with pytest.raises(ValidationError, match="must be a single line"):
        _invariant("pytest -q\n")


@pytest.mark.parametrize("field", ["id", "description", "command"])
def test_only_real_strings_are_accepted(field: str) -> None:
    """Bytes are not decoded into text: what validates is what the spec file shows."""
    raw: dict[str, object] = {"id": "i", "description": "d", "command": "pytest -q", field: b"true"}
    with pytest.raises(ValidationError, match="Input should be a valid string"):
        Invariant.model_validate(raw)


def test_init_refuses_a_command_that_needs_a_shell(git_repo: Path) -> None:
    """The rule is stated where a command is typed: in the help and in the refusal."""
    assert "run without a shell" in run_cli(git_repo, "init", "--help")[1]
    code, out = run_cli(
        git_repo, "init", "calc", "-t", "calc.py", "--check-cmd", "echo ok && pytest"
    )
    assert code == EXIT_ERROR
    assert f"command: Value error, '&&' is shell syntax: {NO_SHELL}" in out
    assert not (git_repo / "specs").exists()
