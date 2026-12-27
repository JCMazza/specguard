"""A project root inside a larger repository: the scorecard says what it leaves out."""

from pathlib import Path

import pytest

from specguard.adapters.wiring import build_services
from specguard.domain.models import Mode
from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.nested_root import UNSEEN, NestedRootRule
from tests.builders import make_ctx
from tests.cli_helpers import DONE, init_committed_spec
from tests.fake_rules import StaticRule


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
    assert _touched_files(git_repo).message == "All 1 declared files modified."


def test_the_remark_changes_nothing_else_about_the_verdict() -> None:
    """Status and rule id are those of the rule that was asked."""
    inner = StaticRule("scope", RuleStatus.WARN)
    rule = NestedRootRule(inner)
    verdict = rule.evaluate(make_ctx())
    assert rule.rule_id == inner.rule_id
    assert (verdict.rule_id, verdict.status) == ("scope", RuleStatus.WARN)
    assert verdict.message == f"static {UNSEEN}"
