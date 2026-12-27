"""The review panel's line about the base commit, and why `check` will stop at it."""

from specguard.adapters.one_line import exact
from specguard.services.approval_service import SpecReview

_STANDING = {True: "current HEAD", False: "NOT the current HEAD"}


def base_lines(review: SpecReview) -> list[str]:
    """Say how the base stands to HEAD or, when it cannot be found, what `check` will say."""
    base = f"Base: {exact(review.loaded.spec.base_ref)}"
    if review.base_problem is None:
        return [f"{base} ({_STANDING[review.base_is_head]})"]
    stop = f"  `specguard check` will stop with: {exact(review.base_problem)}"
    return [f"{base} (NOT FOUND)", stop]
