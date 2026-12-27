"""What the locked-tests gate says when no locked file differs from what it is compared with."""

from collections.abc import Sequence

NOTHING_LOCKED = "No file matches locked_patterns; nothing is locked."
NO_PATTERNS = "locked_patterns is empty; nothing is locked."
# Ends the message for an unapproved spec: the gate has nothing against the files, and
# the one thing to act on is reported once, by the gate that owns it.
NOT_APPROVED = "This gate cannot pass until the spec is approved (see spec-integrity)."
# What holds for the files of an unapproved spec, keyed by whether an earlier approval
# left a snapshot to compare them with.
_UNAPPROVED = {
    True: "locked file(s) match the last approved snapshot.",
    False: "file(s) match locked_patterns; no approval has pinned them yet.",
}


def _standing(patterns: Sequence[str], count: int, found: str) -> str:
    """Say what was found for count files, plainly when none is locked.

    No message may imply a lock where there is none, and an empty pattern list is told
    apart from patterns that match no file.
    """
    if count:
        return f"{count} {found}"
    return NOTHING_LOCKED if patterns else NO_PATTERNS


def unchanged(patterns: Sequence[str], count: int) -> str:
    """Say that the count files the approved spec locks are as they were approved."""
    return _standing(patterns, count, "locked file(s) match the approved snapshot.")


def unapproved(patterns: Sequence[str], count: int, *, compared: bool) -> str:
    """Say what holds for the count files of an unapproved spec, and why the gate cannot pass.

    Args:
        patterns: The spec's locked patterns.
        count: How many files match them now.
        compared: Whether an earlier approval's snapshot was there to compare them with.
    """
    return f"{_standing(patterns, count, _UNAPPROVED[compared])} {NOT_APPROVED}"
