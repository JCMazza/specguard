"""How the CLI declares options: the ones every command shares, and switches without a value.

Typer 0.29 and later print the placeholder `<bool>` beside an on/off option in the help
listing, as if `--yes true` were valid. An empty placeholder keeps the listing honest
on every Typer release, so each switch is declared through `switch`, and the --help
option Typer adds itself is relabelled by the two command classes.
"""

import functools
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Protocol

import typer
from typer.core import TyperCommand, TyperGroup
from typer.models import OptionInfo

from specguard import __version__
from specguard.adapters.wiring import ROOT_ENV

ROOT_HELP = f"Project root. Defaults to ${ROOT_ENV}, then to the working directory."
HELP_NAMES = {"help_option_names": ["-h", "--help"]}


class _Listed(Protocol):
    """An option as a help listing shows it."""

    metavar: str | None


def switch(*names: str, help: str) -> OptionInfo:
    """Declare an on/off option, listed in help without a value placeholder."""
    return typer.Option(*names, help=help, metavar="")


def as_switch[**P, O: _Listed | None](find: Callable[P, O]) -> Callable[P, O]:
    """Wrap a lookup of a command's --help option so the option it finds is listed as a switch."""

    @functools.wraps(find)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> O:
        """Find the option and clear its placeholder; a command may have no help option."""
        option = find(*args, **kwargs)
        if option is not None:
            option.metavar = ""
        return option

    return wrapper


class SwitchHelpCommand(TyperCommand):
    """A command whose own --help is listed as a switch."""

    get_help_option = as_switch(TyperCommand.get_help_option)


class SwitchHelpGroup(TyperGroup):
    """The program, whose own --help is listed as a switch."""

    get_help_option = as_switch(TyperGroup.get_help_option)


def _show_version(wanted: bool) -> None:
    """Print the installed version and stop, before a command or a root is looked at."""
    if wanted:
        typer.echo(f"specguard {__version__}")
        raise typer.Exit


RootOpt = Annotated[Path | None, typer.Option("--root", "-C", help=ROOT_HELP)]
VerboseOpt = Annotated[bool, switch("--verbose", "-v", help="Debug logging to stderr.")]
# Its callback does the work, so the parameter that declares it is never read.
VersionOpt = Annotated[
    bool,
    typer.Option(
        "--version",
        help="Show the version and exit.",
        callback=_show_version,
        is_eager=True,
        metavar="",
    ),
]
