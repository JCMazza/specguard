"""Unit tests for scope rules: line limit, touched files."""

import pytest

from specguard.domain.results import RuleStatus
from specguard.rules.line_limit_rule import LineLimitRule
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
