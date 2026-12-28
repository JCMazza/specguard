"""The review panel's closing lines: the files an approval pins, and what changed in them.

Presentation only. Which files match, and how they differ from the last approval, is
decided by ApprovalService and arrives in a SpecReview.
"""

from collections.abc import Sequence

from specguard.adapters.one_line import exact
from specguard.services.approval_service import SpecReview

# Files of one kind the panel names; any beyond these are only counted, so that a long list
# cannot push the contract off the screen.
_NAMED = 5
# Why no file is locked, keyed by whether the spec has any locked pattern at all.
_NONE_LOCKED = {True: "no file matches locked_patterns", False: "locked_patterns is empty"}
_CHANGED = "Changed since your last approval:"


def _listed(paths: Sequence[str]) -> str:
    """Name the first few paths and count the rest."""
    rest = len(paths) - _NAMED
    named = ", ".join(exact(path) for path in paths[:_NAMED])
    return named + (f" and {rest} more" if rest > 0 else "")


def _locked_line(review: SpecReview) -> str:
    """Say how many files match the locked patterns now, and name the first few."""
    locked = review.locked
    if not locked:
        return f"Locked files (0): {_NONE_LOCKED[bool(review.loaded.spec.policy.locked_patterns)]}"
    return f"Locked files ({len(locked)}): {_listed([file.path for file in locked])}"


def _hidden_lines(review: SpecReview) -> list[str]:
    """Name what git hides and the check will not count, if there is anything.

    Runner configuration is never left out for length: hidden before the approval, it could
    switch the tests off without a gate that says so.
    """
    others = [file.pin.path for file in review.hidden if not file.steers_checks]
    steering = [
        f"  - {exact(file.pin.path)} (read by the check command, hidden by {exact(file.hidden_by)})"
        for file in review.hidden
        if file.steers_checks
    ]
    total = f"Hidden from git ({len(review.hidden)}), not counted as changes:"
    return [f"{total} {_listed(others)}".rstrip(), *steering] if review.hidden else []


def locked_lines(review: SpecReview) -> list[str]:
    """Return the locked files, their differences from the last approval, and hidden files.

    Approving pins the files as they are now, so a person must see each one that is not
    as they last approved it. None of these is left out for length: one hidden change is
    the one that matters.
    """
    changes = [f"  - {change.kind}: {exact(change.path)}" for change in review.locked_changes]
    return [
        _locked_line(review),
        *([_CHANGED] if changes else []),
        *changes,
        *_hidden_lines(review),
    ]
