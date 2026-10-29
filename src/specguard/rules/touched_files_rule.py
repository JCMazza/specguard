"""Verifies that every file the spec declares in `touches` was actually modified."""

from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import is_bookkeeping, normalize
from specguard.rules.result import result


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
            return result(
                self.rule_id, RuleStatus.FAIL, "Declared files were not modified.", missing
            )
        spec_path = ctx.loaded.path
        undeclared = sorted(p for p in changed - declared if not is_bookkeeping(p, spec_path))
        if undeclared:
            return result(
                self.rule_id, RuleStatus.WARN, "Files changed outside spec scope.", undeclared
            )
        return result(
            self.rule_id, RuleStatus.PASS, f"All {len(declared)} declared files modified.", []
        )
