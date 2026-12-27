"""init starts from a clean tree: what an earlier task left behind is not the new spec's work."""

from pathlib import Path

import pytest
from fastmcp.exceptions import ToolError

from specguard.adapters.cli_support import EXIT_ERROR
from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.exceptions import CommandExecutionError, SpecValidationError
from specguard.services.spec_service import SpecService
from tests.builders import edits, make_draft
from tests.cli_helpers import INTENT, run_cli
from tests.conftest import git
from tests.fake_runners import FakeChangeSet
from tests.fake_state import FakeApprovalStore
from tests.fakes import FakeRepository
from tests.mcp_helpers import Arguments, call, read_manual

LEFTOVERS = ("src/auth.py", "tests/test_auth.py")
REFUSAL = (
    "Uncommitted changes would be counted as this spec's work: {listed}. "
    "Commit them or run `git stash -u`, then create the spec again."
)
INIT = ("init", "billing", "-t", "src/auth.py", *INTENT, "--check-cmd", "git --version")
PROPOSAL: Arguments = {
    "spec_id": "billing",
    "touches": ["src/auth.py"],
    "intent": INTENT[1],
    "check_cmd": "git --version",
}


def _service(*changed: str, head: bool = True) -> tuple[SpecService, FakeRepository, FakeChangeSet]:
    """Build a SpecService whose working tree differs from HEAD in the changed paths."""
    repo, changes = FakeRepository(), FakeChangeSet(edits(*changed), None if head else {})
    return SpecService(repo, FakeApprovalStore(), changes), repo, changes


def _leave_work_behind(root: Path) -> None:
    """Leave an earlier task's work in the tree: one tracked edit and one untracked test."""
    (root / "README.md").write_text("edited by task A\n", encoding="utf-8")
    (root / "tests").mkdir()
    (root / "tests" / "test_auth.py").write_text("def test_a(): assert True\n", encoding="utf-8")


def test_init_refuses_a_tree_with_leftovers_and_writes_nothing() -> None:
    """The refusal names the leftover files and how to clear them, comparing with HEAD."""
    service, repo, changes = _service(*LEFTOVERS)
    with pytest.raises(SpecValidationError) as refused:
        service.init_spec(make_draft())
    assert str(refused.value) == REFUSAL.format(listed="src/auth.py, tests/test_auth.py")
    assert (repo.files, changes.refs) == ({}, ["HEAD"])


@pytest.mark.parametrize(("count", "rest"), [(5, ""), (6, " and 1 more"), (8, " and 3 more")])
def test_the_refusal_names_five_leftovers_and_counts_the_rest(count: int, rest: str) -> None:
    """A long list cannot push the advice out of the one line the error has."""
    service, _, _ = _service(*(f"f{index}.py" for index in range(count)))
    with pytest.raises(SpecValidationError) as refused:
        service.init_spec(make_draft())
    assert str(refused.value) == REFUSAL.format(listed=f"f0.py, f1.py, f2.py, f3.py, f4.py{rest}")


def test_spec_files_and_specguard_state_are_not_leftovers() -> None:
    """An earlier spec, one filed below specs/ and the assumption log never block a new spec."""
    bookkeeping = ("specs/a.spec.yaml", "specs/auth/B.SPEC.TOML", ".specguard/assumptions.jsonl")
    service, repo, _ = _service(*bookkeeping)
    assert service.init_spec(make_draft()).path in repo.files


def test_a_caller_may_allow_a_dirty_tree() -> None:
    """With allow_dirty the leftovers are accepted without even being listed."""
    service, repo, changes = _service(*LEFTOVERS)
    assert service.init_spec(make_draft(), allow_dirty=True).path in repo.files
    assert changes.refs == []


def test_a_missing_commit_and_a_bad_draft_are_reported_before_the_leftovers() -> None:
    """The existing errors keep their place: the tree is only examined for a spec worth writing."""
    with pytest.raises(CommandExecutionError, match="'HEAD' does not resolve"):
        _service(*LEFTOVERS, head=False)[0].init_spec(make_draft())
    service, _, changes = _service(*LEFTOVERS)
    with pytest.raises(SpecValidationError, match="Invalid spec 'Bad Id': id"):
        service.init_spec(make_draft("Bad Id"))
    assert changes.refs == []


def test_cli_init_refuses_leftovers_until_they_are_committed(git_repo: Path) -> None:
    """Work left by an earlier task stops init in one line; once committed, init goes ahead."""
    _leave_work_behind(git_repo)
    code, out = run_cli(git_repo, *INIT)
    refusal = REFUSAL.format(listed="README.md, tests/test_auth.py")
    option = "To count them as this spec's work, add --allow-dirty."
    assert (code, " ".join(out.split())) == (EXIT_ERROR, f"error: {refusal} {option}")
    assert not (git_repo / "specs").exists()
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "task A")
    assert run_cli(git_repo, *INIT)[0] == 0


def test_cli_allow_dirty_is_the_persons_override(git_repo: Path) -> None:
    """--allow-dirty creates the spec anyway, and the leftovers then count as its work."""
    _leave_work_behind(git_repo)
    assert run_cli(git_repo, *INIT, "--allow-dirty")[0] == 0
    assert "tests/test_auth.py" in run_cli(git_repo, "check")[1]


@pytest.mark.parametrize("extra", [{}, {"allow_dirty": True}])
def test_an_agent_cannot_start_a_spec_on_leftovers(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch, extra: Arguments
) -> None:
    """Over MCP the refusal stands, there is no override, and the tool says who decides."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    _leave_work_behind(git_repo)
    with pytest.raises(ToolError) as refused:
        call("init_spec", {**PROPOSAL, **extra})
    assert "allow-dirty" not in str(refused.value)
    assert not (git_repo / "specs").exists()
    assert "uncommitted changes" in read_manual().tools["init_spec"].description
