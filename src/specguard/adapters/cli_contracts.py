"""CLI commands for the spec lifecycle: propose, activate, review, approve and close.

`approve` is the only command that records an approval, and only with a person present.
"""

import sys
from typing import Annotated

import typer

from specguard.adapters.cli_options import switch
from specguard.adapters.cli_support import (
    EXIT_DECLINED,
    confirmed,
    create_spec,
    person_at_terminal,
    require_person,
    services_for,
)
from specguard.adapters.consoles import stdout_console
from specguard.adapters.error_boundary import guarded
from specguard.adapters.one_line import exact
from specguard.adapters.spec_panel import IN_PROGRESS, render_review
from specguard.services.check_command import CheckCommand
from specguard.services.spec_draft import SpecDraft

ALLOW_DIRTY_HELP = "Start although files have uncommitted changes; they count as this spec's work."
TOUCH_HELP = "File the change must modify; repeat the option for each file."
INTENT_HELP = "What must be true when the change is done, as behaviour you can check."
SPEC_PATH_HELP = "Spec file to activate, as a path inside the project."
CHECK_CMD_HELP = (
    'One command, run without a shell: no &&, |, > or NAME=value (use sh -c "..."). '
    "Default: the test command for the touched files' language."
)
# The agent implements; what is left to the person who approves is to start and to check it.
AFTER_APPROVAL = "Tell the agent it is approved. When it reports done, run `specguard check`."
CHOSEN = (
    "No --check-cmd given: the invariant runs `{command}` because {reason}. "
    "Edit the spec file to run another command."
)


@guarded
def init(
    ctx: typer.Context,
    spec_id: Annotated[str, typer.Argument(help="Slug id, e.g. login-rate-limit.")],
    touch: Annotated[list[str], typer.Option("--touch", "-t", help=TOUCH_HELP)],
    intent: Annotated[str, typer.Option(help=INTENT_HELP)],
    title: Annotated[str | None, typer.Option(help="Human title (defaults to the id).")] = None,
    check_cmd: Annotated[str | None, typer.Option(help=CHECK_CMD_HELP)] = None,
    base: Annotated[str, typer.Option(help="Ref whose commit is the diff base.")] = "HEAD",
    allow_dirty: Annotated[bool, switch("--allow-dirty", help=ALLOW_DIRTY_HELP)] = False,
) -> None:
    """Create an atomic spec (<= 50 lines) pinned to a base commit and activate it, unapproved."""
    services = services_for(ctx)
    chosen = services.framing.check_command(check_cmd, touch)
    command = chosen.command
    draft = SpecDraft(
        spec_id=spec_id, touches=touch, intent=intent, check_cmd=command, title=title, base=base
    )
    loaded = create_spec(services, draft, allow_dirty=allow_dirty)
    render_review(stdout_console(), services.approval.review(loaded))
    _echo_defaults(chosen, services.placement.nested_root())
    typer.echo("Review it, then run `specguard approve`.")


def _echo_defaults(chosen: CheckCommand, nested_root: str | None) -> None:
    """Say what init settled without being told: the check command and a root inside a repo."""
    if chosen.reason:
        typer.echo(CHOSEN.format(command=chosen.command, reason=exact(chosen.reason)))
    if nested_root:
        typer.echo(exact(nested_root))


@guarded
def use(ctx: typer.Context, spec_path: Annotated[str, typer.Argument(help=SPEC_PATH_HELP)]) -> None:
    """Activate an existing .spec.yaml / .spec.toml file. Approving it is `specguard approve`."""
    services, present = services_for(ctx), person_at_terminal()
    loaded = services.spec.activate(spec_path, keep_approval=present)
    render_review(stdout_console(), services.approval.review(loaded))
    if not present:
        typer.echo(
            "Activated without an interactive terminal, so no stored approval was kept. "
            "Ask the user to run `specguard approve`."
        )


@guarded
def show(ctx: typer.Context) -> None:
    """Show the active spec contract and whether a human approved it."""
    services = services_for(ctx)
    render_review(stdout_console(), services.approval.review(services.spec.active_spec()))


@guarded
def approve(
    ctx: typer.Context,
    yes: Annotated[bool, switch("--yes", "-y", help="Skip the confirmation.")] = False,
) -> None:
    """Show the whole active contract, then record your approval of that exact text."""
    services, present = services_for(ctx), person_at_terminal()
    review = services.approval.review(services.spec.active_spec())
    render_review(stdout_console(), review, approval=IN_PROGRESS[yes] if present else None)
    require_person(present)
    if not (yes or confirmed("Approve this contract, including its commands?", sys.stdin)):
        typer.echo("Not approved. Nothing was recorded.")
        raise typer.Exit(EXIT_DECLINED)
    services.approval.approve(review)
    approved = f"{exact(review.loaded.path)} ({review.loaded.fingerprint[:12]})"
    typer.echo(f"Approved {approved}. {AFTER_APPROVAL}")


@guarded
def done(ctx: typer.Context) -> None:
    """Close the active spec, so later work is not checked against a finished contract."""
    typer.echo(f"Closed {exact(services_for(ctx).spec.close())}.")
