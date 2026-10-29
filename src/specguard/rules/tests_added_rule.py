"""Checks that the change adds or extends tests, so new behaviour is proven, not just written."""

from fnmatch import fnmatch
from pathlib import PurePosixPath

from specguard.domain.conventions import is_code, is_contract
from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import normalize

TEST_NAME_PATTERNS = ("test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*", "*_spec.rb")
TEST_DIRS = frozenset({"tests", "test", "__tests__", "spec"})
# Package markers and fixture plumbing live in test folders but prove nothing.
NOT_TESTS = frozenset({"__init__.py", "conftest.py"})


def is_test_path(path: str) -> bool:
    """Return True for test-named files, or source files inside a test directory."""
    parts = PurePosixPath(normalize(path)).parts
    name = parts[-1]
    if is_contract(name) or name in NOT_TESTS:
        return False
    if any(fnmatch(name, pattern) for pattern in TEST_NAME_PATTERNS):
        return True
    return is_code(name) and not TEST_DIRS.isdisjoint(parts[:-1])


class TestsAddedRule:
    """Passes when a test file gained lines; otherwise warns, or fails if the policy demands."""

    __test__ = False  # Not a pytest test class, despite the name.

    def __init__(self, reader: SourceReaderPort) -> None:
        """Create the rule.

        Args:
            reader: Reads new (untracked) files, whose content git does not count.
        """
        self._reader = reader

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "tests-added"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Look for at least one test file that gained real content."""
        grown = sorted(c.path for c in ctx.diff if is_test_path(c.path) and self._gained(c))
        if grown:
            message = f"{len(grown)} test file(s) added or extended."
            return RuleResult(
                rule_id=self.rule_id, status=RuleStatus.PASS, message=message, findings=tuple(grown)
            )
        strict = ctx.loaded.spec.policy.require_tests
        return RuleResult(
            rule_id=self.rule_id,
            status=RuleStatus.FAIL if strict else RuleStatus.WARN,
            message="No test file gained lines; the change is unproven.",
        )

    def _gained(self, change: FileChange) -> bool:
        """Tracked files need added lines; new files need non-blank content."""
        if not change.untracked:
            return change.added > 0
        return bool((self._reader.read_file(change.path) or "").strip())
