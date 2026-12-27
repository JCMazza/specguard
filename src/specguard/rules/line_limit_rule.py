"""Rejects specs that exceed the atomic size budget, in lines or in characters."""

from specguard.domain.conventions import MAX_SPEC_CHARS, MAX_SPEC_LINES
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.result import result


class LineLimitRule:
    """Fails when the spec file is over max_lines (50) or max_chars (4000)."""

    def __init__(self, max_lines: int = MAX_SPEC_LINES, max_chars: int = MAX_SPEC_CHARS) -> None:
        """Create the rule.

        Args:
            max_lines: Largest allowed number of lines in a spec file.
            max_chars: Largest allowed number of characters, so that long lines count too.
        """
        self._max_lines = max_lines
        self._max_chars = max_chars

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "line-limit"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare the raw spec's line and character counts with the budget."""
        lines, chars = ctx.loaded.line_count, ctx.loaded.char_count
        if lines > self._max_lines or chars > self._max_chars:
            message = (
                f"Spec is {lines} lines (limit {self._max_lines}) and {chars} characters "
                f"(limit {self._max_chars}); split it."
            )
            return result(self.rule_id, RuleStatus.FAIL, message, [ctx.loaded.path])
        message = (
            f"Spec is {lines}/{self._max_lines} lines and {chars}/{self._max_chars} characters."
        )
        return result(self.rule_id, RuleStatus.PASS, message)
