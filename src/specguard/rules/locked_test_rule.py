"""Ensures locked acceptance tests are not edited while implementing."""

from fnmatch import fnmatch
from pathlib import PurePosixPath

from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import normalize


def _is_locked(path: str, patterns: tuple[str, ...]) -> bool:
    """Return True if the file name (not its directories) matches any locked pattern."""
    name = PurePosixPath(path).name
    return any(fnmatch(name, pattern) for pattern in patterns)


class LockedTestRule:
    """Fails in implementation mode if a changed file matches the spec's locked patterns."""

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "locked-tests"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Flag changed locked tests, unless humans are still authoring them."""
        if ctx.mode is not Mode.IMPLEMENTATION:
            return self._result(RuleStatus.PASS, "Authoring mode: locked tests editable.", [])
        patterns = ctx.loaded.spec.policy.locked_patterns
        changed = map(normalize, ctx.changed_files)
        tampered = sorted(p for p in changed if _is_locked(p, patterns))
        if tampered:
            return self._result(RuleStatus.FAIL, "Locked tests were modified.", tampered)
        return self._result(RuleStatus.PASS, "No locked tests modified.", [])

    def _result(self, status: RuleStatus, message: str, findings: list[str]) -> RuleResult:
        """Build a RuleResult for this rule."""
        return RuleResult(
            rule_id=self.rule_id, status=status, message=message, findings=tuple(findings)
        )
