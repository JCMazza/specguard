"""Which declared files the anti-slop rule reads, skips and rejects before any detector runs."""

import pytest

from specguard.domain.results import RuleResult, RuleStatus
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.limits import MAX_READ_BYTES
from tests.builders import make_ctx, make_spec
from tests.fakes import FakeRepository

CLEAN = "def add(a: int, b: int) -> int:\n    return a + b\n"
STUB = "def main():\n    pass\n"
UNREADABLE = "cannot be read (deleted, binary, not UTF-8 or over 2 MB)"


def _check(
    touches: tuple[str, ...], files: dict[str, str], changed: tuple[str, ...] = ()
) -> RuleResult:
    """Evaluate the rule for a spec declaring touches over in-memory files."""
    ctx = make_ctx(make_spec(touches=touches), changed=changed)
    return AntiSlopRule(FakeRepository(files=files)).evaluate(ctx)


def test_files_not_created_yet_are_left_to_touched_files() -> None:
    """Before any code exists there is nothing to scan, and the message says so."""
    result = _check(("src/app.py", "src/new.py"), {})
    assert (result.status, result.findings) == (RuleStatus.PASS, ())
    assert result.message.startswith("No slop detected in 0 file(s): ")
    partly = _check(("src/app.py", "src/new.py"), {"src/app.py": CLEAN}, changed=("src/app.py",))
    assert partly.message.startswith("No slop detected in 1 file(s): ")


def test_a_changed_file_that_cannot_be_read_fails_closed() -> None:
    """A deleted, undecodable or oversized declared file is part of the change but unverifiable."""
    touches = ("src/gone.py", "src/huge.py")
    result = _check(touches, {"src/huge.py": "x" * (MAX_READ_BYTES + 1)}, changed=touches)
    assert result.status is RuleStatus.FAIL
    assert result.message == "2 finding(s) in declared files."
    assert result.findings == (f"src/gone.py: {UNREADABLE}", f"src/huge.py: {UNREADABLE}")


def test_declared_paths_are_normalised_and_read_once() -> None:
    """Backslashes, padding and ./ name one file, as they do for touched-files."""
    touches = ("src\\app.py", " src/app.py ", "./src/app.py", "src/app.py")
    result = _check(touches, {"src/app.py": STUB})
    assert result.findings == ("src/app.py: line 1: stub body in main()",)
    assert _check(touches, {"src/app.py": CLEAN}).message.startswith("No slop detected in 1 file")


def test_suffix_case_does_not_change_the_detector() -> None:
    """A declared Build.PY is parsed as Python, so its stub is found."""
    result = _check(("scripts/Build.PY",), {"scripts/Build.PY": STUB})
    assert result.findings == ("scripts/Build.PY: line 1: stub body in main()",)


@pytest.mark.parametrize("content", ["", "  \n\n\t\n"])
def test_an_empty_declared_file_holds_no_work(content: str) -> None:
    """A declared file with no text fails, whatever its type."""
    result = _check(("src/new.py", "docs/guide.md"), {"src/new.py": content, "docs/guide.md": ""})
    assert result.status is RuleStatus.FAIL
    assert result.findings == (
        "src/new.py: is empty; write its content or remove it from touches",
        "docs/guide.md: is empty; write its content or remove it from touches",
    )


def test_marker_files_may_be_empty() -> None:
    """Package and placeholder markers are empty by convention and count as read."""
    touches = ("src/pkg/__init__.py", "src/pkg/py.typed", "assets/.gitkeep")
    result = _check(touches, dict.fromkeys(touches, ""))
    assert result.status is RuleStatus.PASS
    assert result.message.startswith("No slop detected in 3 file(s): ")


def test_one_unanalysable_file_does_not_hide_the_others() -> None:
    """A file too deeply nested to analyse is one finding; the next file is still scanned."""
    files = {"src/gen.py": "x = " + "+".join(["1"] * 5000) + "\n", "src/app.py": STUB}
    result = _check(("src/gen.py", "src/app.py"), files)
    assert len(result.findings) == 2
    assert result.findings[0].startswith("src/gen.py: too deeply nested for Python ")
    assert result.findings[1] == "src/app.py: line 1: stub body in main()"
