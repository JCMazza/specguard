"""Thin FastMCP server: lets any coding agent read contracts and run verification gates.

Services are rebuilt on every call so the server always sees the current
$SPECGUARD_ROOT and the latest files on disk.
"""

import functools
import os
from collections.abc import Callable

import fastmcp
from fastmcp import FastMCP

from specguard import __version__
from specguard.adapters import mcp_manual as manual
from specguard.adapters.logging_setup import configure_logging, level_from_name
from specguard.adapters.mcp_support import guarded
from specguard.adapters.signals import server_signals
from specguard.adapters.wiring import build_services, project_root
from specguard.domain.framing import TaskFrame
from specguard.domain.models import Mode
from specguard.domain.report import VerificationReport
from specguard.domain.spec_status import AssumptionReceipt, SpecStatus
from specguard.services.spec_draft import SpecDraft

LOG_LEVEL_ENV = "SPECGUARD_LOG_LEVEL"

# Without a version FastMCP reports its own, and a client would log the wrong product.
mcp = FastMCP(name="specguard", version=__version__, instructions=manual.INSTRUCTIONS)


def frame_task(rough_idea: manual.RoughIdea) -> TaskFrame:
    """Start every task here: ground the user's request in the codebase before coding.

    Returns a suggested spec id (`slug`), the files that match its words best, how many more
    matched (`unlisted_matches`) and three triage questions. Follow `agent_instruction`: show
    the questions, wait for the user's answers, then call init_spec. A guess you make before
    a spec exists cannot be logged: put it in your message to the user.
    """
    return build_services(project_root()).framing.frame(rough_idea)


def init_spec(
    spec_id: manual.SpecId,
    touches: manual.Touches,
    intent: manual.Intent,
    check_cmd: manual.CheckCmd,
    title: manual.Title = None,
) -> SpecStatus:
    """Propose this task's contract from the user's triage answers.

    Answer 1 goes to `touches`, answer 2 goes to `intent`, answer 3 goes to `check_cmd`.
    The proposal starts from the current commit and is unapproved until the user approves
    it: its command will not run and verification fails. Follow the returned `next_step`:
    ask the user to review the file and run `specguard approve` in their own terminal.
    Never run `specguard approve` yourself, and write no code until the spec is approved.
    A refusal that names uncommitted changes is for the user: relay it and let them decide
    whether to commit or stash those files; do neither yourself.
    """
    draft = SpecDraft(
        spec_id=spec_id, touches=touches, intent=intent, check_cmd=check_cmd, title=title
    )
    services = build_services(project_root())
    return services.approval.status(services.spec.init_spec(draft))


def get_active_spec() -> SpecStatus:
    """Return the active contract, its file, whether the user approved it, and your next step.

    Call it before you write code. Only an approved spec may be implemented, and any edit
    to the spec file makes it unapproved again until the user approves the new text.
    `assumptions` lists the guesses logged against this spec so far; no need to read the log file.
    """
    services = build_services(project_root())
    return services.approval.status(services.spec.active_spec())


def log_assumption(text: manual.AssumptionText) -> AssumptionReceipt:
    """Record one guess you made, before the approval or after it, so the user can review it.

    It works only after init_spec, and an unapproved spec will do: the user sees its guesses when
    they approve. A guess made earlier belongs in your message to the user. The answer is the
    stored record and `logged_for_spec`, how many guesses this spec has now. A refusal that names a
    corrupt log line is for the user: relay it, and neither retry nor edit the log yourself.
    """
    return build_services(project_root()).assumptions.log(text)


def verify_implementation() -> VerificationReport:
    """Run every gate on the working tree against the active spec; return the scorecard.

    Call it before you say the task is done. `results` has one entry per gate, `passed` is false
    when any gate failed, `warnings` counts the gates that warned. Relay every warning and every
    failure to the user as written, and `not_judged` on a pass: the user decides what they mean.
    No gate can be switched off here; only humans edit locked tests, via the CLI.
    `assumptions` lists the guesses logged against this spec; no gate reads them.
    """
    return build_services(project_root()).verifier.verify(Mode.IMPLEMENTATION)


# Register plain typed functions (rather than decorating) so they stay directly callable
# and fully typed; FastMCP derives each tool's schema from the signature and docstring,
# which the error boundary preserves.
for _tool in (frame_task, init_spec, get_active_spec, log_assumption, verify_implementation):
    mcp.tool(guarded(_tool))


def main(run: Callable[[], None] | None = None) -> None:
    """Console entry point: serve over stdio, logging to stderr only.

    FastMCP's start-up banner and update check are off: they put an advert into the user's
    MCP log, ask PyPI for the latest FastMCP and cache the answer in the user's home.

    Args:
        run: Server loop to start; defaults to the stdio server (tests pass a fake).
    """
    configure_logging(level_from_name(os.environ.get(LOG_LEVEL_ENV)), rich=False)
    fastmcp.settings.check_for_updates = "off"
    with server_signals():
        (run or functools.partial(mcp.run, show_banner=False))()
