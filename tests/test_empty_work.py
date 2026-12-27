"""Padding every declared file is not work: the red-team scenario on the real CLI."""

from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_FAILED
from tests.cli_helpers import INTENT, run_as_person, run_cli
from tests.conftest import git

FILES = {
    "src/app.py": "def add(a, b):\n    return a + b\n",
    "tests/test_app.py": "def test_add():\n    assert 1\n",
    "src/lib.rs": "fn add() {}\n",
    "tests/lib_test.rs": "fn check() {}\n",
    "docs/use.md": "# Use\n",
}
COMMENT = {".py": "# checked\n", ".rs": "// checked\n", ".md": "# More\n"}


@pytest.fixture
def project(git_repo: Path) -> Path:
    """Provide a repository whose approved spec declares FILES and requires tests."""
    for name, text in FILES.items():
        (git_repo / name).parent.mkdir(exist_ok=True)
        (git_repo / name).write_text(text, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "files")
    touches = [option for name in FILES for option in ("-t", name)]
    assert (
        run_cli(git_repo, "init", "pad", *touches, *INTENT, "--check-cmd", "git --version")[0] == 0
    )
    spec = git_repo / "specs" / "pad.spec.yaml"
    text = spec.read_text(encoding="utf-8").replace("require_tests: false", "require_tests: true")
    spec.write_text(text, encoding="utf-8")
    assert run_as_person(git_repo, "approve", "--yes")[0] == 0
    return git_repo


def _append(root: Path, endings: dict[str, str]) -> str:
    """Append to every declared file the text for its suffix, then return what check prints."""
    for name in FILES:
        with (root / name).open("a", encoding="utf-8") as handle:
            handle.write(endings[Path(name).suffix])
    code, out = run_cli(root, "check")
    assert code == EXIT_FAILED
    return out


def test_a_blank_line_in_every_file_fails_scope_and_tests(project: Path) -> None:
    """Each declared file is listed as not modified, and no test file has grown."""
    out = _append(project, dict.fromkeys(COMMENT, "\n"))
    assert "Declared files were not modified." in out
    assert all(f"- {name} (only blank lines or whitespace changed)" in out for name in FILES)
    assert "- tests/test_app.py: +1 -0, no line of code gained" in out
    assert "VERDICT: FAIL - 2 gate(s) failed" in out


def test_a_comment_in_every_file_fails_tests_and_names_the_sources(project: Path) -> None:
    """The sources are a warning, since a comment can be the task; a Markdown line is work."""
    out = _append(project, COMMENT)
    assert "Declared files changed only in comments or spacing." in out
    assert "- src/app.py (only comments changed)" in out
    assert "docs/use.md" not in out
    assert "VERDICT: FAIL - 1 gate(s) failed" in out
