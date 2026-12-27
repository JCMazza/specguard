"""The scorecard of one verification run, and what its gates add up to."""

from pydantic import computed_field

from specguard.domain.base import FrozenModel
from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus


class VerificationReport(FrozenModel):
    """Aggregated scorecard for one verification run.

    Attributes:
        spec_id: Spec that was verified.
        mode: Workflow phase the run used.
        results: One result per rule, in rule order.
    """

    spec_id: str
    mode: Mode
    results: tuple[RuleResult, ...]

    @computed_field
    @property
    def passed(self) -> bool:
        """Return True when no rule failed; warnings do not block."""
        return all(r.status is not RuleStatus.FAIL for r in self.results)

    @computed_field
    @property
    def warnings(self) -> int:
        """Return how many rules warned: what each one checked is neither proven nor refuted."""
        return sum(r.status is RuleStatus.WARN for r in self.results)
