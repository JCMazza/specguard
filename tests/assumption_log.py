"""Assumptions as an agent would have logged them, for the tests of how they are shown."""

from datetime import UTC, datetime, timedelta

from specguard.domain.models import Assumption

NOON = datetime(2026, 1, 1, 12, tzinfo=UTC)


def logged(*texts: str) -> tuple[Assumption, ...]:
    """Build one assumption per text for the demo spec, a minute apart."""
    stamps = (NOON + timedelta(minutes=minute) for minute in range(len(texts)))
    return tuple(
        Assumption(spec_id="demo", text=text, logged_at=stamp)
        for text, stamp in zip(texts, stamps, strict=True)
    )
