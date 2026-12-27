"""Triage wording: question 3 follows the top candidate's language; the agent directive."""

import pytest

from specguard.domain.framing import CandidateFile
from specguard.services.triage import AGENT_INSTRUCTION, build_triage

OTHER = "Another deterministic command: I will name it"
ASK_FOCUSED = "A focused test: I will name the command"


def _gate_options(*paths: str) -> tuple[str, ...]:
    """Return question 3's options when the candidates are the given paths, best first."""
    candidates = [CandidateFile(path=path, score=5, matched_terms=("cart",)) for path in paths]
    return build_triage(candidates, "cart-total")[2].options


@pytest.mark.parametrize("path", ["src/cart.py", "stubs/cart.pyi", "SRC/CART.PY"])
def test_python_candidates_get_pytest(path: str) -> None:
    """A Python owner gets a focused pytest file named after the idea, and the whole suite."""
    assert _gate_options(path) == (
        "A focused test: pytest -q tests/test_cart_total.py",
        "The full suite: pytest -q",
        OTHER,
    )


@pytest.mark.parametrize(
    ("path", "suite"),
    [
        ("web/cart.ts", "npm test"),
        ("web/Cart.tsx", "npm test"),
        ("web/cart.js", "npm test"),
        ("web/Cart.jsx", "npm test"),
        ("cart/total.go", "go test ./..."),
        ("src/cart.rs", "cargo test"),
    ],
)
def test_other_languages_get_their_own_suite_command(path: str, suite: str) -> None:
    """No pytest outside Python; a focused test is named by the user, never guessed."""
    options = _gate_options(path, "tools/cart.py")
    assert options == (ASK_FOCUSED, f"The full suite: {suite}", OTHER)
    assert "pytest" not in " ".join(options)


@pytest.mark.parametrize(
    "paths", [(), ("docs/cart.md", "src/cart.py"), ("Cart.kt",), ("Makefile",)]
)
def test_unknown_top_candidate_asks_for_the_projects_command(paths: tuple[str, ...]) -> None:
    """Only the top candidate decides; when its language is unknown nothing is guessed."""
    assert _gate_options(*paths) == (
        ASK_FOCUSED,
        "The full suite: I will name the project's test command",
        OTHER,
    )


def test_agent_instruction_maps_each_answer_to_an_init_spec_argument() -> None:
    """The directive names the tool's parameters and leaves approval to the user."""
    assert AGENT_INSTRUCTION.startswith("STOP. Do NOT write code yet.")
    assert "`init_spec(spec_id, touches, intent, check_cmd)`" in AGENT_INSTRUCTION
    assert "answer 1 gives `touches` (every file you will modify or create, tests included)" in (
        AGENT_INSTRUCTION
    )
    assert "answer 2 gives `intent`" in AGENT_INSTRUCTION
    assert "answer 3 gives `check_cmd` (one command, no shell operators" in AGENT_INSTRUCTION
    assert "unapproved until the user runs `specguard approve` in their own terminal" in (
        AGENT_INSTRUCTION
    )
    assert "Never approve it yourself" in AGENT_INSTRUCTION
    assert AGENT_INSTRUCTION.endswith("run `specguard approve` before you implement.")
