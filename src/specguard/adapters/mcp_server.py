"""Thin FastMCP server: lets any coding agent read contracts and run verification gates.

Services are rebuilt on every call so the server always sees the current
$SPECGUARD_ROOT and the latest files on disk.
"""

import os
from collections.abc import Callable

from fastmcp import FastMCP

from specguard.adapters.logging_setup import configure_logging, level_from_name
from specguard.adapters.wiring import build_services, project_root
from specguard.domain.framing import TaskFrame
from specguard.domain.models import Assumption, Mode
from specguard.domain.results import VerificationReport
from specguard.domain.spec_status import SpecStatus
from specguard.services.spec_draft import SpecDraft

LOG_LEVEL_ENV = "SPECGUARD_LOG_LEVEL"

mcp = FastMCP(
    name="specguard",
    instructions=(
        "For a vague request, call frame_task first and follow its agent_instruction. "
        "Propose the user's answers with init_spec, then ask them to review and run "
        "`specguard approve`. Call get_active_spec before coding, log_assumption for every "
        "guess you make, and verify_implementation before declaring the task done."
    ),
)


def frame_task(rough_idea: str) -> TaskFrame:
    """Ground a rough idea in the codebase: slug, candidate files and a 3-question triage."""
    return build_services(project_root()).framing.frame(rough_idea)


def init_spec(
    spec_id: str,
    touches: list[str],
    intent: str,
    check_cmd: str,
    title: str | None = None,
) -> SpecStatus:
    """Propose a spec from triage answers: activated but NOT approved.

    Its invariant commands will not run, and verification fails, until a human reviews it
    and runs `specguard approve`. Agents can propose contracts, never ratify them, and a
    proposal always starts from the current commit: there is no way to pick an older base.
    """
    draft = SpecDraft(
        spec_id=spec_id, touches=touches, intent=intent, check_cmd=check_cmd, title=title
    )
    services = build_services(project_root())
    return services.approval.status(services.spec.init_spec(draft))


def get_active_spec() -> SpecStatus:
    """Return the active spec, its path, whether the user approved it, and the next step."""
    services = build_services(project_root())
    return services.approval.status(services.spec.active_spec())


def log_assumption(text: str) -> Assumption:
    """Record an explicit assumption made while implementing the active spec."""
    return build_services(project_root()).assumptions.log(text)


def verify_implementation() -> VerificationReport:
    """Run every specguard gate on the working tree and return the scorecard.

    Always implementation mode: an agent must not be able to switch off the locked-test
    and approval gates. Authoring mode is for humans, via the CLI.
    """
    return build_services(project_root()).verifier.verify(Mode.IMPLEMENTATION)


# Register plain typed functions (rather than decorating) so they stay directly callable
# and fully typed; FastMCP derives each tool's schema from the signature and docstring.
for _tool in (frame_task, init_spec, get_active_spec, log_assumption, verify_implementation):
    mcp.tool(_tool)


def main(run: Callable[[], None] | None = None) -> None:
    """Console entry point: serve over stdio, logging to stderr only.

    Args:
        run: Server loop to start; defaults to the stdio server (tests pass a fake).
    """
    configure_logging(level_from_name(os.environ.get(LOG_LEVEL_ENV)), rich=False)
    (run or mcp.run)()
