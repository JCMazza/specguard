"""The CLI error boundary: which failures become one `error:` line with exit code 2."""

import logging
from collections.abc import Callable

import pytest
import typer

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.error_boundary import WHERE, guarded
from specguard.adapters.logging_setup import PACKAGE_LOGGER
from specguard.domain.exceptions import SpecValidationError

DENIED = PermissionError(13, "Permission denied", "/repo/specs")
UNDECODABLE = UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")
EXPECTED = [
    (SpecValidationError("Bad spec. Fix it."), "Bad spec. Fix it."),
    (DENIED, f"[Errno 13] Permission denied: '/repo/specs' (PermissionError). {WHERE}"),
    (UNDECODABLE, f"{UNDECODABLE} (UnicodeDecodeError). {WHERE}"),
    (OSError("first line\nsecond line"), f"first line second line (OSError). {WHERE}"),
]


def _failing(error: Exception) -> Callable[[], None]:
    """Return a guarded command that fails with error, as a real one would half-way through."""

    @guarded
    def command() -> None:
        """Raise the configured error."""
        raise error

    return command


@pytest.mark.parametrize(("error", "line"), EXPECTED)
def test_a_failure_the_user_can_fix_is_one_error_line_and_exit_2(
    error: Exception, line: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """Refusals, and what the filesystem or a codec refuses, go to stderr; stdout stays empty."""
    with pytest.raises(typer.Exit) as caught:
        _failing(error)()
    captured = capsys.readouterr()
    assert caught.value.exit_code == EXIT_ERROR
    assert captured.out == ""
    assert " ".join(captured.err.split()) == f"error: {line}"
    assert "Traceback" not in captured.err


def test_the_traceback_of_a_filesystem_failure_is_kept_for_debug_logging(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Under -v the place it happened is logged; a refusal of specguard's own has none to show."""
    caplog.set_level(logging.DEBUG, logger=PACKAGE_LOGGER)
    for error in (DENIED, SpecValidationError("Bad spec.")):
        with pytest.raises(typer.Exit):
            _failing(error)()
    assert [record.exc_info is not None for record in caplog.records] == [True]
    assert caplog.records[0].levelno == logging.DEBUG


@pytest.mark.parametrize("error", [BrokenPipeError(32, "Broken pipe"), RuntimeError("a bug")])
def test_a_closed_pipe_and_a_bug_are_not_reported_as_the_users_mistake(error: Exception) -> None:
    """Typer ends a run whose reader has gone without a word; a bug keeps its traceback."""
    with pytest.raises(type(error)):
        _failing(error)()
