"""Checks that a test file gained lines. Test files are recognised by path, never by content."""

import re
from fnmatch import fnmatchcase

from specguard.domain.conventions import is_code
from specguard.domain.ports import SourceReaderPort
from specguard.domain.results import FileChange, RuleResult, RuleStatus, VerificationContext
from specguard.rules.limits import MAX_READ_BYTES
from specguard.rules.result import result

# Matched against the lower-cased path, so every platform classifies a file the same way.
TEST_NAME_PATTERNS = ("test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*", "*_spec.rb")
# tests, test, MyApp.Tests, unit-tests, integration_tests; never contest or latest.
TEST_DIR = re.compile(r"(?:^|[._-])tests?$|^__tests__$|^spec$")
# Inputs and recorded outputs: a file that is a test only by its directory is data here.
# A test name still counts, because these are also the names of ordinary packages.
DATA_DIRS = frozenset({"fixtures", "testdata", "snapshots", "__snapshots__"})
# Package markers and fixture plumbing live in test folders but prove nothing.
NOT_TESTS = frozenset({"__init__.py", "conftest.py"})
_UNPROVEN = "No test file gained lines (test files are recognised by path, not by content)."


def is_test_path(path: str) -> bool:
    """Return True for a code file that is named as a test or lives under a test directory.

    path is read as git reports it: only '/' separates folders; a backslash belongs to a name.
    """
    *dirs, name = path.lower().split("/")
    if name in NOT_TESTS or not is_code(name):
        return False
    if any(fnmatchcase(name, pattern) for pattern in TEST_NAME_PATTERNS):
        return True
    return DATA_DIRS.isdisjoint(dirs) and any(TEST_DIR.search(part) for part in dirs)


def _not_grown(change: FileChange) -> str:
    """Describe a test file that changed without growing."""
    if change.untracked:
        return f"{change.path}: new, but blank or unreadable"
    return f"{change.path}: +{change.added} -{change.deleted}"


class TestsAddedRule:
    """Passes when a test file grew; otherwise warns, or fails if the policy demands tests."""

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
        """Count the test files that grew; list the ones that changed without growing."""
        changed = [change for change in ctx.diff if is_test_path(change.path)]
        grown = {change.path for change in changed if self._gained(change)}
        rest = [_not_grown(change) for change in changed if change.path not in grown]
        if not grown:
            status = RuleStatus.FAIL if ctx.loaded.spec.policy.require_tests else RuleStatus.WARN
            return result(self.rule_id, status, _UNPROVEN, rest)
        others = f"; {len(rest)} changed without growing" if rest else ""
        message = f"{len(grown)} test file(s) gained lines{others}."
        return result(self.rule_id, RuleStatus.PASS, message, [*sorted(grown), *rest])

    def _gained(self, change: FileChange) -> bool:
        """A tracked file must grow on balance; a new file needs non-blank text."""
        if not change.untracked:
            return change.added > change.deleted
        text = self._reader.read_source(change.path, MAX_READ_BYTES)
        return bool((text or "").strip())
