"""Verifies that every file the spec declares in `touches` was actually modified."""

from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import is_bookkeeping, normalize
from specguard.rules.result import result

# What a change outside `touches` costs, keyed by policy.strict_scope.
_OUTSIDE_SCOPE: dict[bool, tuple[RuleStatus, str]] = {
    False: (RuleStatus.WARN, "Files changed outside spec scope."),
    True: (
        RuleStatus.FAIL,
        "Files changed outside spec scope, which strict_scope forbids. Revert them, or ask "
        "the user to add them to touches.",
    ),
}


class TouchedFilesRule:
    """Fails on untouched declared files; warns, or fails under strict_scope, on scope creep."""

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
            status, message = _OUTSIDE_SCOPE[ctx.loaded.spec.policy.strict_scope]
            return result(self.rule_id, status, message, undeclared)
        return result(
            self.rule_id, RuleStatus.PASS, f"All {len(declared)} declared files modified.", []
        )
