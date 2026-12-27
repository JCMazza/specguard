"""Spec ids for a frame: bounded slugs, and the next free id when one is taken."""

import pytest

from specguard.services.slugs import free_slug, slugify


@pytest.mark.parametrize(
    ("keywords", "slug"),
    [
        (("race", "condition"), "race-condition"),
        (("a1", "b2", "c3", "d4", "e5", "f6"), "a1-b2-c3-d4-e5"),
        (("x" * 30, "y" * 30), "x" * 30),
        (("z" * 60,), "z" * 48),
        ((), "task"),
    ],
)
def test_slugify_bounds(keywords: tuple[str, ...], slug: str) -> None:
    """Slugs keep at most 5 words and 48 characters, cutting at word boundaries."""
    assert slugify(keywords) == slug


@pytest.mark.parametrize(
    ("taken", "free"),
    [
        (set[str](), "task-framer"),
        ({"task-framer"}, "task-framer-2"),
        ({"task-framer", "task-framer-2", "task-framer-3"}, "task-framer-4"),
        ({"task-framer", "task-framer-3"}, "task-framer-2"),
    ],
)
def test_free_slug_is_the_first_id_nobody_uses(taken: set[str], free: str) -> None:
    """The plain slug wins when free; otherwise the lowest free numbered one."""
    assert free_slug("task-framer", taken.__contains__) == free


def test_free_slug_stays_within_the_length_limit() -> None:
    """A full-length slug gives up its tail, and never a dangling dash, for the number."""
    long = "a" * 48
    assert free_slug(long, {long}.__contains__) == "a" * 46 + "-2"
    dashed = "a" * 45 + "-bc"
    assert free_slug(dashed, {dashed}.__contains__) == "a" * 45 + "-2"


def test_free_slug_stops_probing_and_returns_the_plain_slug() -> None:
    """With every numbered id taken the probe ends; `init` then reports the clash."""
    probed: list[str] = []

    def taken(spec_id: str) -> bool:
        """Record the probe and claim every id is in use."""
        probed.append(spec_id)
        return True

    assert free_slug("task", taken) == "task"
    assert (probed[0], probed[1], probed[-1], len(probed)) == ("task", "task-2", "task-99", 99)
