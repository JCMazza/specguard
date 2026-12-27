"""Unit tests for the diff-budget rule: what it measures and when it fails."""

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.diff_budget_rule import DiffBudgetRule
from tests.builders import SPEC_PATH, make_ctx, make_spec
from tests.fakes import FakeRepository


def _spec_with(**policy: object) -> AtomicSpec:
    """Return the demo spec with the given policy settings."""
    return make_spec().model_copy(update={"policy": Policy.model_validate(policy)})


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
