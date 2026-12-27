"""Locked files on the real CLI: whatever a matching path holds, it is pinned and compared."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import cast

import pytest

from specguard.rules.locked_test_rule import DIFFERS
from tests.cli_helpers import INTENT, run_as_person, run_cli

INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
DEFAULTS = '["*.locked.test.*", "*_locked_test.go"]'
PATTERNS = '["*.locked.test.*", "conftest.py"]'
GOLDEN, LATIN = "tests/golden.locked.test.bin", "tests/calc.locked.test.py"
HARNESS = "tests/conftest.py"
Step = Callable[[Path], None]


def _approved(root: Path) -> str:
    """Lock a binary and a Latin-1 file plus any conftest.py; return what `approve` printed."""
    assert run_cli(root, *INIT)[0] == 0
    spec = root / "specs" / "calc.spec.yaml"
    text = spec.read_text(encoding="utf-8")
    spec.write_text(text.replace(DEFAULTS, PATTERNS), encoding="utf-8")
    (root / "tests").mkdir()
    (root / GOLDEN).write_bytes(b"\x00\x01\xff")
    (root / LATIN).write_bytes(b"# caf\xe9\nassert add(1, 2) == 3\n")
    code, output = run_as_person(root, "approve", "--yes")
    assert code == 0
    return output


def _findings(root: Path) -> tuple[object, object, object]:
    """Run `check --json` and return the locked-tests status, message and findings."""
    report = json.loads(run_cli(root, "check", "--json")[1])
    results = cast("list[dict[str, object]]", report["results"])
    gate = next(result for result in results if result["rule_id"] == "locked-tests")
    return gate["status"], gate["message"], gate["findings"]


def _add_latin_harness(root: Path) -> None:
    """Add a conftest.py that is valid Python but not UTF-8, as an agent could."""
    (root / HARNESS).write_bytes(b"# -*- coding: latin-1 -*-\n# caf\xe9\nitems = []\n")


def _link_harness_out(root: Path) -> None:
    """Add a conftest.py that is a link to a file outside the project."""
    outside = root.parent / f"{root.name}-outside.py"
    outside.write_bytes(b"items = []\n")
    try:
        (root / HARNESS).symlink_to(outside)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")


def _edit_golden(root: Path) -> None:
    """Change one byte of the binary file."""
    (root / GOLDEN).write_bytes(b"\x00\x02\xff")


def _edit_latin(root: Path) -> None:
    """Weaken the Latin-1 test."""
    (root / LATIN).write_bytes(b"# caf\xe9\nassert True\n")


def _delete_golden(root: Path) -> None:
    """Remove the binary file."""
    (root / GOLDEN).unlink()


def test_files_that_are_not_utf8_text_are_locked_and_counted(git_repo: Path) -> None:
    """The panel names them and the gate counts them: no matching file is silently left out."""
    assert f"Locked files (2): {LATIN}, {GOLDEN}" in _approved(git_repo)
    assert _findings(git_repo) == ("pass", "2 locked file(s) match the approved snapshot.", [])


@pytest.mark.parametrize(
    ("step", "finding"),
    [
        (_add_latin_harness, f"added after approval: {HARNESS}"),
        (_link_harness_out, f"added after approval: {HARNESS}"),
        (_edit_golden, f"modified: {GOLDEN}"),
        (_edit_latin, f"modified: {LATIN}"),
        (_delete_golden, f"deleted: {GOLDEN}"),
    ],
    ids=["latin-1 harness", "harness linked out", "binary edit", "latin-1 edit", "binary delete"],
)
def test_no_encoding_or_link_hides_a_change_to_a_locked_file(
    git_repo: Path, step: Step, finding: str
) -> None:
    """A change fails the gate whether or not the file could ever be read as UTF-8 text."""
    _approved(git_repo)
    step(git_repo)
    assert _findings(git_repo) == ("fail", DIFFERS, [finding])
