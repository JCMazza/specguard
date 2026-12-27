"""When the CLI takes an approval as a person's own decision: pure rules, no real terminal."""

import io

from specguard.adapters.cli_support import HEADLESS_APPROVAL_ENV, human_present, is_terminal


class Terminal(io.StringIO):
    """A text stream that reports itself as an interactive terminal."""

    def isatty(self) -> bool:
        """Claim to be a terminal."""
        return True


def test_a_person_is_present_at_a_terminal_or_by_the_exact_override() -> None:
    """Only a terminal on stdin, or the override set to exactly 1, counts as a person."""
    near_misses = [{}, *({HEADLESS_APPROVAL_ENV: value} for value in ("0", "", "true", "yes"))]
    assert [human_present(False, env) for env in near_misses] == [False] * 5
    assert human_present(True, {})
    assert human_present(False, {HEADLESS_APPROVAL_ENV: "1"})


def test_only_an_open_terminal_stream_is_a_terminal() -> None:
    """A pipe, a process started without stdin and a closed stdin are all 'nobody there'."""
    closed = io.StringIO()
    closed.close()
    assert is_terminal(Terminal())
    assert [is_terminal(stream) for stream in (io.StringIO("y\n"), None, closed)] == [False] * 3
