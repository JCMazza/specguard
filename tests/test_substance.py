"""The line-level text rule: what an edit changed, in languages it knows and files it does not."""

import pytest

from specguard.rules.substance import Extent, code_lines, extent

PY = "def add(a, b):\n    return a + b\n"
RUST = "fn add(a: i32) -> i32 {\n    a + 1\n}\n"


@pytest.mark.parametrize(
    ("path", "before", "after"),
    [
        ("a.py", PY, PY + "\n\n"),
        ("a.py", PY, PY.replace(":\n", ":\n\n").replace("b\n", "b  \n")),
        ("a.py", PY, PY.rstrip("\n")),
        ("a.py", PY, PY.replace("\n", "\r\n")),
        ("lib.rs", RUST, RUST.replace("    ", "\t")),
        ("README.md", "# Title\n", "\n# Title \n"),
        ("Makefile", "all:\n\techo\n", "all:\n\n\techo\n"),
    ],
)
def test_blank_lines_line_ends_and_free_indentation_are_layout(
    path: str, before: str, after: str
) -> None:
    """Such an edit leaves every line as it was."""
    assert extent(path, before, after) is Extent.LAYOUT


@pytest.mark.parametrize(
    ("path", "before", "after"),
    [
        ("a.py", PY, f"# Adds.\n{PY}"),
        ("a.py", f"{PY}    # old\n", PY),
        ("a.py", PY, PY.replace("a + b", "a + b  # sum")),
        ("a.yaml", "a: 1\n", "a: 1  # one\n"),
        ("lib.rs", RUST, f"/// Adds one.\n{RUST}"),
        ("lib.GO", RUST, f"/*\n Adds one,\n without a star.\n*/\n{RUST}"),
        ("a.ts", RUST, f"/** one line */\n{RUST}"),
    ],
)
def test_a_comment_added_reworded_or_removed_is_named_as_that(
    path: str, before: str, after: str
) -> None:
    """Line and block comments are recognised in the languages the rule knows."""
    assert extent(path, before, after) is Extent.COMMENTS


@pytest.mark.parametrize(
    ("path", "before", "after"),
    [
        ("a.py", "if a:\n    b\nc\n", "if a:\n    b\n    c\n"),
        ("a.js", "f(a,b)\n", "f(\n  a, b\n)\n"),
        ("README.md", "aword\n", "a word\n"),
    ],
)
def test_other_whitespace_may_matter_so_it_is_set_apart(path: str, before: str, after: str) -> None:
    """Python indentation and a gap inside a line can be the fix, or just formatting."""
    assert extent(path, before, after) is Extent.SPACING


@pytest.mark.parametrize(
    ("path", "before", "after"),
    [
        ("a.py", PY, PY.replace("+", "-")),
        ("a.py", 'x = "a"\n', 'x = "a #b"\n'),
        ("a.py", 'x = "a #b"\n', 'x = "a #c"\n'),
        ("a.js", 'get("a")\n', 'get("a") // c\n'),
        ("a.js", "f(http://a)\n", "f(http://b)\n"),
        ("lib.rs", "a();\n", "*count += 1;\na();\n"),
        ("lib.rs", "/* x */ a();\n", "/* x */ b();\n"),
        ("a.c", "a();\n", "#define X\na();\n"),
        ("README.md", "Title\n", "Title\n# Usage\n"),
        ("notes.txt", "a\n", "a\n// b\n"),
    ],
)
def test_everything_else_is_work(path: str, before: str, after: str) -> None:
    """A marker that may be text, a dereference and a heading in prose are not comments."""
    assert extent(path, before, after) is Extent.WORK


def test_code_lines_leave_out_blank_lines_and_comments() -> None:
    """What stands after a block comment on its last line is code."""
    text = "/* a\n b */ x();\n\n  // c\n  y(); // d\n"
    assert code_lines("a.js", text) == ["x();", "y();"]
