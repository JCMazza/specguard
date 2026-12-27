"""The request `frame` is given, checked before any work is done on it."""

from specguard.domain.exceptions import SpecValidationError
from specguard.services.typed_text import require_utf8


def checked_idea(raw_idea: str, max_candidates: int) -> str:
    """Return raw_idea without the whitespace around it.

    Raises:
        SpecValidationError: The idea is blank or not UTF-8, or max_candidates is below 1.
    """
    idea = raw_idea.strip()
    if not idea or max_candidates < 1:
        msg = "Describe the idea in a few words, and ask for at least one candidate."
        raise SpecValidationError(msg)
    require_utf8(idea, "The idea")
    return idea
