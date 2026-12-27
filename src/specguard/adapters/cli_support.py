"""CLI plumbing kept out of cli.py: exit codes, services, human presence."""

import os
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import IO

import typer

from specguard.adapters.terminal import is_terminal
from specguard.adapters.wiring import Services, build_services, project_root
from specguard.domain.exceptions import DirtyTreeError, SpecGuardError
from specguard.domain.models import LoadedSpec
from specguard.services.spec_draft import SpecDraft

EXIT_FAILED = 1
EXIT_ERROR = 2
EXIT_DECLINED = 3
# For CI only: lets a job without a terminal record the approval its pipeline stands for.
HEADLESS_APPROVAL_ENV = "SPECGUARD_ALLOW_HEADLESS_APPROVAL"


@dataclass(frozen=True)
class CliOptions:
    """Global options parsed by the top-level callback and stored on the Typer context.

    Attributes:
        root: Project root given with -C/--root, or None for the default one.
    """

    root: Path | None = None


class HeadlessApprovalError(SpecGuardError):
    """Approval was asked for where no person can be asked."""


def human_present(stdin_is_tty: bool, env: Mapping[str, str]) -> bool:
    """Return True when an approval can be taken as a person's own decision.

    Args:
        stdin_is_tty: Whether standard input is an interactive terminal.
        env: The process environment; HEADLESS_APPROVAL_ENV set to "1" stands in for
            a terminal.
    """
    return stdin_is_tty or env.get(HEADLESS_APPROVAL_ENV) == "1"


def person_at_terminal() -> bool:
    """Apply human_present to this process's standard input and environment."""
    return human_present(is_terminal(sys.stdin, sys.platform), os.environ)


def require_person(present: bool) -> None:
    """Refuse an approval nobody is there to give.

    A person or an agent may read the message, so it tells each what to do. It does not
    name the override: an agent should ask, not set it.

    Raises:
        HeadlessApprovalError: present is False.
    """
    if not present:
        msg = (
            "Approval needs an interactive terminal, and this command has none. A person runs "
            "`specguard approve` directly in a terminal; an agent asks the user to do so."
        )
        raise HeadlessApprovalError(msg)


def confirmed(question: str, answers: IO[str] | None) -> bool:
    """Ask a yes/no question; Ctrl-C or an input that has ended is a no, not a crash.

    Args:
        question: What to ask.
        answers: This process's standard input. With none, or a closed one, nobody can
            answer: nothing is asked and the answer is no.
    """
    if answers is None or answers.closed:
        return False
    try:
        return typer.confirm(question)
    except typer.Abort:
        # The prompt left its line open.
        typer.echo()
        return False


def services_for(ctx: typer.Context) -> Services:
    """Build the wired services for the root given on the command line, or the default one."""
    return build_services(project_root(ctx.ensure_object(CliOptions).root))


def create_spec(services: Services, draft: SpecDraft, *, allow_dirty: bool) -> LoadedSpec:
    """Create the drafted spec, telling a person refused for leftovers how to keep them.

    Only the CLI has the option, so only the CLI names it: an agent on the MCP server
    gets the service's own message.
    """
    try:
        return services.spec.init_spec(draft, allow_dirty=allow_dirty)
    except DirtyTreeError as exc:
        option = "To count them as this spec's work, add --allow-dirty."
        raise DirtyTreeError(f"{exc} {option}") from exc
