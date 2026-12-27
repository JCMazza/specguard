"""Triage wording: the behaviour question, question 3's commands, and the agent directive."""

import pytest

from specguard.domain.framing import CandidateFile, TriageQuestion
from specguard.services.behaviour_question import behaviour_question
from specguard.services.triage import AGENT_INSTRUCTION, build_triage

OTHER = "Another deterministic command: I will name it"
ASK_FOCUSED = "A focused test: I will name the command"


def _triage(*paths: str, files: tuple[str, ...] = ()) -> tuple[TriageQuestion, ...]:
    """Build the questions for matches at the given paths, best first."""
    candidates = [CandidateFile(path=path, score=5, matched_terms=("cart",)) for path in paths]
    return build_triage("Cart totals", "cart-total", candidates, (*paths, *files))


def test_question_2_quotes_the_idea_and_asks_what_must_be_true() -> None:
    """Its answer becomes the intent, so it asks for the behaviour, an example and the edges."""
    question = behaviour_question("don't let people\n  order more than we have")
    assert question.prompt == (
        'What must be true when "don\'t let people order more than we have" is done? '
        "Give one example, and say what happens at the edges."
    )
    assert question.options == (
        "I will state it in my own words, with one example",
        "Propose one sentence with an example, and I will correct it",
        "Propose it, and refuse any invalid input with a clear error that changes nothing",
    )


def test_question_2_cuts_a_very_long_idea() -> None:
    """A pasted page does not bury the question."""
    assert '"' + "x" * 120 + '..." is done?' in behaviour_question("x" * 5000).prompt
    assert '"' + "x" * 120 + '" is done?' in behaviour_question("x" * 120).prompt


@pytest.mark.parametrize("path", ["src/cart.py", "stubs/cart.pyi", "SRC/CART.PY"])
def test_python_candidates_get_pytest(path: str) -> None:
    """A Python owner without tests gets a new pytest file named after the idea, and the suite.

    The option says that the file belongs in `touches`: with only the source locked, the
    contract's own test would be out of scope.
    """
    new_test = "tests/test_cart_total.py"
    scope, _, gate = _triage(path)
    assert scope.options[1] == f"{path} plus a new test file {new_test}"
    assert gate.options == (
        f"A focused test: pytest -q {new_test} (a new file, to lock in `touches` too)",
        "The full suite: pytest -q",
        OTHER,
    )


@pytest.mark.parametrize("test", ["tests/test_cart.py", "tests/my cart/cart_test.py"])
def test_an_existing_test_file_is_the_focused_test(test: str) -> None:
    """Questions 1 and 3 name the same file, quoted where a command line needs it."""
    scope, _, gate = _triage("src/cart.py", files=(test,))
    quoted = f"'{test}'" if " " in test else test
    assert scope.options[1] == f"src/cart.py plus its test file {test}"
    assert gate.options[0] == f"A focused test: pytest -q {quoted}"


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
    scope, _, gate = _triage(path, "tools/cart.py")
    assert scope.options[1] == f"{path} plus a new test file: I will name it"
    assert gate.options == (ASK_FOCUSED, f"The full suite: {suite}", OTHER)
    assert "pytest" not in " ".join(gate.options)


@pytest.mark.parametrize("paths", [(), ("docs/cart.md",), ("Cart.kt", "a.py"), ("Makefile",)])
def test_unknown_language_asks_for_the_projects_command(paths: tuple[str, ...]) -> None:
    """The best source match decides; when its language is unknown nothing is guessed."""
    assert _triage(*paths)[2].options == (
        ASK_FOCUSED,
        "The full suite: I will name the project's test command",
        OTHER,
    )


def test_a_page_of_documentation_does_not_hide_the_projects_test_command() -> None:
    """Behind a matching page, the source file still says how the project is tested."""
    assert _triage("docs/cart.md", "src/cart.py")[2].options[1] == "The full suite: pytest -q"


def test_agent_instruction_maps_each_answer_to_an_init_spec_argument() -> None:
    """The directive names the tool's parameters and leaves approval to the user."""
    assert AGENT_INSTRUCTION.startswith("STOP. Do NOT write code yet.")
    for part in (
        "options of each lettered [a], [b], [c] in order",
        "Name any file the list missed",
        "under question 2 the sentence you propose, with one example",
        "an answer in words is as good",
        "`init_spec(spec_id, touches, intent, check_cmd)`",
        "answer 1 gives `touches` (every file you will modify or create, tests included, also a "
        "new test file that answer 3 names)",
        "answer 2 gives `intent` (what must be true when the change is done",
        "answer 3 gives `check_cmd` (one command, no shell operators",
        "unapproved until the user runs `specguard approve` in their own terminal",
        "Never approve it yourself",
    ):
        assert part in AGENT_INSTRUCTION
    assert AGENT_INSTRUCTION.endswith("run `specguard approve` before you implement.")
