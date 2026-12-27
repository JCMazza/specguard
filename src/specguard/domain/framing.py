"""Task-framing models: a rough idea grounded in the codebase, ready for human triage.

specguard stays deterministic: these models carry evidence (matching files) and
question scaffolds; the host agent or human supplies the judgement.
"""

from pydantic import Field

from specguard.domain.base import FrozenModel
from specguard.domain.conventions import SLUG_PATTERN


class CandidateFile(FrozenModel):
    """A file that plausibly owns the change, with the evidence for it.

    Attributes:
        path: Posix-style project-relative path.
        score: Relevance score; higher is better (path hits outweigh symbol hits).
        matched_terms: Prompt keywords found in the path or its symbol names.
    """

    path: str = Field(min_length=1)
    score: int = Field(ge=1)
    matched_terms: tuple[str, ...] = Field(min_length=1)


class TriageQuestion(FrozenModel):
    """One multiple-choice question the user answers in shorthand (e.g. '1a').

    Attributes:
        index: 1-based question number used in the shorthand reply.
        category: What the question decides (scope, behaviour, verification).
        prompt: The question text.
        options: Answer texts, presented as [a], [b], [c], ...
    """

    index: int = Field(ge=1)
    category: str = Field(min_length=1)
    prompt: str = Field(min_length=1)
    options: tuple[str, ...] = Field(min_length=2, max_length=26)


class TaskFrame(FrozenModel):
    """A rough idea turned into a grounded, structured triage before any spec is locked.

    Attributes:
        raw_idea: The user's original words, trimmed of surrounding whitespace.
        slug: Suggested spec id derived from the keywords.
        keywords: Meaningful terms extracted from the idea, in order of appearance.
        candidates: Best-matching files, most relevant first.
        unlisted_matches: How many more files matched and are not in `candidates`.
        triage_template: The scope, behaviour and verification questions.
        agent_instruction: Directive telling an agent to stop and ask before coding.
    """

    raw_idea: str = Field(min_length=1)
    slug: str = Field(pattern=SLUG_PATTERN)
    keywords: tuple[str, ...]
    candidates: tuple[CandidateFile, ...]
    unlisted_matches: int = Field(default=0, ge=0)
    triage_template: tuple[TriageQuestion, ...]
    agent_instruction: str = Field(min_length=1)
