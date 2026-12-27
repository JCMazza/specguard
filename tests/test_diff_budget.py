"""Unit tests for the diff-budget rule: limits, and changes git gives no line counts for."""

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.diff_budget_rule import DiffBudgetRule
from tests.builders import SPEC_PATH, make_ctx, make_spec
from tests.fakes import FakeRepository

NESTED = "vendor/: has its own .git, so its files are not listed; gitignore it or move it out"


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


def test_files_git_gave_no_counts_for_are_measured_from_disk() -> None:
    """A `-diff` text file counts every line it holds; a real binary or a deleted file none."""
    diff = (
        FileChange(path="hidden.py", binary=True),
        FileChange(path="logo.png", binary=True),
        FileChange(path="a.py", added=1),
    )
    spec = _spec_with(max_diff_lines=3)
    result = _budget({"hidden.py": "a = 1\nb = 2\nc = 3\n"}).evaluate(make_ctx(spec, diff=diff))
    assert result.status is RuleStatus.FAIL
    assert result.findings == ("changed lines: 4 > 3",)


def test_nested_repository_fails_a_declared_budget_by_name() -> None:
    """A directory with its own .git hides its files, so a declared limit cannot be checked."""
    diff = (FileChange(path="vendor/", untracked=True), FileChange(path="a.py", added=2))
    result = _budget().evaluate(make_ctx(_spec_with(max_changed_files=5), diff=diff))
    assert (result.status, result.message) == (
        RuleStatus.FAIL,
        "Diff cannot be measured (2 file(s), 2 line(s)).",
    )
    assert result.findings == (NESTED,)
    both = _budget().evaluate(make_ctx(_spec_with(max_diff_lines=1), diff=diff))
    assert both.findings == (NESTED, "changed lines: 2 > 1")


def test_nested_repository_is_only_counted_when_no_budget_is_declared() -> None:
    """Without a limit there is nothing to protect: the directory is one reported path."""
    diff = (FileChange(path="vendor/", untracked=True),)
    result = _budget().evaluate(make_ctx(diff=diff))
    assert (result.status, result.message) == (
        RuleStatus.PASS,
        "No budget declared (1 file(s), 0 line(s)).",
    )
