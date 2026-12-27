"""Builds the three triage questions and the agent directive from grounded findings."""

import posixpath
import shlex
from collections.abc import Sequence
from dataclasses import dataclass
from types import MappingProxyType

from specguard.domain.framing import CandidateFile, TriageQuestion
from specguard.services.behaviour_question import behaviour_question
from specguard.services.scope_question import Seam, best_source, find_seam, scope_question

AGENT_INSTRUCTION = (
    "STOP. Do NOT write code yet. Show the user the candidate files and the 3 questions, the "
    "options of each lettered [a], [b], [c] in order. Name any file the list missed, and add "
    "under question 2 the sentence you propose, with one example, so that the user can correct "
    "it in the same reply. Then wait for the shorthand reply (e.g. '1a 2b 3a'); an answer in "
    "words is as good. Then call `init_spec(spec_id, touches, intent, check_cmd)` with the "
    "suggested slug as `spec_id`: answer 1 gives `touches` (every file you will modify or "
    "create, tests included, also a new test file that answer 3 names), answer 2 gives `intent` "
    "(what must be true when the change is done, with the example and the edges), and "
    "answer 3 gives `check_cmd` (one command, no shell operators such as `&&` or `|`). "
    "The proposal stays unapproved until the user runs `specguard approve` in their own "
    "terminal. Never approve it yourself: ask the user to review the spec and "
    "run `specguard approve` before you implement."
)


@dataclass(frozen=True)
class GateCommands:
    """The test commands question 3 suggests for one language family.

    A default means no command is safe to guess: a filter such as `go test -run <name>`
    exits 0 when it matches no test, so the gate would pass before the test exists.

    Attributes:
        focused: Command that runs one test file, `{test}`; "" when none is safe.
        new_test: Path for a new test file; `{name}` is the idea's slug in snake_case.
        suite: Command for the whole test suite.
    """

    focused: str = ""
    new_test: str = ""
    suite: str = "I will name the project's test command"

    def options(self, seam: Seam) -> tuple[str, ...]:
        """Return question 3's options for a change to seam and its test file."""
        focused = "I will name the command"
        if self.focused and seam.test:
            command = self.focused.format(test=shlex.quote(seam.test))
            new = "" if seam.test_exists else " (a new file, to lock in `touches` too)"
            focused = f"{command}{new}"
        return (
            f"A focused test: {focused}",
            f"The full suite: {self.suite}",
            "Another deterministic command: I will name it",
        )


_PYTHON = GateCommands("pytest -q {test}", "tests/test_{name}.py", "pytest -q")
_FAMILIES = (
    (".py .pyi", _PYTHON),
    (".js .jsx .ts .tsx", GateCommands(suite="npm test")),
    (".go", GateCommands(suite="go test ./...")),
    (".rs", GateCommands(suite="cargo test")),
)
COMMANDS = MappingProxyType(
    {suffix: commands for suffixes, commands in _FAMILIES for suffix in suffixes.split()}
)
UNKNOWN_LANGUAGE = GateCommands()


def build_triage(
    idea: str, slug: str, candidates: Sequence[CandidateFile], files: Sequence[str]
) -> tuple[TriageQuestion, ...]:
    """Return the scope, behaviour and verification questions, in that order.

    Args:
        idea: The user's own words, quoted in question 2.
        slug: The idea's keywords in kebab-case, which name a new test file.
        candidates: The files that match the idea, best first.
        files: Every file of the project, searched for the tests of the best match.
    """
    source = best_source(candidates)
    suffix = posixpath.splitext(source)[1].lower()
    commands = COMMANDS.get(suffix, UNKNOWN_LANGUAGE)
    seam = find_seam(source, files, commands.new_test.format(name=slug.replace("-", "_")))
    return (
        scope_question(candidates, seam),
        behaviour_question(idea),
        TriageQuestion(
            index=3,
            category="Verification gate",
            prompt="Which deterministic command will prove that behaviour?",
            options=commands.options(seam),
        ),
    )
