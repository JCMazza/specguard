"""The review panel's closing lines: the files an approval locks, and what changed in them.

Presentation only. Which files match, and how they differ from the last approval, is
decided by ApprovalService and arrives in a SpecReview.
"""

from specguard.adapters.one_line import exact
from specguard.services.approval_service import SpecReview

# Locked files the panel names; any beyond these are only counted, so that a long list
# cannot push the contract off the screen.
_LOCKED_NAMED = 5
# Why no file is locked, keyed by whether the spec has any locked pattern at all.
_NONE_LOCKED = {True: "no file matches locked_patterns", False: "locked_patterns is empty"}
_CHANGED = "Changed since your last approval:"


def _locked_line(review: SpecReview) -> str:
    """Say how many files match the locked patterns now, and name the first few."""
    locked = review.locked
    if not locked:
        return f"Locked files (0): {_NONE_LOCKED[bool(review.loaded.spec.policy.locked_patterns)]}"
    names = ", ".join(exact(file.path) for file in locked[:_LOCKED_NAMED])
    rest = len(locked) - _LOCKED_NAMED
    return f"Locked files ({len(locked)}): {names}" + (f" and {rest} more" if rest > 0 else "")


def locked_lines(review: SpecReview) -> list[str]:
    """Return the locked-files line, then every difference from the user's last approval.

    Approving pins the files as they are now, so a person must see each one that is not
    as they last approved it. None of these is left out for length: one hidden change is
    the one that matters.
    """
    changes = [f"  - {change.kind}: {exact(change.path)}" for change in review.locked_changes]
    return [_locked_line(review), *([_CHANGED] if changes else []), *changes]
