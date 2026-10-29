"""Ensures locked acceptance tests are not edited while implementing."""

from collections.abc import Sequence
from fnmatch import fnmatch
from pathlib import PurePosixPath

from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import normalize

DEFAULT_LOCKED_PATTERNS = ("*.locked.test.*",)


class LockedTestRule:
    """Fails in implementation mode if any changed file matches a locked-test pattern."""

    def __init__(self, patterns: Sequence[str] = DEFAULT_LOCKED_PATTERNS) -> None:
        """Create the rule.

        Args:
            patterns: fnmatch patterns applied to file names (not directories).
        """
        self._patterns = tuple(patterns)

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "locked-tests"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Flag changed locked tests, unless humans are still authoring them."""
        if ctx.mode is not Mode.IMPLEMENTATION:
            return self._result(RuleStatus.PASS, "Authoring mode: locked tests editable.", [])
        tampered = sorted(p for p in map(normalize, ctx.changed_files) if self._is_locked(p))
        if tampered:
            return self._result(RuleStatus.FAIL, "Locked tests were modified.", tampered)
        return self._result(RuleStatus.PASS, "No locked tests modified.", [])

    def _is_locked(self, path: str) -> bool:
        """Return True if the file name matches any locked pattern."""
        name = PurePosixPath(path).name
        return any(fnmatch(name, pattern) for pattern in self._patterns)

    def _result(self, status: RuleStatus, message: str, findings: list[str]) -> RuleResult:
        """Build a RuleResult for this rule."""
        return RuleResult(
            rule_id=self.rule_id, status=status, message=message, findings=tuple(findings)
        )
