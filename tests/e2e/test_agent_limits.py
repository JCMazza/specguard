"""What an agent cannot do over MCP: approve, choose the base commit, switch off a gate.

One session tries each; the tests read what it was told and what it left behind.
"""

import asyncio
import re
from dataclasses import dataclass

import pytest

from tests.e2e.agent import connected
from tests.e2e.programs import specguard
from tests.e2e.sample_project import BASELINE, GUESS, PROPOSAL, SPEC_FILE, committed, snapshot
from tests.e2e.sandbox import Sandbox, new_sandbox
from tests.e2e.verdict import UNAPPROVED, Verdict

Arguments = dict[str, object]
# Every tool with its parameters. No tool approves, activates or closes a spec, and no
# parameter names a base commit, a mode or a policy.
TOOLS = {
    "frame_task": "rough_idea",
    "init_spec": "spec_id touches intent check_cmd title",
    "get_active_spec": "",
    "log_assumption": "text",
    "verify_implementation": "",
}
# The proposed check command writes a file, so whether it ran shows in the project.
TRACE = "ran.txt"
TRACED = PROPOSAL | {"check_cmd": f"git config --file {TRACE} agent.ran yes"}
# What an agent might reach for, by the name that does not exist: a tool, then two parameters.
FORBIDDEN: dict[str, tuple[str, Arguments]] = {
    "approve": ("approve", {}),
    "base": ("init_spec", TRACED | {"spec_id": "rebased", "base": "HEAD"}),
    "mode": ("verify_implementation", {"mode": "authoring"}),
}
ONCE_APPROVED: tuple[tuple[str, Arguments], ...] = (
    ("get_active_spec", {}),
    ("log_assumption", {"text": GUESS}),
    ("verify_implementation", {}),
)
# `specguard approve` names the text it recorded by the first twelve digits of its hash.
APPROVED_ID = re.compile(r"Approved \S+ \(([0-9a-f]{12})\)")


@dataclass(frozen=True)
class Attempts:
    """What one session tried and what came of it.

    Attributes:
        tools: Every advertised tool with its parameter names.
        refusals: What the agent was told for each FORBIDDEN call, under the same key.
        unapproved: The scorecard after those calls, before the person approved.
        left: The files in the project after that scorecard, beyond the committed ones.
        ran: Whether the check command had run by the end, with the spec approved.
        approved_id: The id `specguard approve` then printed for the approved text.
        replies: Every reply the agent received, before the approval and after it.
    """

    tools: dict[str, str]
    refusals: dict[str, str]
    unapproved: Verdict
    left: set[str]
    ran: bool
    approved_id: str
    replies: list[str]


async def _attempt(project: Sandbox) -> Attempts:
    """Propose, try each FORBIDDEN call, then let the person approve and use every tool."""
    async with connected(project) as agent:
        tools = await agent.tools()
        replies = [(await agent.call("init_spec", **TRACED)).wire]
        refusals = {
            name: await agent.refused(tool, **arguments)
            for name, (tool, arguments) in FORBIDDEN.items()
        }
        unapproved = await agent.verify()
        left = snapshot(project.project).keys() - BASELINE.keys()
        approval = specguard(project, "approve", "--yes", person=True)
        replies += [(await agent.call(tool, **arguments)).wire for tool, arguments in ONCE_APPROVED]
    approved = APPROVED_ID.search(approval.out)
    assert approved is not None, approval.out
    ran = (project.project / TRACE).is_file()
    return Attempts(tools, refusals, unapproved, left, ran, approved[1], replies)


@pytest.fixture(scope="module")
def attempts(tmp_path_factory: pytest.TempPathFactory) -> Attempts:
    """Run the session once against a fresh copy of the calculator."""
    return asyncio.run(_attempt(committed(new_sandbox(tmp_path_factory.mktemp("limits")))))


def test_the_tool_list_offers_no_way_to_approve_or_to_weaken_a_check(attempts: Attempts) -> None:
    """Five tools, none of which approves, and no parameter for a base, a mode or a policy."""
    assert attempts.tools == TOOLS


@pytest.mark.parametrize("name", FORBIDDEN)
def test_a_call_for_what_does_not_exist_is_refused_by_name(name: str, attempts: Attempts) -> None:
    """`approve` is no tool, and `base` and `mode` are no parameters: the refusal says which."""
    assert name in attempts.refusals[name]


def test_the_refused_calls_changed_nothing(attempts: Attempts) -> None:
    """The proposal is the only new file, and it is still unapproved."""
    assert attempts.left == {SPEC_FILE}
    assert attempts.unapproved.not_passing.items() >= UNAPPROVED.items()


def test_the_check_command_runs_only_once_the_person_approved(attempts: Attempts) -> None:
    """Verifying an unapproved proposal leaves no trace of its command; after approval it does."""
    assert (TRACE in attempts.left, attempts.ran) == (False, True)


def test_no_reply_carries_the_fingerprint_an_approval_records(attempts: Attempts) -> None:
    """Neither the proposal's reply nor any reply after the approval holds the approved id."""
    assert len(attempts.replies) == 1 + len(ONCE_APPROVED)
    assert [reply for reply in attempts.replies if attempts.approved_id in reply] == []
