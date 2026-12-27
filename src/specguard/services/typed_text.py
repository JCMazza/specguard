"""Text that reaches a service as typed: a command-line argument or a tool argument."""

from specguard.domain.exceptions import SpecValidationError


def require_utf8(text: str, what: str) -> None:
    """Refuse text that cannot be written as UTF-8.

    A command-line argument that is not UTF-8 reaches Python as lone surrogates, which
    neither a JSON report nor a log file can carry.

    Args:
        text: What was typed.
        what: Its name at the start of the refusal, such as "The idea".

    Raises:
        SpecValidationError: text holds a lone surrogate.
    """
    if any("\ud800" <= char <= "\udfff" for char in text):
        msg = f"{what} is not valid UTF-8. Type it again as plain text."
        raise SpecValidationError(msg)
