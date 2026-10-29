"""Rejects specs that exceed the atomic line budget."""

from specguard.domain.models import (
    MAX_SPEC_LINES,
    RuleResult,
    RuleStatus,
    VerificationContext,
)


class LineLimitRule:
    """Fails when the spec file is longer than max_lines."""

    def __init__(self, max_lines: int = MAX_SPEC_LINES) -> None:
        self._max_lines = max_lines

    @property
    def rule_id(self) -> str:
        return "line-limit"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        count = ctx.loaded.line_count
        if count > self._max_lines:
            return RuleResult(
                rule_id=self.rule_id,
                status=RuleStatus.FAIL,
                message=f"Spec is {count} lines (limit {self._max_lines}); split it.",
                findings=(ctx.loaded.path,),
            )
        return RuleResult(
            rule_id=self.rule_id,
            status=RuleStatus.PASS,
            message=f"Spec is {count}/{self._max_lines} lines.",
        )
