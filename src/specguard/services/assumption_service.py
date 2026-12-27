"""Assumption use cases: agents record explicit guesses against the active spec."""

from collections.abc import Callable, Iterable
from datetime import UTC, datetime

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.logged_text import MAX_ASSUMPTION_CHARS
from specguard.domain.models import Assumption
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.spec_status import AssumptionReceipt
from specguard.domain.state_ports import ApprovalStorePort
from specguard.services.active_spec import load_active_spec

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


def oldest_first(
    logged: Iterable[Assumption], spec_id: str | None = None
) -> tuple[Assumption, ...]:
    """Return logged ordered by timestamp, optionally only what was logged against spec_id.

    The log is not always in that order: a union merge of two branches puts all of one
    branch's lines after the other's. Entries with the same timestamp keep their order.
    """
    chosen = (item for item in logged if spec_id is None or item.spec_id == spec_id)
    return tuple(sorted(chosen, key=lambda item: item.logged_at))


def _cleaned(text: str) -> str:
    """Return text without surrounding whitespace.

    Raises:
        SpecValidationError: Nothing is left, or what is left is longer than a record may
            hold or cannot be written as UTF-8.
    """
    cleaned = text.strip()
    if not cleaned:
        msg = "Assumption text must not be empty."
        raise SpecValidationError(msg)
    if len(cleaned) > MAX_ASSUMPTION_CHARS:
        msg = (
            f"Assumption text has {len(cleaned)} characters; the limit is "
            f"{MAX_ASSUMPTION_CHARS}. Shorten it, or log each guess on its own."
        )
        raise SpecValidationError(msg)
    # A command-line argument that is not UTF-8 reaches Python as lone surrogates.
    if any("\ud800" <= char <= "\udfff" for char in cleaned):
        msg = "Assumption text is not valid UTF-8. Type it again as plain text."
        raise SpecValidationError(msg)
    return cleaned


class AssumptionService:
    """Logs and lists assumptions. The clock is injected so tests are deterministic."""

    def __init__(
        self, repo: SpecRepositoryPort, store: ApprovalStorePort, clock: Clock = utc_now
    ) -> None:
        """Create the service.

        Args:
            repo: Persistence for the assumption log and spec files.
            store: Names the active spec.
            clock: Source of timestamps.
        """
        self._repo = repo
        self._store = store
        self._clock = clock

    def log(self, text: str) -> AssumptionReceipt:
        """Record an assumption against the active spec.

        Args:
            text: The assumption; surrounding whitespace is stripped.

        Returns:
            The stored assumption, and how many the spec has with it.

        Raises:
            SpecValidationError: The text is blank, longer than MAX_ASSUMPTION_CHARS or
                not valid UTF-8, or the log already holds a corrupt line.
            NoActiveSpecError: No spec is active.
        """
        cleaned = _cleaned(text)
        spec_id = load_active_spec(self._repo, self._store).spec.id
        assumption = Assumption(spec_id=spec_id, text=cleaned, logged_at=self._clock())
        self._repo.append_assumption(assumption)
        return AssumptionReceipt(assumption=assumption, logged_for_spec=len(self.history(spec_id)))

    def for_active(self) -> tuple[Assumption, ...]:
        """Return assumptions logged against the active spec, oldest first."""
        return self.history(load_active_spec(self._repo, self._store).spec.id)

    def history(self, spec_id: str | None = None) -> tuple[Assumption, ...]:
        """Return assumptions, optionally filtered to one spec, oldest first."""
        return oldest_first(self._repo.list_assumptions(), spec_id)
