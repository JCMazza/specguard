"""Commit ids: the only form of base_ref that names the same commit for as long as a spec lives."""

from typing import Annotated

from pydantic import BeforeValidator

# What `git rev-parse` prints: 40 hex characters in a SHA-1 repository, 64 in a SHA-256 one.
_ID_LENGTHS = frozenset({40, 64})
_HEX_DIGITS = frozenset("0123456789abcdef")
# "in quotes" matters in YAML: an unquoted id made of digits only is read as a number.
UNPINNED_BASE = (
    "base_ref must be a full commit id; run `git rev-parse HEAD` and paste the result in quotes."
)


def is_full_id(ref: str) -> bool:
    """Return True for text in the form of a full commit id, whether or not the commit exists."""
    return len(ref) in _ID_LENGTHS and _HEX_DIGITS.issuperset(ref)


def _require_full_id(value: object) -> str:
    """Return value if it is a full commit id.

    HEAD, a branch and a tag name another commit as soon as work is committed, and an
    abbreviated id can become ambiguous; with any of them, committed changes would drop
    out of the diff every gate reads. The value is read as the document gave it, so that
    an empty one or a number is told the same way out as a ref.

    Raises:
        ValueError: Anything else; its message tells the author how to pin the base.
    """
    if isinstance(value, str) and is_full_id(value):
        return value
    raise ValueError(UNPINNED_BASE)


CommitId = Annotated[str, BeforeValidator(_require_full_id)]
