"""Shell-syntax scan: quoted text is skipped in one pass, whatever its length."""

import time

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
