"""In-memory verification rules with a scripted outcome. No unittest.mock."""

from specguard.domain.ports import VerificationRulePort
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.domain.system_ports import LockedFilesPort
from specguard.services.gate_set import GateSet
from tests.fakes import FakeLockedFiles


class StaticRule:
    """A rule that returns a fixed status and records the contexts it saw."""

    def __init__(self, rule_id: str, status: RuleStatus = RuleStatus.PASS) -> None:
        """Configure the id and the status every evaluation returns."""
        self._rule_id = rule_id
        self._status = status
        self.seen: list[VerificationContext] = []

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return self._rule_id

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Record ctx and return the configured status."""
        self.seen.append(ctx)
        return RuleResult(rule_id=self._rule_id, status=self._status, message="static")


class ExplodingRule(StaticRule):
    """A rule whose evaluation raises, to prove the verifier fails closed."""

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Always raise."""
        raise RuntimeError("boom")


def gate_set(
    *judges: VerificationRulePort,
    commands: VerificationRulePort | None = None,
    locked: LockedFilesPort | None = None,
) -> GateSet:
    """Group judges with a check command that passes and a project that locks no file."""
    return GateSet(
        locked=locked or FakeLockedFiles(),
        commands=commands or StaticRule("commands"),
        judges=judges,
    )
