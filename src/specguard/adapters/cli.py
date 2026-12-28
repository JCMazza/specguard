"""Thin Typer CLI: parse arguments, call services, hand models to formatters.

Exit codes: 0 success, 1 verification failed (or warned, under `check --strict`), 2 a usage
error or a failure the user can fix (one `error:` line on stderr), 3 approval declined.
"""

import logging
import sys
from typing import Annotated

import typer

from specguard.adapters import cli_contracts, formatters
from specguard.adapters.cli_options import (
    HELP_NAMES,
    RootOpt,
    SwitchHelpCommand,
    SwitchHelpGroup,
    VerboseOpt,
    VersionOpt,
    switch,
)
from specguard.adapters.cli_support import EXIT_FAILED, CliOptions, services_for
from specguard.adapters.consoles import shown_on_terminal, stdout_console, tolerate_unencodable
from specguard.adapters.error_boundary import guarded
from specguard.adapters.frame_formatter import render_frame
from specguard.adapters.logging_setup import configure_logging
from specguard.adapters.signals import cli_signals
from specguard.domain.models import Mode

SUMMARY = (
    "Checks a coding agent's work against a short contract that you approved before the work "
    "started."
)
MODE_HELP = (
    "In authoring mode locked tests may be edited; in implementation mode that fails. An "
    "unapproved spec fails in both: its commands are not run."
)

app = typer.Typer(
    name="specguard",
    help=SUMMARY,
    no_args_is_help=True,
    add_completion=False,
    cls=SwitchHelpGroup,
    context_settings=HELP_NAMES,
)
# Every command is registered through this, so that each lists its own --help as a switch.
command = app.command(cls=SwitchHelpCommand)


@app.callback()
def main(
    ctx: typer.Context,
    root: RootOpt = None,
    verbose: VerboseOpt = False,
    version: VersionOpt = False,
) -> None:
    """Set up what every command shares: the project root, logging and signals."""
    tolerate_unencodable(sys.stdout)
    level = logging.DEBUG if verbose else logging.WARNING
    configure_logging(level, rich=shown_on_terminal(sys.stderr))
    ctx.obj = CliOptions(root=root)
    ctx.with_resource(cli_signals())


@command
@guarded
def frame(
    ctx: typer.Context,
    idea: Annotated[str, typer.Argument(help="Rough one-line task idea, in quotes.")],
    top: Annotated[int, typer.Option(min=1, max=20, help="Candidate files to show.")] = 5,
    as_json: Annotated[bool, switch("--json", help="Emit the TaskFrame as JSON.")] = False,
) -> None:
    """Ground a rough idea in the codebase and print a 3-question triage to answer."""
    task_frame = services_for(ctx).framing.frame(idea, top)
    render_frame(stdout_console(), task_frame, as_json=as_json)


@command
@guarded
def check(
    ctx: typer.Context,
    mode: Annotated[Mode, typer.Option("--mode", "-m", help=MODE_HELP)] = Mode.IMPLEMENTATION,
    as_json: Annotated[bool, switch("--json", help="Emit the report as JSON.")] = False,
    strict: Annotated[bool, switch("--strict", help="Exit 1 on a warning too.")] = False,
) -> None:
    """Run every verification gate. Exit 1 when a gate fails, 2 on usage errors."""
    report = services_for(ctx).verifier.verify(mode, strict=strict)
    formatters.render_report(stdout_console(), report, as_json=as_json)
    if not report.passed:
        raise typer.Exit(EXIT_FAILED)


@command
@guarded
def assumptions(
    ctx: typer.Context,
    add: Annotated[str | None, typer.Option("--add", "-a", help="Log a new assumption.")] = None,
    every: Annotated[bool, switch("--all", help="List every spec's assumptions.")] = False,
) -> None:
    """List assumptions for the active spec (or --all), optionally logging one with --add."""
    service = services_for(ctx).assumptions
    if add is not None:
        service.log(add)
    logged = service.history() if every else service.for_active()
    formatters.render_assumptions(stdout_console(), logged)


# Spec lifecycle commands live in cli_contracts to keep this module small.
for _lifecycle in (
    cli_contracts.init,
    cli_contracts.use,
    cli_contracts.show,
    cli_contracts.approve,
    cli_contracts.done,
):
    command(_lifecycle)
