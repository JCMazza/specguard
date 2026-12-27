"""What the touched-files gate leaves unsaid when the project root is not the whole repository."""

from specguard.domain.ports import VerificationRulePort
from specguard.domain.results import RuleResult, VerificationContext
from specguard.rules.touched_files_rule import TouchedFilesRule

type Gates = tuple[VerificationRulePort, ...]

UNSEEN = (
    "The project root is a sub-directory of its git repository; changes outside it are not "
    "looked at."
)


class NestedRootRule:
    """Runs another rule and adds to its verdict which part of the repository no gate sees."""

    def __init__(self, rule: VerificationRulePort) -> None:
        """Create the rule; rule reaches the verdict, whatever it is."""
        self._rule = rule

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports: that of the rule it runs."""
        return self._rule.rule_id

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Return the verdict of the rule with UNSEEN after its message."""
        verdict = self._rule.evaluate(ctx)
        return verdict.model_copy(update={"message": f"{verdict.message} {UNSEEN}"})


def with_unseen_remark(rules: Gates) -> Gates:
    """Return rules in their order, the touched-files gate adding what it cannot see."""
    return tuple(
        NestedRootRule(rule) if isinstance(rule, TouchedFilesRule) else rule for rule in rules
    )
