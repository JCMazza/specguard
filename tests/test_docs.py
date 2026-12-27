"""The documentation names what the tool really has: commands, options, tools, gates, links."""

import re
from pathlib import Path

import pytest
from typer.core import TyperGroup
from typer.main import get_command

from specguard.adapters.cli import app
from specguard.adapters.cli_support import EXIT_DECLINED, EXIT_ERROR, EXIT_FAILED
from specguard.adapters.wiring import build_services
from specguard.domain.models import Mode
from specguard.domain.policy import Policy
from specguard.infrastructure.run_marker import RUN_ID_VAR
from tests.cli_helpers import init_committed_spec
from tests.mcp_helpers import read_manual

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
REFERENCE = (ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
AGENTS = (ROOT / "docs" / "agents.md").read_text(encoding="utf-8")
PAGES = sorted([ROOT / "README.md", *(ROOT / "docs").glob("*.md")])
# Linked before it exists: the page is added together with the results it reports.
AWAITED = ROOT / "docs" / "evaluation.md"
FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.MULTILINE | re.DOTALL)
INVOKED = re.compile(
    r"^(?:\$ |- run: )?(?:uv run )?specguard (?:-C \S+ |-v )?([a-z]+)\b(.*)$", re.M
)
LINK = re.compile(r"\]\((?!https?:)([^)#\s]*)(?:#([^)\s]+))?\)")


def _cli() -> dict[str, set[str]]:
    """Return every command with the option names it accepts, the shared ones left out."""
    group = get_command(app)
    assert isinstance(group, TyperGroup)
    return {
        name: {opt for param in command.params for opt in param.opts if opt.startswith("-")}
        for name, command in group.commands.items()
    }


def _invocations(text: str) -> list[tuple[str, set[str]]]:
    """Return each specguard command a page shows as code, with the long options given to it."""
    shell = [body for language, body in FENCE.findall(text) if language != "text"]
    spans = [" ".join(span.split()) for span in re.findall(r"`([^`]+)`", FENCE.sub("", text))]
    code = "\n".join([*shell, *spans]).replace("\\\n", " ")
    return [(name, set(re.findall(r" (--[a-z-]+)", rest))) for name, rest in INVOKED.findall(code)]


def _anchors(path: Path) -> set[str]:
    """Return the anchors GitHub gives the headings of a page."""
    headings = re.findall(r"^#+ (.+)$", FENCE.sub("", path.read_text(encoding="utf-8")), re.M)
    return {re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-") for heading in headings}


def _name(path: Path) -> str:
    """Return a readable test id for a page."""
    return path.name


@pytest.mark.parametrize("page", PAGES, ids=_name)
def test_every_command_shown_exists_with_its_options(page: Path) -> None:
    """A reader can type any `specguard ...` line of the docs without a usage error."""
    known = _cli()
    shown = _invocations(page.read_text(encoding="utf-8"))
    unknown = [name for name, _ in shown if name not in known]
    bad_options = [(name, opts - known[name]) for name, opts in shown if name in known]
    assert (unknown, [entry for entry in bad_options if entry[1]]) == ([], [])


def test_the_command_table_is_complete() -> None:
    """The reference has a row for each command, and the row names each of its options."""
    for name, options in _cli().items():
        row = re.search(rf"^\| `{name}\b.*$", REFERENCE, re.MULTILINE)
        assert row, name
        assert [opt for opt in sorted(options) if opt not in row.group()] == []


def test_the_mcp_table_is_complete() -> None:
    """The page for agents lists exactly the served tools, and every parameter of each."""
    rows = dict(re.findall(r"^\| `(\w+)` \| ([^|]*)", AGENTS, re.MULTILINE))
    tools = {name: set(doc.parameters) for name, doc in read_manual().tools.items()}
    assert {name: set(re.findall(r"`(\w+)`", cell)) for name, cell in rows.items()} == tools


def test_every_gate_policy_field_and_exit_code_has_a_row(git_repo: Path) -> None:
    """The reference has each gate, policy field and exit code; the README has each gate."""
    init_committed_spec(git_repo)
    gates = [
        result.rule_id
        for result in build_services(git_repo).verifier.verify(Mode.IMPLEMENTATION).results
    ]
    codes = [str(code) for code in (0, EXIT_FAILED, EXIT_ERROR, EXIT_DECLINED)]
    names = [*gates, *Policy.model_fields, *codes]
    assert [name for name in names if f"\n| `{name}` |" not in REFERENCE] == []
    assert re.findall(r"^\| `([\w-]+)` \|", README, re.MULTILINE) == gates


def test_the_environment_variables_are_the_ones_the_code_reads() -> None:
    """The reference documents each SPECGUARD_ variable a user may set, and no unknown one.

    specguard itself sets RUN_ID_VAR, on the commands it runs, so a row for it is optional.
    """
    sources = (path.read_text(encoding="utf-8") for path in (ROOT / "src").rglob("*.py"))
    read = {name for source in sources for name in re.findall(r'"(SPECGUARD_\w+)"', source)}
    documented = set(re.findall(r"^\| `(SPECGUARD_\w+)`", REFERENCE, re.MULTILINE))
    assert documented | {RUN_ID_VAR} == read


@pytest.mark.parametrize("page", PAGES, ids=_name)
def test_relative_links_resolve(page: Path) -> None:
    """Each link inside the repository leads to a file, and to a heading that file has."""
    broken: list[str] = []
    for target, anchor in LINK.findall(page.read_text(encoding="utf-8")):
        path = (page.parent / target).resolve() if target else page
        missing = not path.exists() and path != AWAITED
        if missing or (anchor and anchor not in _anchors(path)):
            broken.append(f"{target}#{anchor}")
    assert broken == []
