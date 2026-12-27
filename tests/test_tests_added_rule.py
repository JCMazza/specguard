"""Unit tests for the tests-added rule: when a test file has grown, and what it reports."""

import pytest

from specguard.domain.models import AtomicSpec
from specguard.domain.policy import Policy
from specguard.domain.results import FileChange, RuleResult, RuleStatus
from specguard.rules.limits import MAX_READ_BYTES
from specguard.rules.tests_added_rule import TestsAddedRule
from tests.builders import make_ctx, make_spec
from tests.fake_base import comparison


def _evaluate(
    diff: tuple[FileChange, ...],
    files: dict[str, str] | None = None,
    *,
    base: dict[str, str] | None = None,
    require: bool = False,
) -> RuleResult:
    """Run the rule over diff, reading files now and at the base commit from memory."""
    policy = Policy.model_validate({"require_tests": require})
    spec: AtomicSpec = make_spec().model_copy(update={"policy": policy})
    return TestsAddedRule(comparison(files, base)).evaluate(make_ctx(spec, diff=diff))


def test_passes_on_new_or_extended_tests() -> None:
    """A new test file with content or a tracked one that grew satisfies the gate."""
    diff = (
        FileChange(path="src/app.py", added=3),
        FileChange(path="tests/test_app.py", added=5, deleted=4),
        FileChange(path="tests/test_new.py", untracked=True),
    )
    result = _evaluate(diff, {"tests/test_new.py": "def test_x() -> None:\n    assert 1\n"})
    assert (result.rule_id, result.status) == ("tests-added", RuleStatus.PASS)
    assert result.message == "2 test file(s) gained lines."
    assert result.findings == ("tests/test_app.py", "tests/test_new.py")


@pytest.mark.parametrize(("require", "status"), [(False, RuleStatus.WARN), (True, RuleStatus.FAIL)])
def test_shrunken_or_rewritten_tests_are_listed_not_counted(
    require: bool, status: RuleStatus
) -> None:
    """Deleting forty test lines and adding one is not testing; the policy picks the status."""
    diff = (
        FileChange(path="src/app.py", added=3),
        FileChange(path="tests/test_app.py", added=1, deleted=40),
        FileChange(path="tests/test_other.py", added=1, deleted=1),
    )
    result = _evaluate(diff, require=require)
    assert result.status is status
    assert result.findings == ("tests/test_app.py: +1 -40", "tests/test_other.py: +1 -1")


def test_a_pass_still_shows_the_test_files_that_did_not_grow() -> None:
    """One new test file satisfies the gate; the tests cut elsewhere stay visible beside it."""
    diff = (
        FileChange(path="tests/test_app.py", added=1, deleted=40),
        FileChange(path="tests/test_blank.py", untracked=True),
        FileChange(path="tests/test_new.py", untracked=True),
    )
    result = _evaluate(diff, {"tests/test_blank.py": "\n", "tests/test_new.py": "assert 1\n"})
    assert result.status is RuleStatus.PASS
    assert result.message == "1 test file(s) gained lines; 2 changed without growing."
    assert result.findings == (
        "tests/test_new.py",
        "tests/test_app.py: +1 -40",
        "tests/test_blank.py: new, but blank, comments only or unreadable",
    )


def test_message_says_tests_are_recognised_by_path() -> None:
    """Tests written inside a source file are not seen, and the message says why."""
    result = _evaluate((FileChange(path="src/line.rs", added=30),))
    assert (result.status, result.findings) == (RuleStatus.WARN, ())
    assert result.message == (
        "No test file gained lines of code; blank lines and comments do not count "
        "(test files are recognised by path, not by content)."
    )


def test_blank_unreadable_oversized_or_comment_only_new_test_files_do_not_count() -> None:
    """A new test file counts only for code in the text the size-capped reader returns."""
    names = ("tests/test_blank.py", "tests/test_gone.py", "tests/test_huge.py", "tests/test_n.py")
    files = {names[0]: "  \n\n", names[2]: "x" * (MAX_READ_BYTES + 1), names[3]: "# later\n"}
    result = _evaluate(tuple(FileChange(path=n, untracked=True) for n in names), files)
    assert result.status is RuleStatus.WARN
    assert result.findings == tuple(
        f"{name}: new, but blank, comments only or unreadable" for name in names
    )


def test_a_tracked_test_file_counts_only_for_lines_of_code() -> None:
    """Blank lines and comments leave a test file as it was; a test beside them counts."""
    old = "def test_a():\n    assert 1\n"
    paths = ("tests/test_padded.py", "tests/test_real.py")
    now = {paths[0]: f"{old}\n\n# checked\n", paths[1]: f"{old}# b\ndef test_b():\n    assert 2\n"}
    diff = tuple(FileChange(path=path, added=3) for path in paths)
    padded = _evaluate(diff[:1], now, base=dict.fromkeys(paths, old), require=True)
    assert padded.status is RuleStatus.FAIL
    assert padded.findings == ("tests/test_padded.py: +3 -0, no line of code gained",)
    both = _evaluate(diff, now, base=dict.fromkeys(paths, old))
    assert (both.status, both.findings[0]) == (RuleStatus.PASS, "tests/test_real.py")
    assert both.message == "1 test file(s) gained lines; 1 changed without growing."
