"""A spec's assumptions as a side note to its scorecard, read without ever failing it."""

from dataclasses import dataclass

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.domain.ports import AssumptionReaderPort
from specguard.services.assumption_service import oldest_first


@dataclass(frozen=True)
class SpecAssumptions:
    """What the log holds for one spec, or why the log could not be read.

    Attributes:
        entries: The spec's assumptions, oldest first; empty when the log is unreadable.
        log_error: The one-line reason the log could not be read, else None.
    """

    entries: tuple[Assumption, ...] = ()
    log_error: str | None = None


def assumptions_of(log: AssumptionReaderPort, spec_id: str) -> SpecAssumptions:
    """Read what was logged against spec_id, reporting a broken log instead of raising.

    Here the assumptions accompany something else and are not its subject: a log that
    cannot be read must not keep a contract from being checked.
    """
    try:
        return SpecAssumptions(entries=oldest_first(log.list_assumptions(), spec_id))
    except SpecValidationError as exc:
        return SpecAssumptions(log_error=str(exc))
