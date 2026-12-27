"""The text of one logged assumption: what a record may hold."""

from typing import Annotated

from pydantic import AfterValidator, Field
from pydantic_core import PydanticCustomError

# Room for a paragraph. A longer text is several guesses in one, and every listing and
# every scorecard reads the whole log.
MAX_ASSUMPTION_CHARS = 2000


def _require_words(value: str) -> str:
    """Return value unless it is empty or only whitespace.

    Raises:
        PydanticCustomError: The text says nothing.
    """
    if not value.strip():
        raise PydanticCustomError("blank_assumption", "must not be blank")
    return value


LoggedText = Annotated[str, Field(max_length=MAX_ASSUMPTION_CHARS), AfterValidator(_require_words)]
