"""Builds the three triage questions and the agent directive from grounded findings."""

from collections.abc import Sequence

from specguard.domain.framing import CandidateFile, TriageQuestion

AGENT_INSTRUCTION = (
    "STOP. Do NOT write code yet. Present the discovered candidate seams and ask the user "
    "3 multiple-choice questions ([a]/[b]/[c]) based on these findings. Wait for the user's "
    "shorthand reply (e.g. '1a 2b 3a'), then call `init_spec` with the locked choices "
    "and ask the user to review and run `specguard approve` before you implement."
)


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


def _verification_question(test_name: str) -> TriageQuestion:
    """Q3: which deterministic command will prove the invariant."""
    return TriageQuestion(
        index=3,
        category="Verification gate",
        prompt="Which deterministic command will prove the invariant?",
        options=(
            f"A new focused test: pytest -q tests/test_{test_name}.py",
            "The full suite: pytest -q",
            "Another deterministic command: I will name it",
        ),
    )


def build_triage(candidates: Sequence[CandidateFile], slug: str) -> tuple[TriageQuestion, ...]:
    """Return the scope, failure-invariant and verification questions, in that order."""
    return (
        _scope_question(candidates),
        _invariant_question(slug.replace("-", " ")),
        _verification_question(slug.replace("-", "_")),
    )
