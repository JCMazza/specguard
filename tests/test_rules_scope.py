"""Unit tests for scope rules: line limit, touched files."""

import pytest

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.domain.results import RuleStatus
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import SPEC_PATH, make_ctx, make_spec
from tests.fake_base import UNCOMPARED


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
    result = TouchedFilesRule(UNCOMPARED).evaluate(ctx)
    assert result.status is RuleStatus.PASS
    assert result.rule_id == "touched-files"


def test_touched_files_fail_lists_untouched_sorted() -> None:
    """Untouched declared files fail and are listed in sorted order."""
    ctx = make_ctx(make_spec(touches=("z.py", "a.py", "m.py")), changed=("m.py",))
    result = TouchedFilesRule(UNCOMPARED).evaluate(ctx)
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("a.py (not modified)", "z.py (not modified)")


def test_touched_files_fail_when_nothing_changed() -> None:
    """An empty change set means the work was never done."""
    assert TouchedFilesRule(UNCOMPARED).evaluate(make_ctx(changed=())).status is RuleStatus.FAIL


@pytest.mark.parametrize(
    "declared", ["src\\app.py", "./src/app.py", " src/app.py ", "lib/../src/./app.py"]
)
def test_a_path_declared_in_any_accepted_spelling_matches_what_git_reports(declared: str) -> None:
    """The spec stores one spelling, so the gate compares it with git's path as it is."""
    ctx = make_ctx(make_spec(touches=(declared,)), changed=("src/app.py",))
    assert TouchedFilesRule(UNCOMPARED).evaluate(ctx).status is RuleStatus.PASS


def _scoped(*, strict: bool) -> AtomicSpec:
    """Return the demo spec with strict_scope switched on or off."""
    return make_spec().model_copy(update={"policy": Policy(strict_scope=strict)})


@pytest.mark.parametrize(("strict", "status"), [(False, RuleStatus.WARN), (True, RuleStatus.FAIL)])
def test_a_change_outside_scope_warns_or_fails_as_the_policy_says(
    strict: bool, status: RuleStatus
) -> None:
    """Scope creep warns by default and fails under strict_scope; both name the files."""
    ctx = make_ctx(_scoped(strict=strict), changed=("src/app.py", "b.py", "tests/helper.py"))
    result = TouchedFilesRule(UNCOMPARED).evaluate(ctx)
    listed = ("b.py (outside the declared scope)", "tests/helper.py (outside the declared scope)")
    assert (result.status, result.findings) == (status, listed)
    assert result.message.startswith("Files changed outside spec scope")
    assert ("strict_scope" in result.message) is strict


@pytest.mark.parametrize("strict", [False, True])
def test_touched_files_ignores_spec_and_state_files(strict: bool) -> None:
    """Editing the spec itself or the assumption log is never scope creep, strict or not."""
    changed = ("src/app.py", SPEC_PATH, ".specguard/assumptions.jsonl")
    ctx = make_ctx(_scoped(strict=strict), changed=changed)
    assert TouchedFilesRule(UNCOMPARED).evaluate(ctx).status is RuleStatus.PASS
