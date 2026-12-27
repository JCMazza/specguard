"""What a file is for, read from its path alone: a test, documentation, or neither."""

import posixpath
from fnmatch import fnmatchcase

from specguard.domain.conventions import is_code

# Matched against the lower-cased path, so every platform classifies a file the same way.
TEST_NAME_PATTERNS = ("test_*.py", "*_test.py", "*_test.go", "*.test.*", "*.spec.*", "*_spec.rb")
# tests, test, MyApp.Tests, unit-tests, integration_tests; never contest or latest.
TEST_DIR_PATTERNS = ("test", "tests", "*[._-]test", "*[._-]tests", "__tests__", "spec")
# Inputs and recorded outputs: a file that is a test only by its directory is data here.
# A test name still counts, because these are also the names of ordinary packages.
DATA_DIRS = frozenset({"fixtures", "testdata", "snapshots", "__snapshots__"})
# Package markers and fixture plumbing live in test folders but prove nothing.
NOT_TESTS = frozenset({"__init__.py", "conftest.py"})
DOC_SUFFIXES = frozenset({".md", ".markdown", ".rst", ".adoc"})
DOC_DIRS = frozenset({"doc", "docs", "documentation"})


def is_test_dir(name: str) -> bool:
    """Return True for a folder name that says its code is tests, in any letter case."""
    return any(fnmatchcase(name.lower(), pattern) for pattern in TEST_DIR_PATTERNS)


def is_test_path(path: str) -> bool:
    """Return True for a code file that is named as a test or lives under a test directory.

    path is read as git reports it: only '/' separates folders; a backslash belongs to a name.
    """
    *dirs, name = path.lower().split("/")
    if name in NOT_TESTS or not is_code(name):
        return False
    if any(fnmatchcase(name, pattern) for pattern in TEST_NAME_PATTERNS):
        return True
    return DATA_DIRS.isdisjoint(dirs) and any(is_test_dir(part) for part in dirs)


def is_documentation(path: str) -> bool:
    """Return True for a page of prose, a README, or anything but code in a docs folder."""
    *dirs, name = path.lower().split("/")
    stem, suffix = posixpath.splitext(name)
    if is_code(name):
        return False
    return suffix in DOC_SUFFIXES or stem == "readme" or not DOC_DIRS.isdisjoint(dirs)
