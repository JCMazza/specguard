"""What the gates say about an unapproved spec: the user approves, whoever reads the message."""

from pathlib import Path
from typing import cast

import pytest

from specguard.adapters.wiring import ROOT_ENV
from specguard.domain.models import Mode
from specguard.rules.spec_integrity_rule import SpecIntegrityRule
from tests.builders import make_ctx
from tests.mcp_helpers import Arguments, call

APPROVE = "`specguard approve`"
PROPOSAL: Arguments = {
    "spec_id": "cart",
    "touches": ["cart.py"],
    "intent": "Two checkouts of one cart never double-charge.",
    "check_cmd": "git --version",
}


def _approval_advice(report: dict[str, object]) -> dict[str, str]:
    """Map each gate whose message mentions approval to the sentence that mentions it."""
    results = cast("list[dict[str, object]]", report["results"])
    messages = {str(result["rule_id"]): str(result["message"]) for result in results}
    return {
        rule: next(sentence for sentence in message.split(". ") if APPROVE in sentence)
        for rule, message in messages.items()
        if APPROVE in message
    }


@pytest.mark.parametrize("mode", list(Mode))
def test_the_unapproved_message_says_the_user_approves(mode: Mode) -> None:
    """The gate names who approves, so the sentence is right for a person and for an agent."""
    result = SpecIntegrityRule().evaluate(make_ctx(mode=mode, approved=False))
    assert result.message == (
        "Spec is not approved: it was proposed by an agent or edited since approval. "
        "The user reviews it, then runs `specguard approve`."
    )


def test_no_gate_tells_an_agent_to_approve_its_own_proposal(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Over MCP, every gate that mentions approval says it is the user who runs it."""
    monkeypatch.setenv(ROOT_ENV, str(git_repo))
    assert call("init_spec", PROPOSAL)["approved"] is False
    advice = _approval_advice(call("verify_implementation"))
    assert set(advice) == {"spec-integrity", "locked-tests", "invariants"}
    assert [rule for rule, sentence in advice.items() if "user" not in sentence] == []
