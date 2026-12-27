"""Shell-syntax scan: quoted text is skipped in one pass, whatever its length."""

import time

import pytest

from specguard.domain.shell_syntax import find_shell_syntax

_MEGABYTE = 1024 * 1024
# One pass over this input takes well under a second of CPU; rebuilding the masked text for
# every quoted character takes a minute or more.
_CPU_BUDGET_SECONDS = 10.0


def test_a_long_quoted_argument_is_scanned_in_one_pass() -> None:
    """Spec files are untrusted input: megabytes of quoted text must not stall a load."""
    command = "echo '" + "&" * (2 * _MEGABYTE) + "' ; true"
    started = time.process_time()
    assert find_shell_syntax(command) == ";"
    assert time.process_time() - started < _CPU_BUDGET_SECONDS


def test_the_word_is_returned_as_written_after_a_quoted_span() -> None:
    """Masking keeps every position, so the reported word is cut from the original text."""
    assert find_shell_syntax("echo 'a && b' \"c | d\" e") is None
    assert find_shell_syntax("echo 'a b' >'out file' next") == ">'out file'"
    assert find_shell_syntax("echo \"it's\" 'a'|'b'") == "'a'|'b'"


@pytest.mark.parametrize(
    ("command", "word"),
    [
        ("echo `whoami`", "`whoami`"),
        ("echo $(whoami)", "$(whoami)"),
        ("pytest -k $(cat names) -q", "$(cat"),
        ("test `git status --short` = ''", "`git"),
        ('echo "ok"$(date)', '"ok"$(date)'),
    ],
)
def test_an_unquoted_command_substitution_is_shell_syntax(command: str, word: str) -> None:
    """No shell runs the inner command: the program would be handed the text as written."""
    assert find_shell_syntax(command) == word


@pytest.mark.parametrize(
    "command",
    ['sh -c "pytest $(cat names)"', "sh -c 'echo `whoami`'", "grep -c end$ notes.txt"],
)
def test_a_quoted_substitution_and_a_lone_dollar_are_ordinary_arguments(command: str) -> None:
    """Inside quotes the text is for the program, such as `sh -c`; `$` alone starts nothing."""
    assert find_shell_syntax(command) is None
