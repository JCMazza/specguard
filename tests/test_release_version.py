"""The version is the same wherever a release states it: project, changelog, README, docs."""

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
PAGES = [README, *(page.read_text(encoding="utf-8") for page in (ROOT / "docs").glob("*.md"))]
CHANGELOG = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def _project_version() -> str:
    """Return the version pyproject.toml declares."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    return str(project["version"])


def test_the_readme_installs_this_version() -> None:
    """The README names this version's tag, wheel and release, and no page names another's."""
    patterns = (r"\.git@v([\d.]+\d)", r"specguard-([\d.]+\d)-py3", r"releases/tag/v([\d.]+\d)")
    assert all(re.search(pattern, README) for pattern in patterns)
    named = {version for page in PAGES for p in patterns for version in re.findall(p, page)}
    assert named == {_project_version()}


def test_the_newest_changelog_entry_is_this_version() -> None:
    """The first entry carries this version, a date and a link to its release."""
    newest = re.search(r"^## \[([\d.]+)\] - \d{4}-\d{2}-\d{2}$", CHANGELOG, re.MULTILINE)
    version = _project_version()
    assert newest
    assert newest.group(1) == version
    assert re.search(rf"^\[{re.escape(version)}\]: \S+/v{re.escape(version)}$", CHANGELOG, re.M)
