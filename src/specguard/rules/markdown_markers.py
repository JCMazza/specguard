"""Markdown-aware marker detection: prose counts, quoted code does not."""

import re

from specguard.rules.slop_detectors import MARKER

# A code span opens and closes with backtick runs of equal length, so ``a ` b`` is one span.
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
# A fence is 3+ backticks or tildes. A backtick fence has no backtick after the run, which
# tells it from a paragraph that opens with an inline ```code``` span. Fences nested in
# list items or block quotes are indented or prefixed with '>', so that prefix is accepted
# everywhere: a fence line inside an indented code block is then read as a fence too, and
# if nothing closes it the lines stay prose, the strict side of the mistake.
_FENCE = re.compile(r"^[ \t>]*(`{3,}(?=[^`]*$)|~{3,})")


def _closes(line: str, fence: str) -> bool:
    """Return True if line closes fence: same character, at least as long, nothing else."""
    stripped = line.lstrip(" \t>").strip()
    return len(stripped) >= len(fence) and set(stripped) == {fence[0]}


def _prose_lines(lines: list[str]) -> list[bool]:
    """Flag each line as prose (True) or as part of a closed fenced block (False).

    A fence that is never closed is almost always a typo, so its lines stay prose
    rather than silently hiding the rest of the document from the scan.
    """
    prose = [True] * len(lines)
    opened: tuple[int, str] | None = None
    for index, line in enumerate(lines):
        if opened is None:
            match = _FENCE.match(line)
            opened = (index, match.group(1)) if match else None
        elif _closes(line, opened[1]):
            prose[opened[0] : index + 1] = [False] * (index + 1 - opened[0])
            opened = None
    return prose


def markdown_markers(source: str) -> list[str]:
    """Return TODO-style markers in Markdown prose.

    Inline code spans and closed fenced code blocks quote text rather than defer work,
    so documentation can describe the markers without tripping the gate.
    """
    lines = source.splitlines()
    return [
        f"line {number}: {line.strip()}"
        for number, (line, is_prose) in enumerate(zip(lines, _prose_lines(lines), strict=True), 1)
        if is_prose and MARKER.search(_INLINE_CODE.sub("", line))
    ]
