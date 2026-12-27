"""Which changes have a text to compare, and which are work whatever the text says."""

import pytest

from specguard.domain.results import FileChange, RuleStatus
from specguard.rules.substance import Extent
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import make_ctx, make_spec
from tests.fake_base import comparison
from tests.fake_runners import HEAD_SHA

OLD = "x = 1\n"
EDIT = FileChange(path="a.py", added=1)
NEW = FileChange(path="a.py", untracked=True)
CONFIRM = (
    "Declared files changed only in comments or spacing. Confirm that this was the whole task."
)


@pytest.mark.parametrize(
    ("change", "now", "before"),
    [
        (EDIT, None, OLD),
        (EDIT, "x = 1\0\n\n", "x = 1\0\n"),
        (FileChange(path="a.py"), OLD, OLD),
        (NEW, "", None),
        (NEW, OLD, None),
    ],
    ids=["deleted", "binary", "mode only", "new and empty", "new"],
)
def test_a_change_no_text_can_belittle_is_work(
    change: FileChange, now: str | None, before: str | None
) -> None:
    """The gates judge these changes by git's report alone."""
    files = [{} if text is None else {"a.py": text} for text in (now, before)]
    assert comparison(*files).extent(change, HEAD_SHA) is Extent.WORK


def test_line_endings_alone_are_layout() -> None:
    """Both readers normalise line ends, so equal texts with counted lines differ only there."""
    assert comparison({"a.py": OLD}, {"a.py": OLD}).extent(EDIT, HEAD_SHA) is Extent.LAYOUT


@pytest.mark.parametrize(
    ("path", "extent"), [("src/a.py", Extent.COMMENTS), ("src/__init__.py", Extent.WORK)]
)
def test_a_new_file_of_comments_is_no_work_unless_it_is_a_marker(path: str, extent: Extent) -> None:
    """A licence header is all a package marker ever holds."""
    change = FileChange(path=path, untracked=True)
    assert comparison({path: "# Copyright\n"}).extent(change, HEAD_SHA) is extent


@pytest.mark.parametrize(
    ("change", "now", "before", "gained"),
    [
        (EDIT, None, OLD, True),
        (EDIT, OLD, None, True),
        (EDIT, "# a\n", None, False),
        (FileChange(path="a.py", binary=True), OLD, None, True),
        (
            FileChange(path="a.py", added=1, deleted=3),
            "x = 1\ny = 2\n",
            f"# a\n# b\n# c\n{OLD}",
            True,
        ),
        (NEW, None, None, False),
    ],
)
def test_gaining_code_is_counted_in_lines_of_code_where_there_is_text(
    change: FileChange, now: str | None, before: str | None, gained: bool
) -> None:
    """A new file gains all it holds; without a present text git's line counts decide."""
    files = [{} if text is None else {"a.py": text} for text in (now, before)]
    assert comparison(*files).gained_code(change, HEAD_SHA) is gained


@pytest.mark.parametrize(
    ("base", "extent"),
    [
        ("// Package a counts.\npackage a\n", Extent.WORK),
        ("// Copyright\n", Extent.WORK),
        ("// Package a counts.\npackage a\nvar x = 1\n", Extent.COMMENTS),
    ],
)
def test_editing_the_comments_of_a_file_that_is_all_comments_is_work(
    base: str, extent: Extent
) -> None:
    """Go's doc.go holds one line of code, so its documentation is all there is to edit."""
    edited = base.replace("// ", "// Edited: ")
    compared = comparison({"doc.go": edited}, {"doc.go": base})
    assert compared.extent(FileChange(path="doc.go", added=1, deleted=1), HEAD_SHA) is extent


def test_the_scope_gate_fails_for_layout_and_warns_for_comments() -> None:
    """Both verdicts name the file and what changed in it, beside the gate's other findings."""
    code = f"{OLD}y = 2\n"
    base = {"a.py": code, "b.py": code}
    rule = TouchedFilesRule(comparison({"a.py": f"{code}\n", "b.py": f"# b\n{code}"}, base))
    spec = make_spec(touches=("a.py", "b.py", "c.py"))
    failed = rule.evaluate(make_ctx(spec, changed=("a.py", "b.py")))
    assert failed.status is RuleStatus.FAIL
    assert failed.message == f"Declared files were not modified. {CONFIRM}"
    assert failed.findings == (
        "a.py (only blank lines or whitespace changed)",
        "c.py (not modified)",
        "b.py (only comments changed)",
    )
    spec = make_spec(touches=("b.py",))
    alone = rule.evaluate(make_ctx(spec, changed=("b.py",)))
    creeping = rule.evaluate(make_ctx(spec, changed=("b.py", "z.py")))
    assert (alone.status, alone.message) == (RuleStatus.WARN, CONFIRM)
    assert alone.findings == ("b.py (only comments changed)",)
    assert creeping.message == f"{CONFIRM} Files changed outside spec scope."
    outside = "z.py (outside the declared scope)"
    assert (creeping.status, creeping.findings) == (RuleStatus.WARN, (*alone.findings, outside))
