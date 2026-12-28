"""init accepts an uncommitted spec file from an earlier task, so check must not count it."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.paths import is_bookkeeping
from specguard.rules.touched_files_rule import TouchedFilesRule
from specguard.services.spec_service import SpecService
from tests.builders import SPEC_PATH, edits, make_ctx, make_draft, make_spec
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git
from tests.fake_base import UNCOMPARED
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeRepository

EARLIER = "specs/earlier.spec.yaml"


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (SPEC_PATH, True),
        (EARLIER, True),
        ("specs/auth/login.spec.toml", True),
        ("specs/DRAFT.SPEC.YML", True),
        (".specguard/assumptions.jsonl", True),
        ("src/payload.spec.toml", False),
        ("DRAFT.SPEC.TOML", False),
        (".specguard/x.spec.yaml", False),
        ("specs.old/earlier.spec.yaml", False),
        ("specs\\earlier.spec.yml", False),
        ("specs/notes.md", False),
        ("src/spec_service.py", False),
        ("web/login.spec.ts", False),
    ],
)
def test_a_spec_file_is_bookkeeping_only_where_specs_are_kept(path: str, expected: bool) -> None:
    """Under specs/ a spec-named file is one; elsewhere the name alone exempts nothing.

    init and check agree: what check would count as work, init refuses to start on.
    """
    assert is_bookkeeping(path, SPEC_PATH) is expected
    service = SpecService(FakeRepository(), FakeApprovalStore(), FakeChangeSet(edits(path)))
    if expected:
        assert service.init_spec(make_draft()).path == "specs/x.spec.yaml"
    else:
        with pytest.raises(SpecValidationError, match="would be counted as this spec's work"):
            service.init_spec(make_draft())


@pytest.mark.parametrize(
    ("active", "beside", "apart"),
    [
        ("contracts/a.spec.yaml", "contracts/b.spec.toml", "contracts/old/b.spec.toml"),
        ("a.spec.yaml", "b.spec.yml", "src/b.spec.yml"),
    ],
)
def test_spec_files_beside_an_active_spec_kept_elsewhere_are_bookkeeping(
    active: str, beside: str, apart: str
) -> None:
    """`use` activates a spec from any folder; that folder then holds specs, and only it."""
    kept = (beside, "specs/c.spec.yaml")
    assert [is_bookkeeping(path, active) for path in (*kept, apart)] == [True, True, False]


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
    init = ("init", spec_id, "-t", "README.md", *INTENT, "--check-cmd", "git --version")
    assert run_cli(root, *init)[0] == run_as_person(root, "approve", "--yes")[0] == 0
    (root / "README.md").write_text(f"work for {spec_id}\n", encoding="utf-8")


def test_cli_a_spec_file_left_uncommitted_is_not_the_next_specs_work(git_repo: Path) -> None:
    """`commit -a` leaves task A's new spec file behind; B's check neither names nor counts it."""
    _start_and_do(git_repo, "a")
    git(git_repo, "commit", "-q", "-a", "-m", "task A")
    assert "?? specs/a.spec.yaml" in git(git_repo, "status", "--short", "-uall")
    _start_and_do(git_repo, "b")
    code, out = run_cli(git_repo, "check")
    assert (code, "a.spec.yaml" in out) == (0, False)
    assert "The declared file was modified." in out
    assert "No budget declared (1 file(s), 2 line(s))." in out


def test_cli_a_data_file_named_like_a_spec_among_the_sources_is_work(git_repo: Path) -> None:
    """Outside the places specs are kept, the name hides nothing from scope or from the budget."""
    _start_and_do(git_repo, "a")
    (git_repo / "src").mkdir()
    (git_repo / "src" / "payload.spec.yaml").write_text("rows: 3\n", encoding="utf-8")
    code, out = run_cli(git_repo, "check")
    assert (code, "- src/payload.spec.yaml" in out) == (0, True)
    assert "No budget declared (2 file(s), 3 line(s))." in out
    assert "src/payload.spec.yaml" in run_cli(git_repo, "init", "b", "-t", "x.py", *INTENT)[1]
