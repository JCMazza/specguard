"""A project root inside a larger repository: the scorecard says what it leaves out."""

from pathlib import Path

import pytest

from specguard.adapters.wiring import build_services
from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.nested_root import UNSEEN, NestedRootRule
from tests.builders import make_ctx
from tests.cli_helpers import DONE, INTENT, init_committed_spec, run_as_person, run_cli
from tests.fake_rules import StaticRule

INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")


def _next_step(root: Path) -> str:
    """Return what an agent is told to do about the active spec of root."""
    services = build_services(root)
    return services.approval.status(services.spec.active_spec()).next_step


def _touched_files(root: Path) -> RuleResult:
    """Return the verdict of the touched-files gate for the active spec of root."""
    results = build_services(root).verifier.verify(Mode.IMPLEMENTATION).results
    return next(result for result in results if result.rule_id == "touched-files")


@pytest.mark.parametrize("change", [DONE, None], ids=["changed", "untouched"])
def test_a_sub_directory_root_says_that_siblings_are_not_looked_at(
    git_repo: Path, change: str | None
) -> None:
    """The change next door is invisible to every gate, so the scope gate says so each time."""
    package = git_repo / "services" / "billing"
    package.mkdir(parents=True)
    init_committed_spec(package)
    (git_repo / "sibling.py").write_text(DONE, encoding="utf-8")
    if change:
        (package / "calc.py").write_text(change, encoding="utf-8")
    verdict = _touched_files(package)
    assert verdict.message.endswith(f". {UNSEEN}")
    assert "sibling.py" not in " ".join(verdict.findings)


def test_the_top_of_a_repository_gets_no_such_remark(git_repo: Path) -> None:
    """There is nothing outside to miss."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    assert _touched_files(git_repo).message == "The declared file was modified."


def test_the_remark_changes_nothing_else_about_the_verdict() -> None:
    """Status and rule id are those of the rule that was asked."""
    inner = StaticRule("scope", RuleStatus.WARN)
    rule = NestedRootRule(inner)
    verdict = rule.evaluate(make_ctx())
    assert rule.rule_id == inner.rule_id
    assert (verdict.rule_id, verdict.status) == ("scope", RuleStatus.WARN)
    assert verdict.message == f"static {UNSEEN}"


@pytest.mark.parametrize("nested", [True, False], ids=["package", "top"])
def test_the_next_step_names_the_directory_to_approve_in(git_repo: Path, nested: bool) -> None:
    """At the top of the repository `specguard approve` would not find a package's spec."""
    root = git_repo / "services" / "billing" if nested else git_repo
    root.mkdir(parents=True, exist_ok=True)
    assert run_cli(root, *INIT)[0] == 0
    where = f", in the directory {root}" if nested else ""
    assert f"in their own terminal{where} (never run it yourself)" in _next_step(root)
    assert run_as_person(root, "approve", "--yes")[0] == 0
    assert str(root) not in _next_step(root)
