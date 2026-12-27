"""The tests-added gate when a contract covers documentation alone."""

import pytest

from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.tests_added_rule import TestsAddedRule
from tests.builders import make_ctx, make_spec
from tests.fake_base import comparison

PASS, WARN, FAIL = RuleStatus.PASS, RuleStatus.WARN, RuleStatus.FAIL
PAGES = ("README.md", "docs/logo.svg")
CODE = "src/app.py"
NOT_NEEDED = "No test is called for: the declared files are documentation and no code changed."


@pytest.mark.parametrize(
    ("touches", "changed", "require", "status"),
    [
        (PAGES, PAGES, False, PASS),
        (PAGES, (*PAGES, "notes.txt"), False, PASS),
        (PAGES, PAGES, True, FAIL),
        (PAGES, (*PAGES, CODE), False, WARN),
        ((*PAGES, CODE), PAGES, False, WARN),
        (("config.yaml",), ("config.yaml",), False, WARN),
    ],
)
def test_documentation_alone_calls_for_no_test(
    touches: tuple[str, ...], changed: tuple[str, ...], require: bool, status: RuleStatus
) -> None:
    """It passes unless the spec demands tests, or code was declared or changed beside it."""
    policy = Policy(require_tests=require)
    spec = make_spec(touches=touches).model_copy(update={"policy": policy})
    diff = tuple(FileChange(path=path, added=1) for path in changed)
    result = TestsAddedRule(comparison()).evaluate(make_ctx(spec, diff=diff))
    assert (result.status, result.message == NOT_NEEDED) == (status, status is PASS)
