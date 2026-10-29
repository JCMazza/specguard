"""Checks that the change adds or extends tests, so new behaviour is proven, not just written."""

from fnmatch import fnmatch
from pathlib import PurePosixPath

from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.paths import normalize

TEST_NAME_PATTERNS = ("test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*", "*_spec.rb")
TEST_DIRS = frozenset({"tests", "test", "__tests__", "spec"})
# Spec contracts (x.spec.yaml) match "*.spec.*" by name but are never tests.
CONTRACT_PATTERNS = ("*.spec.yaml", "*.spec.yml", "*.spec.toml")


def is_test_path(path: str) -> bool:
    """Return True if path looks like a test by file name or by a test directory."""
    parts = PurePosixPath(normalize(path)).parts
    name = parts[-1]
    if any(fnmatch(name, pattern) for pattern in CONTRACT_PATTERNS):
        return False
    by_name = any(fnmatch(name, pattern) for pattern in TEST_NAME_PATTERNS)
    return by_name or not TEST_DIRS.isdisjoint(parts[:-1])


def _gained_lines(change: FileChange) -> bool:
    """Return True if the change adds content (deleting tests proves nothing)."""
    return change.untracked or change.added > 0


class TestsAddedRule:
    """Passes when a test file gained lines; otherwise warns, or fails if the policy demands."""

    __test__ = False  # Not a pytest test class, despite the name.

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "tests-added"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Look for at least one test file that gained lines."""
        grown = sorted(c.path for c in ctx.diff if _gained_lines(c) and is_test_path(c.path))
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
