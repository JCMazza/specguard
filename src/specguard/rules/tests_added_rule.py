"""Checks that a test file gained code. Test files are recognised by path, never by content."""

from specguard.domain.conventions import is_code
from specguard.domain.file_kinds import is_documentation, is_test_path
from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.base_comparison import BaseComparison
from specguard.rules.result import result

_UNPROVEN = (
    "No test file gained lines of code; blank lines and comments do not count "
    "(test files are recognised by path, not by content)."
)

_PROSE_ONLY = "No test is called for: the declared files are documentation and no code changed."


def _is_prose_only(ctx: VerificationContext) -> bool:
    """Return True when the spec declares documentation alone and no code changed beside it."""
    declared = all(is_documentation(path) for path in ctx.loaded.spec.touches)
    return declared and not any(is_code(path) for path in ctx.changed_files)


def _not_grown(change: FileChange) -> str:
    """Describe a test file that changed without growing."""
    if change.untracked:
        return f"{change.path}: new, but blank, comments only or unreadable"
    counts = f"{change.path}: +{change.added} -{change.deleted}"
    return f"{counts}, no line of code gained" if change.added > change.deleted else counts


class TestsAddedRule:
    """Passes when a test file grew; otherwise warns, or fails if the policy demands tests.

    Without that demand, a change to documentation alone passes too: a warning that no work
    could avoid would only teach the reader to skip warnings.
    """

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
        required = ctx.loaded.spec.policy.require_tests
        if not (grown or required) and _is_prose_only(ctx):
            return result(self.rule_id, RuleStatus.PASS, _PROSE_ONLY)
        if not grown:
            status = RuleStatus.FAIL if required else RuleStatus.WARN
            return result(self.rule_id, status, _UNPROVEN, rest)
        others = f"; {len(rest)} changed without growing" if rest else ""
        message = f"{len(grown)} test file(s) gained lines{others}."
        return result(self.rule_id, RuleStatus.PASS, message, [*sorted(grown), *rest])
