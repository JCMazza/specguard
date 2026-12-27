"""Unit tests for the tests-added rule: which paths are tests, and when one has grown."""

import pytest

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleResult, RuleStatus
from specguard.rules.limits import MAX_READ_BYTES
from specguard.rules.tests_added_rule import TestsAddedRule, is_test_path
from tests.builders import make_ctx, make_spec
from tests.fakes import FakeRepository

TESTS = (
    "tests/test_login.py",
    "pkg/login_test.go",
    "web/Login.test.tsx",
    "web/login.spec.ts",
    "src\\__tests__\\helpers.js",
    "spec/models/user_spec.rb",
    "tests/helpers.py",
    "tests/comments.rs",
    "Tests/AppTests/LoginTests.swift",
    "MyApp.Tests/LoginTests.cs",
    "MyApp.Test/LoginChecks.cs",
    "unit-tests/checks.py",
    "integration_tests/checks.py",
    "src/test/java/LoginCheck.java",
    "test/parser.mjs",
    "tests/unit/foo_test.cc",
    "web/Login.Test.TSX",
)
NOT_TESTS = (
    "src/login.py",
    "src/line.rs",
    "specs/login.spec.yaml",
    "tests/fixtures/x.spec.toml",
    "contest/prize.py",
    "latest/build.py",
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/fixtures/payload.json",
    "tests/fixtures/sample_module.py",
    "pkg/testdata/input.go",
    "tests/snapshots/snap_test_login.py",
    "web/__snapshots__/Button.test.tsx.snap",
    "config.test.json",
    ".env.test.local",
    "docker-compose.test.yml",
    "docs/api.spec.md",
    "tests/README.md",
)


@pytest.mark.parametrize("path", TESTS)
def test_test_files_are_recognised_by_name_or_directory(path: str) -> None:
    """A code file is a test when its name says so or a directory above it holds tests."""
    assert is_test_path(path) is True


@pytest.mark.parametrize("path", NOT_TESTS)
def test_data_docs_configs_and_plain_sources_are_not_tests(path: str) -> None:
    """Snapshots, fixtures, configs, docs and contracts prove nothing, wherever they live."""
    assert is_test_path(path) is False


def _evaluate(
    diff: tuple[FileChange, ...], files: dict[str, str] | None = None, *, require: bool = False
) -> RuleResult:
    """Run the rule over diff, reading new files from memory."""
    policy = Policy.model_validate({"require_tests": require})
    spec: AtomicSpec = make_spec().model_copy(update={"policy": policy})
    return TestsAddedRule(FakeRepository(files=files)).evaluate(make_ctx(spec, diff=diff))


def test_passes_on_new_or_extended_tests() -> None:
    """A new test file with content or a tracked one that grew satisfies the gate."""
    diff = (
        FileChange(path="src/app.py", added=3),
        FileChange(path="tests/test_app.py", added=5, deleted=4),
        FileChange(path="tests/test_new.py", untracked=True),
    )
    result = _evaluate(diff, {"tests/test_new.py": "def test_x() -> None:\n    assert 1\n"})
    assert (result.rule_id, result.status) == ("tests-added", RuleStatus.PASS)
    assert result.message == "2 test file(s) gained lines."
    assert result.findings == ("tests/test_app.py", "tests/test_new.py")


@pytest.mark.parametrize(("require", "status"), [(False, RuleStatus.WARN), (True, RuleStatus.FAIL)])
def test_shrunken_or_rewritten_tests_are_listed_not_counted(
    require: bool, status: RuleStatus
) -> None:
    """Deleting forty test lines and adding one is not testing; the policy picks the status."""
    diff = (
        FileChange(path="src/app.py", added=3),
        FileChange(path="tests/test_app.py", added=1, deleted=40),
        FileChange(path="tests/test_other.py", added=1, deleted=1),
    )
    result = _evaluate(diff, require=require)
    assert result.status is status
    assert result.findings == ("tests/test_app.py: +1 -40", "tests/test_other.py: +1 -1")


def test_message_says_tests_are_recognised_by_path() -> None:
    """Tests written inside a source file are not seen, and the message says why."""
    result = _evaluate((FileChange(path="src/line.rs", added=30),))
    assert (result.status, result.findings) == (RuleStatus.WARN, ())
    assert result.message == (
        "No test file gained lines (test files are recognised by path, not by content)."
    )


def test_blank_unreadable_or_oversized_new_test_files_do_not_count() -> None:
    """A new test file counts only for text the size-capped reader returns."""
    names = ("tests/test_blank.py", "tests/test_gone.py", "tests/test_huge.py")
    files = {names[0]: "  \n\n", names[2]: "x" * (MAX_READ_BYTES + 1)}
    result = _evaluate(tuple(FileChange(path=n, untracked=True) for n in names), files)
    assert result.status is RuleStatus.WARN
    assert result.findings == tuple(f"{name}: new, but blank or unreadable" for name in names)
