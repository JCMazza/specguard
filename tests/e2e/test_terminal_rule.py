"""The terminal rule itself: a person at a real terminal approves without any override.

Runs where the platform has pseudo-terminals; elsewhere the test is skipped and says why.
"""

import os

from tests.e2e.programs import specguard
from tests.e2e.sample_project import CHECK_CMD, proposed
from tests.e2e.sandbox import Sandbox
from tests.e2e.verdict import check

DECLINED = 3
QUESTION = "Approve this contract"


def test_at_a_terminal_the_person_is_asked_and_only_a_yes_approves(
    terminal: tuple[int, int], sandbox: Sandbox
) -> None:
    """The contract and its command come before the question; `n` records nothing, `y` approves."""
    keyboard, tty = terminal
    proposed(sandbox)
    os.write(keyboard, b"n\n")
    declined = specguard(sandbox, "approve", stdin=tty)
    assert declined.code == DECLINED
    assert declined.out.endswith("Not approved. Nothing was recorded.\n")
    assert check(sandbox)[1].statuses["spec-integrity"] == "fail"
    os.write(keyboard, b"y\n")
    approved = specguard(sandbox, "approve", stdin=tty)
    assert approved.code == 0
    assert 0 <= approved.out.find(f"runs: {CHECK_CMD}") < approved.out.find(QUESTION)
    assert check(sandbox)[1].statuses["spec-integrity"] == "pass"
