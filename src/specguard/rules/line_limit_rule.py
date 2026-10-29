"""Rejects specs that exceed the atomic line budget."""

from specguard.domain.models import MAX_SPEC_LINES
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.result import result


class LineLimitRule:
    """Fails when the spec file is longer than max_lines (50 by default)."""

    def __init__(self, max_lines: int = MAX_SPEC_LINES) -> None:
        """Create the rule.

        Args:
            max_lines: Largest allowed number of lines in a spec file.
        """
        self._max_lines = max_lines

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "line-limit"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare the spec's raw line count with the budget."""
        count = ctx.loaded.line_count
        if count > self._max_lines:
            message = f"Spec is {count} lines (limit {self._max_lines}); split it."
            return result(self.rule_id, RuleStatus.FAIL, message, [ctx.loaded.path])
        return result(self.rule_id, RuleStatus.PASS, f"Spec is {count}/{self._max_lines} lines.")
