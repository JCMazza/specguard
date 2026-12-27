"""Checks that a test file gained code. Test files are recognised by path, never by content."""

from specguard.domain.file_kinds import is_test_path
from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.base_comparison import BaseComparison
from specguard.rules.result import result

_UNPROVEN = (
    "No test file gained lines of code; blank lines and comments do not count "
    "(test files are recognised by path, not by content)."
)


def _not_grown(change: FileChange) -> str:
    """Describe a test file that changed without growing."""
    if change.untracked:
        return f"{change.path}: new, but blank, comments only or unreadable"
    counts = f"{change.path}: +{change.added} -{change.deleted}"
    return f"{counts}, no line of code gained" if change.added > change.deleted else counts


class TestsAddedRule:
    """Passes when a test file grew; otherwise warns, or fails if the policy demands tests."""

    __test__ = False  # Not a pytest test class, despite the name.

    def __init__(self, compared: BaseComparison) -> None:
        """Create the rule; compared tells whether a test file gained code since the base."""
        self._compared = compared

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "tests-added"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Count the test files that grew; list the ones that changed without growing."""
        base = ctx.loaded.spec.base_ref
        changed = [change for change in ctx.diff if is_test_path(change.path)]
        grown = {c.path for c in changed if self._compared.gained_code(c, base)}
        rest = [_not_grown(change) for change in changed if change.path not in grown]
        if not grown:
            status = RuleStatus.FAIL if ctx.loaded.spec.policy.require_tests else RuleStatus.WARN
            return result(self.rule_id, status, _UNPROVEN, rest)
        others = f"; {len(rest)} changed without growing" if rest else ""
        message = f"{len(grown)} test file(s) gained lines{others}."
        return result(self.rule_id, RuleStatus.PASS, message, [*sorted(grown), *rest])
