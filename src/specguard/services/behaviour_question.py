"""Question 2: what the change must do, asked in the user's own words."""

from specguard.domain.framing import TriageQuestion

# An idea is quoted whole up to this length: one long line of a question.
MAX_QUOTED_CHARS = 120


def behaviour_question(idea: str) -> TriageQuestion:
    """Q2: what must be true when the idea is done. Its answer becomes the spec's intent."""
    quoted = " ".join(idea.split())
    if len(quoted) > MAX_QUOTED_CHARS:
        quoted = f"{quoted[:MAX_QUOTED_CHARS].rstrip()}..."
    return TriageQuestion(
        index=2,
        category="Wanted behaviour",
        prompt=(
            f'What must be true when "{quoted}" is done? Give one example, and say what '
            "happens at the edges."
        ),
        options=(
            "I will state it in my own words, with one example",
            "Propose one sentence with an example, and I will correct it",
            "Propose it, and refuse any invalid input with a clear error that changes nothing",
        ),
    )
