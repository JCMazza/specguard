"""CLI commands for the spec lifecycle. These are human-facing, so they may approve specs."""

from typing import Annotated

import typer
from rich.console import Console

from specguard.adapters import formatters
from specguard.adapters.cli_support import EXIT_FAILED, guarded, services_for
from specguard.services.spec_draft import SpecDraft

_CHECK_CMD_HELP = 'One command, run without a shell: no &&, |, > or NAME=value (use sh -c "...").'


@guarded
def init(
    ctx: typer.Context,
    spec_id: Annotated[str, typer.Argument(help="Slug id, e.g. login-rate-limit.")],
    touch: Annotated[list[str], typer.Option("--touch", "-t", help="File the change must modify.")],
    title: Annotated[str | None, typer.Option(help="Human title (defaults to the id).")] = None,
    intent: Annotated[str | None, typer.Option(help="Behaviour or invariant to deliver.")] = None,
    check_cmd: Annotated[str, typer.Option(help=_CHECK_CMD_HELP)] = "pytest -q",
    base: Annotated[str, typer.Option(help="Ref whose commit is the diff base.")] = "HEAD",
) -> None:
    """Create an atomic spec (<= 50 lines) pinned to a base commit; activate and approve it."""
    draft = SpecDraft(spec_id, touch, check_cmd, title=title, intent=intent, base=base)
    loaded = services_for(ctx).spec.init_spec(draft, approve=True)
    formatters.render_spec(Console(), loaded, approved=True)


@guarded
def use(ctx: typer.Context, spec_path: Annotated[str, typer.Argument()]) -> None:
    """Activate and approve an existing .spec.yaml / .spec.toml file."""
    loaded = services_for(ctx).spec.activate(spec_path, approve=True)
    formatters.render_spec(Console(), loaded, approved=True)


@guarded
def show(ctx: typer.Context) -> None:
    """Show the active spec contract and whether a human approved it."""
    service = services_for(ctx).spec
    loaded = service.active_spec()
    formatters.render_spec(Console(), loaded, approved=service.is_approved(loaded))


@guarded
def approve(
    ctx: typer.Context,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the confirmation.")] = False,
) -> None:
    """Review the active spec, then approve its exact text, invariant commands included."""
    service = services_for(ctx).spec
    loaded = service.active_spec()
    formatters.render_spec(Console(), loaded, approved=service.is_approved(loaded))
    if not yes and not typer.confirm("Approve this contract, including its commands?"):
        typer.echo("Not approved.")
        raise typer.Exit(EXIT_FAILED)
    service.approve(loaded)
    typer.echo(f"Approved {loaded.path} ({loaded.fingerprint[:12]}).")
