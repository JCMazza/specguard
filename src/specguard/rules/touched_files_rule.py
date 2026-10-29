"""Verifies that every file the spec declares in `touches` was actually modified."""

from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import STATE_DIR, normalize


class TouchedFilesRule:
    """Fails on untouched declared files; warns on changes outside the declared scope."""

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "touched-files"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare declared `touches` with the change set."""
        declared = {normalize(p) for p in ctx.loaded.spec.touches}
        changed = {normalize(p) for p in ctx.changed_files}
        missing = sorted(declared - changed)
        if missing:
            return self._result(RuleStatus.FAIL, "Declared files were not modified.", missing)
        # Editing the spec itself or specguard's own state is never scope creep.
        allowed = declared | {normalize(ctx.loaded.path)}
        undeclared = sorted(p for p in changed - allowed if not p.startswith(f"{STATE_DIR}/"))
        if undeclared:
            return self._result(RuleStatus.WARN, "Files changed outside spec scope.", undeclared)
        return self._result(RuleStatus.PASS, f"All {len(declared)} declared files modified.", [])

    def _result(self, status: RuleStatus, message: str, findings: list[str]) -> RuleResult:
        """Build a RuleResult for this rule."""
        return RuleResult(
            rule_id=self.rule_id, status=status, message=message, findings=tuple(findings)
        )
