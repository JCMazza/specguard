"""Thin FastMCP server: lets any coding agent read contracts and run verification gates.

Services are rebuilt on every call so the server always sees the current
$SPECGUARD_ROOT and the latest files on disk.
"""

import os

from fastmcp import FastMCP

from specguard.adapters.logging_setup import configure_logging, level_from_name
from specguard.adapters.wiring import build_services, project_root
from specguard.domain.framing import TaskFrame
from specguard.domain.models import Assumption, AtomicSpec, LoadedSpec, Mode
from specguard.domain.results import VerificationReport
from specguard.services.spec_draft import SpecDraft

LOG_LEVEL_ENV = "SPECGUARD_LOG_LEVEL"

mcp = FastMCP(
    name="specguard",
    instructions=(
        "For a vague request, call frame_task first and follow its agent_instruction. "
        "Lock the user's answers with init_spec, call get_active_spec before coding, "
        "log_assumption for every guess you make, and verify_implementation before "
        "declaring the task done."
    ),
)


def frame_task(rough_idea: str) -> TaskFrame:
    """Ground a rough idea in the codebase: slug, candidate files and a 3-question triage."""
    return build_services(project_root()).framing.frame(rough_idea)


def init_spec(
    spec_id: str,
    touches: list[str],
    check_cmd: str = "pytest -q",
    title: str | None = None,
    intent: str | None = None,
    base: str = "HEAD",
) -> AtomicSpec:
    """Lock triage answers into a new atomic spec pinned to base, and activate it."""
    draft = SpecDraft(spec_id, touches, check_cmd, title=title, intent=intent, base=base)
    return build_services(project_root()).spec.init_spec(draft).spec


def get_active_spec() -> LoadedSpec:
    """Return the active atomic spec: intent, files to touch, invariants, path, line count."""
    return build_services(project_root()).spec.active_spec()


def log_assumption(text: str) -> Assumption:
    """Record an explicit assumption made while implementing the active spec."""
    return build_services(project_root()).assumptions.log(text)


def verify_implementation(mode: Mode = Mode.IMPLEMENTATION) -> VerificationReport:
    """Run every specguard gate on the working tree and return the scorecard."""
    return build_services(project_root()).verifier.verify(mode)


# Register plain typed functions (rather than decorating) so they stay directly callable
# and fully typed; FastMCP derives each tool's schema from the signature and docstring.
for _tool in (frame_task, init_spec, get_active_spec, log_assumption, verify_implementation):
    mcp.tool(_tool)


def main() -> None:
    """Console entry point: serve over stdio, logging to stderr only."""
    configure_logging(level_from_name(os.environ.get(LOG_LEVEL_ENV)), rich=False)
    mcp.run()
