"""The scorecard of one verification run, and what its gates add up to."""

from pydantic import computed_field

from specguard.domain.base import FrozenModel
from specguard.domain.models import Assumption, Mode
from specguard.domain.results import RuleResult, RuleStatus

NOT_JUDGED = "No gate judges whether the change does what the intent says: review the diff."


class VerificationReport(FrozenModel):
    """Aggregated scorecard for one verification run.

    Attributes:
        spec_id: Spec that was verified.
        mode: Workflow phase the run used.
        results: One result per rule, in rule order.
        assumptions: What was logged against the spec, oldest first. It is information
            for the reader: no gate reads it and it never changes the verdict.
        assumption_log_error: Why `assumptions` is empty although the log may hold
            entries: the one-line reason the log could not be read. Otherwise None.
        strict: Whether the run was asked to fail on a warning too (`check --strict`).
    """

    spec_id: str
    mode: Mode
    results: tuple[RuleResult, ...]
    assumptions: tuple[Assumption, ...] = ()
    assumption_log_error: str | None = None
    strict: bool = False

    @computed_field
    @property
    def failed_by(self) -> tuple[str, ...]:
        """Return the rules that fail the run: each one that failed, or warned in a strict run."""
        blocking = {RuleStatus.FAIL, RuleStatus.WARN} if self.strict else {RuleStatus.FAIL}
        return tuple(r.rule_id for r in self.results if r.status in blocking)

    @computed_field
    @property
    def passed(self) -> bool:
        """Return True when nothing failed the run."""
        return not self.failed_by

    @computed_field
    @property
    def warnings(self) -> int:
        """Return how many rules warned: what each one checked is neither proven nor refuted."""
        return sum(r.status is RuleStatus.WARN for r in self.results)

    @computed_field
    @property
    def not_judged(self) -> str | None:
        """Return what a passing implementation check leaves to its reader; None for any other."""
        return NOT_JUDGED if self.passed and self.mode is Mode.IMPLEMENTATION else None
