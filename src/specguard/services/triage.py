"""Builds the three triage questions and the agent directive from grounded findings."""

import posixpath
from collections.abc import Sequence
from dataclasses import dataclass
from types import MappingProxyType

from specguard.domain.framing import CandidateFile, TriageQuestion

AGENT_INSTRUCTION = (
    "STOP. Do NOT write code yet. Show the user the candidate files and the 3 questions with "
    "their [a]/[b]/[c] options, then wait for the shorthand reply (e.g. '1a 2b 3a'). Then call "
    "`init_spec(spec_id, touches, intent, check_cmd)` with the suggested slug as `spec_id`: "
    "answer 1 gives `touches` (every file you will modify or create, tests included), "
    "answer 2 gives `intent` (one sentence saying what must hold), and "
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
        focused: Command for one test file; `{name}` is the idea's slug in snake_case.
        suite: Command for the whole test suite.
    """

    focused: str = "I will name the command"
    suite: str = "I will name the project's test command"

    def options(self, name: str) -> tuple[str, ...]:
        """Return question 3's options for an idea whose snake_case slug is name."""
        return (
            f"A focused test: {self.focused.format(name=name)}",
            f"The full suite: {self.suite}",
            "Another deterministic command: I will name it",
        )


_FAMILIES = (
    (".py .pyi", GateCommands(focused="pytest -q tests/test_{name}.py", suite="pytest -q")),
    (".js .jsx .ts .tsx", GateCommands(suite="npm test")),
    (".go", GateCommands(suite="go test ./...")),
    (".rs", GateCommands(suite="cargo test")),
)
COMMANDS = MappingProxyType(
    {suffix: commands for suffixes, commands in _FAMILIES for suffix in suffixes.split()}
)
UNKNOWN_LANGUAGE = GateCommands()


def _scope_options(candidates: Sequence[CandidateFile]) -> tuple[str, ...]:
    """Offer the evidence as choices; with no evidence, ask the human to name the seam."""
    if not candidates:
        return (
            "Create a new module: I will name it",
            "Existing files the scan missed: I will name them",
        )
    top = candidates[0].path
    wider = (
        f"All {len(candidates)} candidates: {', '.join(c.path for c in candidates)}"
        if len(candidates) > 1
        else f"{top} plus a new focused test file"
    )
    return (f"Only the top match: {top}", wider, "A different seam: I will name the files")


def _scope_question(candidates: Sequence[CandidateFile]) -> TriageQuestion:
    """Q1: which grounded files the spec should lock into `touches`."""
    prompt = (
        "Which files should be locked into `touches`?"
        if candidates
        else "No files matched the idea. Where should the change live?"
    )
    return TriageQuestion(
        index=1, category="Scope & owning seam", prompt=prompt, options=_scope_options(candidates)
    )


def _invariant_question(topic: str) -> TriageQuestion:
    """Q2: what must hold when the unhappy path or race triggers."""
    return TriageQuestion(
        index=2,
        category="Edge case / failure invariant",
        prompt=f"When the unhappy path of '{topic}' triggers, what must hold?",
        options=(
            "Fail fast: reject with a clear error and leave state unchanged",
            "Serialize: queue or lock so concurrent operations apply in a consistent order",
            "Recover: retry or roll back to the last consistent state, then report",
        ),
    )


def _verification_question(candidates: Sequence[CandidateFile], name: str) -> TriageQuestion:
    """Q3: which command will prove the invariant, in the top candidate's language."""
    suffix = posixpath.splitext(candidates[0].path)[1].lower() if candidates else ""
    return TriageQuestion(
        index=3,
        category="Verification gate",
        prompt="Which deterministic command will prove the invariant?",
        options=COMMANDS.get(suffix, UNKNOWN_LANGUAGE).options(name),
    )


def build_triage(candidates: Sequence[CandidateFile], slug: str) -> tuple[TriageQuestion, ...]:
    """Return the scope, failure-invariant and verification questions, in that order."""
    return (
        _scope_question(candidates),
        _invariant_question(slug.replace("-", " ")),
        _verification_question(candidates, slug.replace("-", "_")),
    )
