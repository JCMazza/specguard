"""Spec ids suggested by `frame`: a slug of the idea's keywords that no spec uses yet."""

from collections.abc import Callable, Sequence
from itertools import chain

MAX_SLUG_WORDS = 5
MAX_SLUG_LEN = 48
FALLBACK_SLUG = "task"
# Bounds the probing in a project full of numbered specs; past it `init` reports the clash.
LAST_NUMBER = 99


def slugify(keywords: Sequence[str]) -> str:
    """Join up to 5 keywords in kebab-case within 48 characters; 'task' when empty."""
    slug = ""
    for word in (k[:MAX_SLUG_LEN] for k in keywords[:MAX_SLUG_WORDS]):
        candidate = f"{slug}-{word}" if slug else word
        if len(candidate) > MAX_SLUG_LEN:
            break
        slug = candidate
    return slug or FALLBACK_SLUG


def _numbered(slug: str, number: int) -> str:
    """Append -number, shortening slug so the id keeps to the length limit."""
    suffix = f"-{number}"
    return slug[: MAX_SLUG_LEN - len(suffix)].rstrip("-") + suffix


def free_slug(slug: str, is_taken: Callable[[str], bool]) -> str:
    """Return slug, or the first of slug-2, slug-3, ... that is not taken.

    Args:
        slug: The id built from the idea's keywords.
        is_taken: Tells whether a spec with the given id already exists.

    Returns:
        A free id, or slug itself when every id up to slug-99 is taken.
    """
    numbered = (_numbered(slug, number) for number in range(2, LAST_NUMBER + 1))
    return next((spec_id for spec_id in chain((slug,), numbered) if not is_taken(spec_id)), slug)
