"""Thin Typer CLI: parse arguments, call services, hand models to formatters.

Exit codes: 0 verification passed, 1 verification failed, 2 usage or spec error.
"""

import logging
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from specguard.adapters import formatters
from specguard.adapters.cli_support import (
    EXIT_FAILED,
    CliOptions,
    RootOpt,
    VerboseOpt,
    guarded,
    services_for,
)
from specguard.adapters.frame_formatter import render_frame
from specguard.adapters.logging_setup import configure_logging
from specguard.domain.models import Mode
from specguard.services.spec_draft import SpecDraft

app = typer.Typer(
    name="specguard",
    help="Spec-Driven Development referee: atomic specs and anti-slop verification gates.",
    no_args_is_help=True,
    add_completion=False,
)


@app.callback()
def main(ctx: typer.Context, root: RootOpt = Path(), verbose: VerboseOpt = False) -> None:
    """Referee coding agents against atomic spec contracts."""
    configure_logging(logging.DEBUG if verbose else logging.WARNING, rich=True)
    ctx.obj = CliOptions(root=root)


@app.command()
@guarded
def init(
    ctx: typer.Context,
    spec_id: Annotated[str, typer.Argument(help="Slug id, e.g. login-rate-limit.")],
    touch: Annotated[list[str], typer.Option("--touch", "-t", help="File the change must modify.")],
    title: Annotated[str | None, typer.Option(help="Human title (defaults to the id).")] = None,
    intent: Annotated[str | None, typer.Option(help="Behaviour or invariant to deliver.")] = None,
    check_cmd: Annotated[str, typer.Option(help="Invariant command.")] = "pytest -q",
    base: Annotated[str, typer.Option(help="Ref whose commit is the diff base.")] = "HEAD",
) -> None:
    """Create an atomic spec (<= 50 lines) pinned to a base commit, and activate it."""
    draft = SpecDraft(spec_id, touch, check_cmd, title=title, intent=intent, base=base)
    formatters.render_spec(Console(), services_for(ctx).spec.init_spec(draft))


@app.command()
@guarded
def frame(
    ctx: typer.Context,
    idea: Annotated[str, typer.Argument(help="Rough one-line task idea, in quotes.")],
    top: Annotated[int, typer.Option(min=1, max=20, help="Candidate files to show.")] = 5,
    as_json: Annotated[bool, typer.Option("--json", help="Emit the TaskFrame as JSON.")] = False,
) -> None:
    """Ground a rough idea in the codebase and print a 3-question triage to answer."""
    task_frame = services_for(ctx).framing.frame(idea, top)
    render_frame(Console(), task_frame, as_json=as_json)


@app.command()
@guarded
def use(ctx: typer.Context, spec_path: Annotated[str, typer.Argument()]) -> None:
    """Activate an existing .spec.yaml / .spec.toml file."""
    formatters.render_spec(Console(), services_for(ctx).spec.activate(spec_path))


@app.command()
@guarded
def show(ctx: typer.Context) -> None:
    """Show the active spec contract."""
    formatters.render_spec(Console(), services_for(ctx).spec.active_spec())


@app.command()
@guarded
def check(
    ctx: typer.Context,
    mode: Annotated[Mode, typer.Option("--mode", "-m")] = Mode.IMPLEMENTATION,
    as_json: Annotated[bool, typer.Option("--json", help="Emit the report as JSON.")] = False,
) -> None:
    """Run every verification gate. Exit 1 on failure, 2 on usage errors."""
    report = services_for(ctx).verifier.verify(mode)
    formatters.render_report(Console(), report, as_json=as_json)
    if not report.passed:
        raise typer.Exit(EXIT_FAILED)


@app.command()
@guarded
def assumptions(
    ctx: typer.Context,
    add: Annotated[str | None, typer.Option("--add", "-a", help="Log a new assumption.")] = None,
) -> None:
    """List assumptions for the active spec, or log one with --add first."""
    service = services_for(ctx).assumptions
    if add is not None:
        service.log(add)
    formatters.render_assumptions(Console(), service.for_active())
