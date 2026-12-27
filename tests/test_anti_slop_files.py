"""Which declared files the anti-slop rule reads, skips and rejects before any detector runs."""

from pathlib import Path

import pytest

from specguard.domain.results import RuleResult, RuleStatus
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.limits import MAX_READ_BYTES
from tests.builders import make_ctx, make_spec
from tests.conftest import NO_SYMLINKS
from tests.fakes import FakeRepository

CLEAN = "def add(a: int, b: int) -> int:\n    return a + b\n"
STUB = "def main():\n    pass\n"
UNREADABLE = "cannot be read (binary, not UTF-8, over 2 MB or a link out of the project)"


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
    assert result.message.startswith("No slop detected in 0 declared file(s), the only ones read: ")
    partly = _check(("src/app.py", "src/new.py"), {"src/app.py": CLEAN}, changed=("src/app.py",))
    assert partly.message.startswith("No slop detected in 1 declared file(s), the only ones read: ")


def test_a_file_the_change_deletes_is_left_to_touched_files() -> None:
    """A spec may remove a file: touched-files sees the deletion and nothing is left to scan."""
    touches = ("src/gone.py", "src/app.py")
    result = _check(touches, {"src/app.py": CLEAN}, changed=touches)
    assert (result.status, result.findings) == (RuleStatus.PASS, ())
    assert result.message.startswith("No slop detected in 1 declared file(s), the only ones read: ")


def test_a_file_that_exists_but_cannot_be_read_fails_closed(tmp_path: Path) -> None:
    """Binary, undecodable and oversized declared files cannot be verified, changed or not."""
    (tmp_path / "blob.py").write_bytes(b"\x00\xff\xfe")
    (tmp_path / "latin.py").write_bytes("caf\u00e9 = 1\n".encode("latin-1"))
    (tmp_path / "huge.py").write_bytes(b"x" * (MAX_READ_BYTES + 1))
    (tmp_path / "docs").mkdir()
    touches = ("blob.py", "latin.py", "huge.py", "new.py", "docs")
    result = AntiSlopRule(FsSpecRepository(tmp_path)).evaluate(make_ctx(make_spec(touches)))
    assert result.status is RuleStatus.FAIL
    assert result.message == "3 finding(s) in declared files."
    assert result.findings == tuple(f"{name}: {UNREADABLE}" for name in touches[:3])


def test_a_declared_link_out_of_the_project_fails_closed(tmp_path: Path) -> None:
    """Code behind a link that leaves the project is never read, so it cannot pass unseen."""
    outside, root = tmp_path / "outside", tmp_path / "project"
    for folder in (outside, root):
        folder.mkdir()
        (folder / "impl.py").write_text(STUB, encoding="utf-8")
    try:
        (root / "out.py").symlink_to(outside / "impl.py")
        (root / "vendor").symlink_to(outside, target_is_directory=True)
        (root / "inner.py").symlink_to(root / "impl.py")
        (root / "dangling.py").symlink_to(outside / "missing.py")
    except OSError:  # Windows without the symlink privilege
        pytest.skip(NO_SYMLINKS)
    touches = ("out.py", "vendor/impl.py", "inner.py", "dangling.py")
    result = AntiSlopRule(FsSpecRepository(root)).evaluate(make_ctx(make_spec(touches)))
    blocked = tuple(f"{name}: {UNREADABLE}" for name in touches[:2])
    assert result.findings == (*blocked, "inner.py: line 1: stub body in main()")


@pytest.mark.parametrize(
    "touches", [("src\\app.py",), (" ./src/app.py ",), ("src\\app.py", "lib/../src/app.py")]
)
def test_declared_paths_are_normalised_and_read_once(touches: tuple[str, ...]) -> None:
    """Backslashes, padding, ./ and .. name one file, as they do for touched-files."""
    result = _check(touches, {"src/app.py": STUB}, changed=("src/app.py",))
    assert result.findings == ("src/app.py: line 1: stub body in main()",)
    clean = _check(touches, {"src/app.py": CLEAN}, changed=("src/app.py",))
    assert clean.message.startswith("No slop detected in 1 declared file(s), the only ones read: ")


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
    assert result.message.startswith("No slop detected in 3 declared file(s), the only ones read: ")


def test_one_unanalysable_file_does_not_hide_the_others() -> None:
    """A file too deeply nested to analyse is one finding; the next file is still scanned."""
    files = {"src/gen.py": "x = " + "+".join(["1"] * 5000) + "\n", "src/app.py": STUB}
    result = _check(("src/gen.py", "src/app.py"), files)
    assert len(result.findings) == 2
    assert result.findings[0].startswith("src/gen.py: too deeply nested for Python ")
    assert result.findings[1] == "src/app.py: line 1: stub body in main()"
