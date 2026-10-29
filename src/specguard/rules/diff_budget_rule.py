"""Caps how large a change may be, keeping each spec's implementation reviewable."""

from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import is_bookkeeping


class DiffBudgetRule:
    """Fails when changed files or changed lines exceed the spec's policy limits."""

    def __init__(self, reader: SourceReaderPort) -> None:
        """Create the rule.

        Args:
            reader: Reads untracked files, whose size git does not report.
        """
        self._reader = reader

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "diff-budget"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Measure the diff (minus bookkeeping files) against the declared limits."""
        policy = ctx.loaded.spec.policy
        counted = [c for c in ctx.diff if not is_bookkeeping(c.path, ctx.loaded.path)]
        files, lines = len(counted), sum(self._size(c) for c in counted)
        limits = (
            ("changed files", files, policy.max_changed_files),
            ("changed lines", lines, policy.max_diff_lines),
        )
        breaches = [
            f"{label}: {actual} > {cap}"
            for label, actual, cap in limits
            if cap is not None and actual > cap
        ]
        summary = f"{files} file(s), {lines} line(s)"
        if breaches:
            return self._result(RuleStatus.FAIL, f"Diff exceeds budget ({summary}).", breaches)
        declared = any(cap is not None for _, _, cap in limits)
        message = f"Within budget ({summary})." if declared else f"No budget declared ({summary})."
        return self._result(RuleStatus.PASS, message, [])

    def _size(self, change: FileChange) -> int:
        """Lines changed; untracked files count every line they contain."""
        if not change.untracked:
            return change.added + change.deleted
        text = self._reader.read_file(change.path)
        return len(text.splitlines()) if text is not None else 0

    def _result(self, status: RuleStatus, message: str, findings: list[str]) -> RuleResult:
        """Build a RuleResult for this rule."""
        return RuleResult(
            rule_id=self.rule_id, status=status, message=message, findings=tuple(findings)
        )
