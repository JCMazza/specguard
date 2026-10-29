"""Unit tests for the policy-driven rules: tests-added and diff-budget."""

import pytest

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.tests_added_rule import TestsAddedRule, is_test_path
from tests.builders import SPEC_PATH, make_ctx, make_spec
from tests.fakes import FakeRepository


def _spec_with(**policy: object) -> AtomicSpec:
    """Return the demo spec with the given policy settings."""
    return make_spec().model_copy(update={"policy": Policy.model_validate(policy)})


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_login.py", True),
        ("pkg/login_test.go", True),
        ("web/Login.test.tsx", True),
        ("web/login.spec.ts", True),
        ("src\\__tests__\\helpers.js", True),
        ("spec/models/user_spec.rb", True),
        ("src/login.py", False),
        ("specs/login.spec.yaml", False),
        ("tests/fixtures/x.spec.toml", False),
        ("contest/prize.py", False),
        ("tests/__init__.py", False),
        ("tests/conftest.py", False),
        ("tests/fixtures/payload.json", False),
        ("tests/helpers.py", True),
    ],
)
def test_is_test_path(path: str, expected: bool) -> None:
    """Tests are recognised by name or directory; spec contracts never count as tests."""
    assert is_test_path(path) is expected


def test_tests_added_passes_on_new_or_extended_tests() -> None:
    """A new (untracked) test file or a test file with added lines satisfies the gate."""
    diff = (
        FileChange(path="src/app.py", added=3),
        FileChange(path="tests/test_app.py", added=2),
        FileChange(path="tests/test_new.py", untracked=True),
    )
    repo = FakeRepository(files={"tests/test_new.py": "def test_x() -> None:\n    assert 1\n"})
    result = TestsAddedRule(repo).evaluate(make_ctx(diff=diff))
    assert result.status is RuleStatus.PASS
    assert result.findings == ("tests/test_app.py", "tests/test_new.py")
    assert result.rule_id == "tests-added"


@pytest.mark.parametrize(("require", "status"), [(False, RuleStatus.WARN), (True, RuleStatus.FAIL)])
def test_tests_added_strictness_follows_policy(require: bool, status: RuleStatus) -> None:
    """Deleting test lines is not testing: warn by default, fail when tests are required."""
    diff = (FileChange(path="src/app.py", added=3), FileChange(path="tests/test_app.py", deleted=4))
    ctx = make_ctx(_spec_with(require_tests=require), diff=diff)
    assert TestsAddedRule(FakeRepository()).evaluate(ctx).status is status


def test_tests_added_ignores_empty_or_unreadable_new_test_files() -> None:
    """A blank or unreadable new test file is not a test; with require_tests it fails."""
    diff = (
        FileChange(path="tests/test_blank.py", untracked=True),
        FileChange(path="tests/test_gone.py", untracked=True),
    )
    rule = TestsAddedRule(FakeRepository(files={"tests/test_blank.py": "  \n\n"}))
    ctx = make_ctx(_spec_with(require_tests=True), diff=diff)
    assert rule.evaluate(ctx).status is RuleStatus.FAIL


def _budget(files: dict[str, str] | None = None) -> DiffBudgetRule:
    """Build a DiffBudgetRule reading untracked files from memory."""
    return DiffBudgetRule(FakeRepository(files=files))


def test_diff_budget_without_limits_reports_size() -> None:
    """With no limits it passes and reports what it measured."""
    ctx = make_ctx(diff=(FileChange(path="a.py", added=3, deleted=2),))
    result = _budget().evaluate(ctx)
    assert (result.status, result.message) == (
        RuleStatus.PASS,
        "No budget declared (1 file(s), 5 line(s)).",
    )
    assert result.rule_id == "diff-budget"


def test_diff_budget_boundaries_and_untracked_files() -> None:
    """Hitting a limit exactly passes; untracked files count their lines; bookkeeping is free."""
    diff = (
        FileChange(path="a.py", added=4),
        FileChange(path="new.py", untracked=True),
        FileChange(path="blob.bin", untracked=True),
        FileChange(path=SPEC_PATH, added=40),
        FileChange(path=".specguard/assumptions.jsonl", added=9),
    )
    spec = _spec_with(max_changed_files=3, max_diff_lines=6)
    result = _budget({"new.py": "x = 1\ny = 2\n"}).evaluate(make_ctx(spec, diff=diff))
    assert (result.status, result.message) == (
        RuleStatus.PASS,
        "Within budget (3 file(s), 6 line(s)).",
    )


def test_diff_budget_reports_every_breach() -> None:
    """Exceeding both limits by one lists both breaches."""
    diff = (FileChange(path="a.py", added=2), FileChange(path="b.py", deleted=1))
    spec = _spec_with(max_changed_files=1, max_diff_lines=2)
    result = _budget().evaluate(make_ctx(spec, diff=diff))
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("changed files: 2 > 1", "changed lines: 3 > 2")
