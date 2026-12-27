"""Assumption use cases: agents record explicit guesses against the active spec."""

from collections.abc import Callable
from datetime import UTC, datetime

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import Assumption
from specguard.domain.ports import SpecRepositoryPort
from specguard.domain.state_ports import ApprovalStorePort
from specguard.services.active_spec import load_active_spec

Clock = Callable[[], datetime]


def utc_now() -> datetime:
    """Return the current time as a timezone-aware UTC datetime."""
    return datetime.now(UTC)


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

    def log(self, text: str) -> Assumption:
        """Record an assumption against the active spec.

        Args:
            text: The assumption; surrounding whitespace is stripped.

        Returns:
            The stored assumption.

        Raises:
            SpecValidationError: The text is blank.
            NoActiveSpecError: No spec is active.
        """
        cleaned = text.strip()
        if not cleaned:
            msg = "Assumption text must not be empty."
            raise SpecValidationError(msg)
        spec_id = load_active_spec(self._repo, self._store).spec.id
        assumption = Assumption(spec_id=spec_id, text=cleaned, logged_at=self._clock())
        self._repo.append_assumption(assumption)
        return assumption

    def for_active(self) -> tuple[Assumption, ...]:
        """Return assumptions logged against the active spec, oldest first."""
        return self.history(load_active_spec(self._repo, self._store).spec.id)

    def history(self, spec_id: str | None = None) -> tuple[Assumption, ...]:
        """Return assumptions, optionally filtered to one spec, oldest first."""
        logged = self._repo.list_assumptions()
        return tuple(a for a in logged if spec_id is None or a.spec_id == spec_id)
