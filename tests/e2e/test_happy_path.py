"""The documented journey: an agent proposes over MCP, the person approves at the CLI.

One agent session spans the whole task, as an MCP server stays up while the person works
in their own terminal.
"""

import asyncio

from tests.e2e.agent import SERVER_LOG, Agent, connected
from tests.e2e.programs import specguard
from tests.e2e.sample_project import CHECK_CMD, GUESS, PROPOSAL, SPEC_FILE, SPEC_ID, WORK, write
from tests.e2e.sandbox import Sandbox
from tests.e2e.verdict import FAILED, GATES, PASSED, UNAPPROVED, check

# A proposal nobody implemented yet: beyond what being unapproved costs, the declared
# files are untouched, and that no test grew is only a warning.
PROPOSED = UNAPPROVED | {"touched-files": "fail", "tests-added": "warn"}
NO_ACTIVE_SPEC = "No active spec"
NOT_JUDGED = "No gate judges whether the change does what the intent says: review the diff."


async def _propose(agent: Agent, project: Sandbox) -> None:
    """The agent frames the idea and proposes a contract; unapproved, it fails unrun."""
    framed = await agent.call("frame_task", rough_idea="add a subtract function to calc")
    assert '"path": "calc.py"' in framed.wire
    proposal = await agent.propose(**PROPOSAL)
    assert (proposal.path, proposal.approved) == (SPEC_FILE, False)
    assert "the user" in proposal.next_step
    verdict = await agent.verify()
    assert (verdict.passed, verdict.not_passing) == (False, PROPOSED)
    # Run now, the command would exit 0: the calculator's own test is green.
    assert "not run" in verdict.gate("invariants").message
    assert check(project) == (FAILED, verdict)


def _approve(project: Sandbox) -> None:
    """The person is shown the contract, command included, and approves that text."""
    approval = specguard(project, "approve", "--yes", person=True)
    shown, recorded = approval.out.find(f"runs: {CHECK_CMD}"), approval.out.find("Approved ")
    assert approval.code == 0
    assert 0 <= shown < recorded


async def _deliver(agent: Agent, project: Sandbox) -> None:
    """The agent sees the approval, implements, logs a guess and passes every gate."""
    assert (await agent.status()).approved
    write(project, WORK)
    logged = await agent.call("log_assumption", text=GUESS)
    assert logged.payload["logged_for_spec"] == 1
    verdict = await agent.verify()
    assert (verdict.passed, verdict.warnings) == (True, 0)
    assert list(verdict.statuses.items()) == [(gate, "pass") for gate in GATES]
    assert [(guess.spec_id, guess.text) for guess in verdict.assumptions] == [(SPEC_ID, GUESS)]
    assert check(project) == (PASSED, verdict)


async def _close(agent: Agent, project: Sandbox) -> None:
    """The person reads the verdict and closes the spec; nothing is active afterwards."""
    scorecard = specguard(project, "check")
    assert (scorecard.code, scorecard.out.splitlines()[-2:]) == (
        PASSED,
        ["VERDICT: PASS - all 8 gates passed", NOT_JUDGED],
    )
    closed = specguard(project, "done")
    assert (closed.code, closed.out) == (0, f"Closed {SPEC_ID}.\n")
    later = specguard(project, "check", "--json")
    assert (later.code, later.out, NO_ACTIVE_SPEC in later.err) == (2, "", True)
    assert (await agent.refused("verify_implementation")).startswith(NO_ACTIVE_SPEC)


async def _journey(project: Sandbox) -> None:
    """Play the task from the first idea to the closed spec in one agent session."""
    async with connected(project) as agent:
        await _propose(agent, project)
        _approve(project)
        await _deliver(agent, project)
        await _close(agent, project)


def test_an_agent_proposes_the_person_approves_and_the_task_passes(project: Sandbox) -> None:
    """Frame, propose, approve, implement, log, verify: PASS; `done` closes the spec.

    The server logged the one refusal to standard error, as a plain line, and the
    protocol on standard output carried every answer.
    """
    asyncio.run(_journey(project))
    log = (project.root / SERVER_LOG).read_text(encoding="utf-8", errors="replace")
    assert f"verify_implementation refused: {NO_ACTIVE_SPEC}" in log
    assert "Traceback" not in log
