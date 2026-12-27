"""`touches` entries: one stored spelling per file, and a clear refusal of anything else."""

import pytest
from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.refusals import problems
from specguard.infrastructure.spec_parser import parse_spec
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.services.spec_template import render_spec_yaml
from tests.builders import YAML_BASE, make_ctx, make_draft, make_spec
from tests.fake_runners import HEAD_SHA
from tests.fakes import FakeRepository

NO_FILE, LINES, ABSOLUTE = "it names no file", "it spans several lines", "it is absolute"
LEAVES, DIRECTORY, STATE, NUL = (
    "it leaves the project",
    "it names a directory",
    "it is inside .specguard/",
    "it contains a NUL character",
)
REFUSED = [
    ("", NO_FILE),
    ("  ", NO_FILE),
    (".", NO_FILE),
    ("./", NO_FILE),
    ("src/..", NO_FILE),
    ("a.py\nb.py", LINES),
    ("a.py\r\nApproval: approved", LINES),
    ("/home/me/proj/src/a.py", ABSOLUTE),
    ("C:\\proj\\src\\a.py", ABSOLUTE),
    ("C:/proj/src/a.py", ABSOLUTE),
    ("C:a.py", ABSOLUTE),
    ("\\\\host\\share\\a.py", ABSOLUTE),
    ("//host/share/a.py", ABSOLUTE),
    ("\\a.py", ABSOLUTE),
    ("../a.py", LEAVES),
    ("..", LEAVES),
    ("src/../../a.py", LEAVES),
    ("src/auth/", DIRECTORY),
    ("src\\auth\\", DIRECTORY),
    (".specguard/assumptions.jsonl", STATE),
    (".specguard", STATE),
    ("src/../.specguard/impl.py", STATE),
    ("src/a\x00.py", NUL),
    ("\x00", NUL),
    ("/abs\x00", NUL),
]


@pytest.mark.parametrize(
    "declared",
    [
        "src/app.py",
        "src\\app.py",
        "./src/app.py",
        " src/app.py ",
        "lib/../src/./app.py",
        "src//app.py",
    ],
)
def test_every_spelling_of_a_file_is_stored_as_git_lists_it(declared: str) -> None:
    """Windows separators, './', inner '..' and edge spaces are gone once the spec is built."""
    assert make_spec(touches=(declared, "b.py")).touches == ("src/app.py", "b.py")


@pytest.mark.parametrize(("declared", "reason"), REFUSED)
def test_an_entry_that_is_not_a_file_in_the_project_is_refused(declared: str, reason: str) -> None:
    """The error quotes the entry on one line, says what it must be, and why it is not."""
    with pytest.raises(ValidationError) as refusal:
        make_spec(touches=("ok.py", declared))
    (error,) = problems(refusal.value)
    assert error.startswith(
        f"touches.1: {declared!r} is not a project-relative file path: {reason}"
    )
    assert "\n" not in error


def test_names_that_only_resemble_a_refused_form_are_accepted() -> None:
    """Dots and state-like names are fine inside a path; only the forms above are refused."""
    names = ("..hidden.py", ".specguardrc", "src/.specguard/x.py", "a..b/c.py", ".github/ci.yml")
    assert make_spec(touches=names).touches == names


def test_init_refuses_an_absolute_path_before_anything_is_written() -> None:
    """An agent that sends an absolute path is told at once, with the field and the remedy."""
    draft = make_draft(touches=("/home/me/proj/src/a.py",))
    with pytest.raises(SpecValidationError) as refusal:
        draft.to_spec(HEAD_SHA)
    assert str(refusal.value) == (
        "Invalid spec 'x': touches.0: '/home/me/proj/src/a.py' is not a project-relative file "
        "path: it is absolute. Declare each file relative to the project root, like src/app.py."
    )


def test_a_hand_written_spec_with_a_bad_entry_fails_to_load() -> None:
    """`use` and every later command name the entry instead of failing a gate forever."""
    text = "id: demo\ntitle: T\nintent: I\ntouches: [src/auth/]\n" + YAML_BASE
    with pytest.raises(SpecValidationError, match=r"touches\.0: 'src/auth/' is not a project-"):
        parse_spec(text, ".yaml", "specs/demo.spec.yaml")


def test_init_writes_the_stored_spelling_and_every_gate_reads_it() -> None:
    """A Windows-typed entry is written with slashes, so anti-slop opens the file git lists."""
    spec = make_draft(touches=(".\\src\\app.py",)).to_spec(HEAD_SHA)
    assert '  - "src/app.py"' in render_spec_yaml(spec, 50).splitlines()
    reader = FakeRepository(files={"src/app.py": "x = 1\n"})
    assert AntiSlopRule(reader).evaluate(make_ctx(spec)).message == (
        "No slop detected in 1 declared file(s), the only ones read: "
        "looked for marker words such as TODO, "
        "stub bodies in Python."
    )
