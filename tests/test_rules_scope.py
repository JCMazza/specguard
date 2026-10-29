"""Unit tests for scope rules: line limit, touched files, locked tests."""

import pytest

from specguard.domain.models import Mode
from specguard.domain.policy import Policy
from specguard.domain.results import RuleStatus
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import SPEC_PATH, make_ctx, make_spec


@pytest.mark.parametrize(("lines", "status"), [(0, "pass"), (50, "pass"), (51, "fail")])
def test_line_limit_boundary(lines: int, status: str) -> None:
    """Exactly 50 lines passes; 51 fails."""
    result = LineLimitRule().evaluate(make_ctx(line_count=lines))
    assert result.status == status
    assert result.rule_id == "line-limit"


def test_line_limit_reports_spec_path_and_custom_budget() -> None:
    """A custom budget is honoured and the offending spec path is reported."""
    result = LineLimitRule(max_lines=5).evaluate(make_ctx(line_count=6))
    assert result.status is RuleStatus.FAIL
    assert result.findings == (SPEC_PATH,)
    assert "limit 5" in result.message


def test_touched_files_pass_when_all_declared_changed() -> None:
    """Every declared file modified, in any order, passes."""
    ctx = make_ctx(make_spec(touches=("a.py", "b.py")), changed=("b.py", "a.py"))
    result = TouchedFilesRule().evaluate(ctx)
    assert result.status is RuleStatus.PASS
    assert result.rule_id == "touched-files"


def test_touched_files_fail_lists_untouched_sorted() -> None:
    """Untouched declared files fail and are listed in sorted order."""
    ctx = make_ctx(make_spec(touches=("z.py", "a.py", "m.py")), changed=("m.py",))
    result = TouchedFilesRule().evaluate(ctx)
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("a.py", "z.py")


def test_touched_files_fail_when_nothing_changed() -> None:
    """An empty change set means the work was never done."""
    assert TouchedFilesRule().evaluate(make_ctx(changed=())).status is RuleStatus.FAIL


@pytest.mark.parametrize(
    "declared", ["src\\app.py", "./src/app.py", " src/app.py ", "lib/../src/./app.py"]
)
def test_touched_files_normalises_paths(declared: str) -> None:
    """Windows separators, './' prefixes and stray spaces in specs still match git paths."""
    ctx = make_ctx(make_spec(touches=(declared,)), changed=("src/app.py",))
    assert TouchedFilesRule().evaluate(ctx).status is RuleStatus.PASS


def test_touched_files_warns_on_scope_creep() -> None:
    """Changes outside the declared scope warn rather than fail."""
    ctx = make_ctx(changed=("src/app.py", "src/other.py"))
    result = TouchedFilesRule().evaluate(ctx)
    assert result.status is RuleStatus.WARN
    assert result.findings == ("src/other.py",)


def test_touched_files_ignores_spec_and_state_files() -> None:
    """Editing the spec itself or .specguard/ state is not scope creep."""
    changed = ("src/app.py", SPEC_PATH, ".specguard/assumptions.jsonl")
    assert TouchedFilesRule().evaluate(make_ctx(changed=changed)).status is RuleStatus.PASS


def test_locked_tests_editable_in_authoring_mode() -> None:
    """Humans may edit locked tests while authoring the contract."""
    ctx = make_ctx(changed=("tests/login.locked.test.py",), mode=Mode.AUTHORING)
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS


def test_locked_tests_tampering_fails_in_implementation_mode() -> None:
    """Any locked test edited during implementation fails, at any depth, sorted."""
    changed = ("deep/dir/b.locked.test.ts", "src/app.py", "a.locked.test.py")
    result = LockedTestRule().evaluate(make_ctx(changed=changed))
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("a.locked.test.py", "deep/dir/b.locked.test.ts")
    assert result.rule_id == "locked-tests"


def test_locked_tests_untouched_passes() -> None:
    """Ordinary test edits are fine during implementation."""
    ctx = make_ctx(changed=("src/app.py", "tests/test_app.py"))
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS


def test_locked_tests_directory_named_locked_is_not_a_match() -> None:
    """Patterns match file names only, never directory names."""
    ctx = make_ctx(changed=("x.locked.test.d/impl.py",))
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS


def test_locked_tests_policy_patterns_and_windows_paths() -> None:
    """Patterns come from the spec's policy, and Windows paths are normalised in findings."""
    spec = make_spec().model_copy(update={"policy": Policy(locked_patterns=("*_locked_test.py",))})
    result = LockedTestRule().evaluate(make_ctx(spec, changed=("tests\\auth_locked_test.py",)))
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("tests/auth_locked_test.py",)


def test_locked_tests_can_be_explicitly_disabled() -> None:
    """An empty pattern list is an explicit opt-out of locked-test protection."""
    spec = make_spec().model_copy(update={"policy": Policy(locked_patterns=())})
    ctx = make_ctx(spec, changed=("a.locked.test.py",))
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS
