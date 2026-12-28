"""A release says the same everywhere: its version, and the sentence that introduces it."""

import re
import tomllib
from pathlib import Path

from typer.main import get_command

from specguard.adapters.cli import app

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
PAGES = [README, *(page.read_text(encoding="utf-8") for page in (ROOT / "docs").glob("*.md"))]
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def _declared(field: str) -> str:
    """Return a text field of the project table in pyproject.toml."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return str(project[field])


def test_the_readme_installs_this_version() -> None:
    """The README names this version's tag, wheel and release, and no page names another's."""
    patterns = (r"\.git@v([\d.]+\d)", r"specguard-([\d.]+\d)-py3", r"releases/tag/v([\d.]+\d)")
    assert all(re.search(pattern, README) for pattern in patterns)
    named = {version for page in PAGES for p in patterns for version in re.findall(p, page)}
    assert named == {_declared("version")}


def test_the_newest_changelog_entry_is_this_version() -> None:
    """The first entry carries this version, a date and a link to its release."""
    newest = re.search(r"^## \[([\d.]+)\] - \d{4}-\d{2}-\d{2}$", CHANGELOG, re.MULTILINE)
    version = _declared("version")
    assert newest
    assert newest.group(1) == version
    assert re.search(rf"^\[{re.escape(version)}\]: \S+/v{re.escape(version)}$", CHANGELOG, re.M)


def test_every_introduction_is_the_same_sentence() -> None:
    """The README opens with the words the package index and `specguard --help` show."""
    summary = _declared("description")
    opening = f" specguard {summary[0].lower()}{summary[1:]} "
    assert opening in " ".join(README.split())
    assert get_command(app).help == summary
