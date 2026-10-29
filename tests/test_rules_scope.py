"""Unit tests for scope rules: line limit, touched files, locked tests."""

import pytest

from specguard.domain.models import Mode, RuleStatus
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.fakes import SPEC_PATH, make_ctx, make_spec


@pytest.mark.parametrize(("lines", "status"), [(0, "pass"), (50, "pass"), (51, "fail")])
def test_line_limit_boundary(lines: int, status: str) -> None:
    result = LineLimitRule().evaluate(make_ctx(line_count=lines))
    assert result.status == status
    assert result.rule_id == "line-limit"


def test_line_limit_reports_spec_path_and_custom_budget() -> None:
    result = LineLimitRule(max_lines=5).evaluate(make_ctx(line_count=6))
    assert result.status is RuleStatus.FAIL
    assert result.findings == (SPEC_PATH,)
    assert "limit 5" in result.message


def test_touched_files_pass_when_all_declared_changed() -> None:
    ctx = make_ctx(make_spec(touches=("a.py", "b.py")), changed=("b.py", "a.py"))
    result = TouchedFilesRule().evaluate(ctx)
    assert result.status is RuleStatus.PASS
    assert result.rule_id == "touched-files"


def test_touched_files_fail_lists_untouched_sorted() -> None:
    ctx = make_ctx(make_spec(touches=("z.py", "a.py", "m.py")), changed=("m.py",))
    result = TouchedFilesRule().evaluate(ctx)
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("a.py", "z.py")


def test_touched_files_fail_when_nothing_changed() -> None:
    assert TouchedFilesRule().evaluate(make_ctx(changed=())).status is RuleStatus.FAIL


@pytest.mark.parametrize("declared", ["src\\app.py", "./src/app.py", " src/app.py "])
def test_touched_files_normalises_paths(declared: str) -> None:
    ctx = make_ctx(make_spec(touches=(declared,)), changed=("src/app.py",))
    assert TouchedFilesRule().evaluate(ctx).status is RuleStatus.PASS


def test_touched_files_warns_on_scope_creep() -> None:
    ctx = make_ctx(changed=("src/app.py", "src/other.py"))
    result = TouchedFilesRule().evaluate(ctx)
    assert result.status is RuleStatus.WARN
    assert result.findings == ("src/other.py",)


def test_touched_files_ignores_spec_and_state_files() -> None:
    changed = ("src/app.py", SPEC_PATH, ".specguard/assumptions.jsonl")
    assert TouchedFilesRule().evaluate(make_ctx(changed=changed)).status is RuleStatus.PASS


def test_locked_tests_editable_in_authoring_mode() -> None:
    ctx = make_ctx(changed=("tests/login.locked.test.py",), mode=Mode.AUTHORING)
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS


def test_locked_tests_tampering_fails_in_implementation_mode() -> None:
    changed = ("deep/dir/b.locked.test.ts", "src/app.py", "a.locked.test.py")
    result = LockedTestRule().evaluate(make_ctx(changed=changed))
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("a.locked.test.py", "deep/dir/b.locked.test.ts")
    assert result.rule_id == "locked-tests"


def test_locked_tests_untouched_passes() -> None:
    ctx = make_ctx(changed=("src/app.py", "tests/test_app.py"))
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS


def test_locked_tests_directory_named_locked_is_not_a_match() -> None:
    ctx = make_ctx(changed=("x.locked.test.d/impl.py",))
    assert LockedTestRule().evaluate(ctx).status is RuleStatus.PASS


def test_locked_tests_custom_patterns_and_windows_paths() -> None:
    rule = LockedTestRule(patterns=("*_locked_test.py",))
    result = rule.evaluate(make_ctx(changed=("tests\\auth_locked_test.py",)))
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("tests/auth_locked_test.py",)
