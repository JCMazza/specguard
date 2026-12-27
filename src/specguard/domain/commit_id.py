"""Commit ids: the only form of base_ref that names the same commit for as long as a spec lives."""

from typing import Annotated

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError

# What `git rev-parse` prints: 40 hex characters in a SHA-1 repository, 64 in a SHA-256 one.
_ID_LENGTHS = frozenset({40, 64})
_HEX_DIGITS = frozenset("0123456789abcdef")
UNPINNED_BASE = "base_ref must be a full commit id; run `git rev-parse HEAD` and paste the result."


def _require_full_id(value: str) -> str:
    """Return value if it is a full commit id.

    HEAD, a branch and a tag name another commit as soon as work is committed, and an
    abbreviated id can become ambiguous; with any of them, committed changes would drop
    out of the diff every gate reads.

    Raises:
        PydanticCustomError: Anything else; its message tells the author how to pin the base.
    """
    if len(value) not in _ID_LENGTHS or not _HEX_DIGITS.issuperset(value):
        raise PydanticCustomError("unpinned_base_ref", UNPINNED_BASE)
    return value


CommitId = Annotated[str, AfterValidator(_require_full_id)]
