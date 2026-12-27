"""The options every command shares, declared once for the top-level callback."""

from pathlib import Path
from typing import Annotated

import typer

from specguard.adapters.wiring import ROOT_ENV

ROOT_HELP = f"Project root. Defaults to ${ROOT_ENV}, then to the working directory."

RootOpt = Annotated[Path | None, typer.Option("--root", "-C", help=ROOT_HELP)]
VerboseOpt = Annotated[bool, typer.Option("--verbose", "-v", help="Debug logging to stderr.")]
