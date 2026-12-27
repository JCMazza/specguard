"""init accepts an uncommitted spec file from an earlier task, so check must not count it."""

from pathlib import Path

import pytest

from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.paths import is_bookkeeping
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import SPEC_PATH, make_ctx, make_spec
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git
from tests.fake_base import UNCOMPARED
from tests.fakes import FakeRepository

EARLIER = "specs/earlier.spec.yaml"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (SPEC_PATH, True),
        (EARLIER, True),
        ("specs\\earlier.spec.yml", True),
        ("./DRAFT.SPEC.TOML", True),
        ("src/payload.spec.toml", True),
        (".specguard/x.spec.yaml", True),
        (".specguard/assumptions.jsonl", True),
        ("specs/notes.md", False),
        ("src/spec_service.py", False),
        ("web/login.spec.ts", False),
    ],
)
def test_every_spec_file_is_bookkeeping_not_only_the_active_one(path: str, expected: bool) -> None:
    """Spec files are recognised by name wherever they lie, as init does; others still count."""
    assert is_bookkeeping(path, SPEC_PATH) is expected


def test_an_active_spec_without_the_spec_suffix_is_still_bookkeeping() -> None:
    """`use plan.yaml` activates a file the name test does not know; its own path exempts it."""
    assert is_bookkeeping("plan.yaml", "plan.yaml")
    assert not is_bookkeeping("other.yaml", "plan.yaml")


def test_an_earlier_specs_file_is_neither_scope_creep_nor_part_of_the_budget() -> None:
    """With a one-file budget, the work plus a leftover spec file passes both gates."""
    spec = make_spec().model_copy(update={"policy": Policy(max_changed_files=1)})
    diff = (FileChange(path="src/app.py", added=2), FileChange(path=EARLIER, untracked=True))
    ctx = make_ctx(spec, diff=diff)
    scope = TouchedFilesRule(UNCOMPARED).evaluate(ctx)
    budget = DiffBudgetRule(FakeRepository({EARLIER: "id: earlier\n" * 16})).evaluate(ctx)
    assert (scope.status, scope.findings) == (RuleStatus.PASS, ())
    assert (budget.status, budget.message) == (
        RuleStatus.PASS,
        "Within budget (1 file(s), 2 line(s)).",
    )


def _start_and_do(root: Path, spec_id: str) -> None:
    """Create and approve a spec that touches README.md, then do its work."""
    code, _ = run_cli(
        root, "init", spec_id, "-t", "README.md", *INTENT, "--check-cmd", "git --version"
    )
    assert (code, run_as_person(root, "approve", "--yes")[0]) == (0, 0)
    (root / "README.md").write_text(f"work for {spec_id}\n", encoding="utf-8")


def test_cli_a_spec_file_left_uncommitted_is_not_the_next_specs_work(git_repo: Path) -> None:
    """`commit -a` leaves task A's new spec file behind; B's check neither names nor counts it."""
    _start_and_do(git_repo, "a")
    git(git_repo, "commit", "-q", "-a", "-m", "task A")
    assert "?? specs/a.spec.yaml" in git(git_repo, "status", "--short", "-uall")
    _start_and_do(git_repo, "b")
    code, out = run_cli(git_repo, "check")
    assert (code, "a.spec.yaml" in out) == (0, False)
    assert "All 1 declared files modified." in out
    assert "No budget declared (1 file(s), 2 line(s))." in out
