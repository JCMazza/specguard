"""CLI commands for the spec lifecycle. These are human-facing, so they may approve specs."""

from typing import Annotated

import typer
from rich.console import Console

from specguard.adapters.cli_support import EXIT_FAILED, guarded, services_for
from specguard.adapters.spec_panel import render_review
from specguard.services.spec_draft import SpecDraft


@guarded
def init(
    ctx: typer.Context,
    spec_id: Annotated[str, typer.Argument(help="Slug id, e.g. login-rate-limit.")],
    touch: Annotated[list[str], typer.Option("--touch", "-t", help="File the change must modify.")],
    intent: Annotated[str, typer.Option(help="The one behaviour this change must deliver.")],
    title: Annotated[str | None, typer.Option(help="Human title (defaults to the id).")] = None,
    check_cmd: Annotated[str, typer.Option(help="Invariant command.")] = "pytest -q",
    base: Annotated[str, typer.Option(help="Ref whose commit is the diff base.")] = "HEAD",
) -> None:
    """Create an atomic spec (<= 50 lines) pinned to a base commit; activate and approve it."""
    draft = SpecDraft(
        spec_id=spec_id, touches=touch, intent=intent, check_cmd=check_cmd, title=title, base=base
    )
    services = services_for(ctx)
    loaded = services.spec.init_spec(draft, approve=True)
    render_review(Console(), services.approval.review(loaded))


@guarded
def use(ctx: typer.Context, spec_path: Annotated[str, typer.Argument()]) -> None:
    """Activate and approve an existing .spec.yaml / .spec.toml file."""
    services = services_for(ctx)
    loaded = services.spec.activate(spec_path, approve=True)
    render_review(Console(), services.approval.review(loaded))


@guarded
def show(ctx: typer.Context) -> None:
    """Show the active spec contract and whether a human approved it."""
    services = services_for(ctx)
    render_review(Console(), services.approval.review(services.spec.active_spec()))


@guarded
def approve(
    ctx: typer.Context,
    yes: Annotated[bool, typer.Option("--yes", "-y", help="Skip the confirmation.")] = False,
) -> None:
    """Review the active spec, then approve its exact text, invariant commands included."""
    services = services_for(ctx)
    loaded = services.spec.active_spec()
    render_review(Console(), services.approval.review(loaded))
    if not yes and not typer.confirm("Approve this contract, including its commands?"):
        typer.echo("Not approved.")
        raise typer.Exit(EXIT_FAILED)
    services.spec.approve(loaded)
    typer.echo(f"Approved {loaded.path} ({loaded.fingerprint[:12]}).")
