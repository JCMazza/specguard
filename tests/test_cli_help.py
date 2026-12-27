"""`--version`, `-h` and the help listing: every option explained, a switch shown as a switch."""

from dataclasses import dataclass
from pathlib import Path

import pytest
import typer
from typer.core import TyperGroup

import specguard
from specguard.adapters.cli import app
from specguard.adapters.cli_options import as_switch
from tests.cli_helpers import RUNNER, WIDE

COMMANDS = ["frame", "check", "assumptions", "init", "use", "show", "approve", "done"]
SWITCHES = ["--verbose", "--version", "--json", "--strict", "--all", "--allow-dirty", "--yes"]


class Listed:
    """An option as the help listing sees it: its value placeholder is all that matters."""

    def __init__(self) -> None:
        """Start with the placeholder Typer derives from the option's type."""
        self.metavar: str | None = None


def _program() -> TyperGroup:
    """Return the command tree Typer builds for a run."""
    group = typer.main.get_command(app)
    assert isinstance(group, TyperGroup)
    return group


@dataclass(frozen=True)
class Row:
    """One option or argument as a help listing shows it.

    Attributes:
        help: Its explanation.
        metavar: The value placeholder it was declared with, if any.
        on_off: Whether it is an option that takes no value.
    """

    help: str
    metavar: str | None
    on_off: bool


def _rows() -> dict[str, Row]:
    """Map '<command> <longest name>' to the row of every option and argument there is."""
    group = _program()
    found: dict[str, Row] = {}
    for command in (group, *group.commands.values()):
        context = typer.Context(command, **command.context_settings)
        for parameter in command.get_params(context):
            text, on_off = getattr(parameter, "help", None), getattr(parameter, "is_flag", False)
            name = f"{command.name} {max(parameter.opts, key=len)}"
            found[name] = Row(help=text or "", metavar=parameter.metavar, on_off=bool(on_off))
    return found


def test_version_prints_the_installed_version_before_anything_else(tmp_path: Path) -> None:
    """It needs no command and no valid root, so it answers wherever specguard is installed."""
    expected = f"specguard {specguard.__version__}\n"
    for arguments in (["--version"], ["-C", str(tmp_path / "missing"), "--version", "show"]):
        result = RUNNER.invoke(app, arguments, env=WIDE)
        assert (result.exit_code, result.stdout) == (0, expected)


@pytest.mark.parametrize("command", [[], *([name] for name in COMMANDS)])
def test_h_is_help_for_the_program_and_for_every_command(command: list[str]) -> None:
    """-h prints what --help prints, and both list -h."""
    short, long = (RUNNER.invoke(app, [*command, flag], env=WIDE) for flag in ("-h", "--help"))
    assert (short.exit_code, short.stdout) == (0, long.stdout)
    assert "-h" in short.stdout
    assert "Show this message and exit." in short.stdout


def test_every_option_and_argument_is_explained() -> None:
    """No row of any help listing is a bare name; the three that were now say what they mean."""
    rows = _rows()
    assert [name for name, row in rows.items() if not row.help.strip()] == []
    mode = rows["check --mode"].help
    assert ("locked tests may be edited" in mode, "spec fails in both" in mode) == (True, True)
    assert "repeat" in rows["init --touch"].help
    assert "path inside the project" in rows["use spec_path"].help


def test_no_switch_is_listed_as_taking_a_value() -> None:
    """Typer 0.29+ prints `<bool>` beside a switch unless its placeholder is empty."""
    switches = {name: row for name, row in _rows().items() if row.on_off}
    assert sorted({name.split()[1] for name in switches}) == sorted([*SWITCHES, "--help"])
    assert sum(name.endswith("--help") for name in switches) == len(COMMANDS) + 1
    assert [name for name, row in switches.items() if row.metavar != ""] == []
    assert RUNNER.invoke(app, ["approve", "--yes", "true"], env=WIDE).exit_code == 2


def test_the_help_option_of_a_command_without_one_stays_absent() -> None:
    """A command built with add_help_option=False has no help option to relabel."""
    listed = Listed()
    assert as_switch(lambda: listed)() is listed
    assert listed.metavar == ""
    assert as_switch(lambda: None)() is None
