"""Scope gates read paths as git reports them: no look-alike stands in, and little is exempt."""

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.tests_added_rule import TestsAddedRule, is_test_path
from specguard.rules.touched_files_rule import TouchedFilesRule
from specguard.services.spec_service import SpecService
from tests.builders import SPEC_PATH, edits, make_ctx, make_draft, make_spec
from tests.fake_base import UNCOMPARED
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeRepository

LOG = ".specguard/assumptions.jsonl"
OUTSIDE = "{} (outside the declared scope)"


@pytest.mark.parametrize("decoy", ["src/app.py ", " src/app.py", "src\\app.py"])
def test_a_look_alike_file_does_not_stand_in_for_a_declared_one(decoy: str) -> None:
    """A name with an edge space or a backslash is another file: untouched stays untouched."""
    alone = TouchedFilesRule(UNCOMPARED).evaluate(make_ctx(changed=(decoy,)))
    beside = TouchedFilesRule(UNCOMPARED).evaluate(make_ctx(changed=("src/app.py", decoy)))
    assert (alone.status, alone.findings) == (
        RuleStatus.FAIL,
        ("src/app.py (not modified)", OUTSIDE.format(decoy)),
    )
    assert (beside.status, beside.findings) == (RuleStatus.WARN, (OUTSIDE.format(decoy),))


@pytest.mark.parametrize(
    "parked",
    [".specguard/impl.py", ".specguard/x.spec.yaml", ".specguard\\impl.py", f"{LOG} "],
)
def test_a_file_parked_under_the_state_directory_is_in_scope_and_in_the_budget(parked: str) -> None:
    """One named like a spec or like the log is too: only the log itself is exempt there."""
    changed = ("src/app.py", SPEC_PATH, LOG, parked)
    scope = TouchedFilesRule(UNCOMPARED).evaluate(make_ctx(changed=changed))
    one_file = make_spec().model_copy(update={"policy": Policy(max_changed_files=1)})
    budget = DiffBudgetRule(FakeRepository()).evaluate(make_ctx(one_file, changed=changed))
    assert (scope.status, scope.findings) == (RuleStatus.WARN, (OUTSIDE.format(parked),))
    assert budget.findings == ("changed files: 2 > 1",)


@pytest.mark.parametrize("own", [SPEC_PATH, "Specs/DEMO.spec.yaml"])
def test_a_spec_cannot_declare_its_own_file_as_work(own: str) -> None:
    """The spec file always differs from the base, so declaring it would prove nothing."""
    spec = make_spec(touches=("src/app.py", own))
    result = TouchedFilesRule(UNCOMPARED).evaluate(
        make_ctx(spec, changed=("src/app.py", SPEC_PATH))
    )
    assert (result.status, result.findings) == (RuleStatus.FAIL, (f"{own} (the spec's own file)",))
    assert result.message == (
        "The spec declares its own file, which changes with every edit and proves nothing. "
        "Remove it from touches."
    )


@pytest.mark.parametrize(
    ("declared", "reported"),
    [("src/Login.py", "src/login.py"), ("src/caf\u00e9.py", "src/cafe\u0301.py")],
)
def test_a_path_declared_in_another_spelling_fails_and_names_what_git_reports(
    declared: str, reported: str
) -> None:
    """Letter case and Unicode form are compared exactly; the finding points at the near miss."""
    ctx = make_ctx(make_spec(touches=(declared, "b.py")), changed=(reported, "c.py"))
    result = TouchedFilesRule(UNCOMPARED).evaluate(ctx)
    assert result.status is RuleStatus.FAIL
    assert result.findings == (
        "b.py (not modified)",
        f"{declared} (git reports {reported}: check the spelling in touches)",
        *(OUTSIDE.format(path) for path in (reported, "c.py")),
    )


def test_a_changed_file_that_is_declared_itself_is_not_offered_as_a_spelling() -> None:
    """With both spellings declared, the changed one cannot explain the missing one."""
    ctx = make_ctx(make_spec(touches=("a.py", "A.py")), changed=("a.py",))
    assert TouchedFilesRule(UNCOMPARED).evaluate(ctx).findings == ("A.py (not modified)",)


@pytest.mark.parametrize("path", [" ", ".", "tests/ ", "tests\\test_app.py", "src\\tests\\x.py"])
def test_odd_file_names_are_not_tests_and_do_not_crash_the_gate(path: str) -> None:
    """A whitespace-only name, or a backslash that is part of a name, makes no test file."""
    assert is_test_path(path) is False
    diff = (FileChange(path="src/app.py", added=1), FileChange(path=path, added=5))
    assert TestsAddedRule(UNCOMPARED).evaluate(make_ctx(diff=diff)).status is RuleStatus.WARN


def test_init_treats_a_file_parked_under_the_state_directory_as_a_leftover() -> None:
    """It would be counted as the new spec's work, whatever its name; only the log would not."""
    changes = FakeChangeSet(edits(LOG, ".specguard/impl.py", ".specguard/x.spec.yaml"))
    service = SpecService(FakeRepository(), FakeApprovalStore(), changes)
    leftovers = r"\.specguard/impl\.py, \.specguard/x\.spec\.yaml"
    with pytest.raises(SpecValidationError, match=f"spec's work: {leftovers}\\. Commit"):
        service.init_spec(make_draft())
