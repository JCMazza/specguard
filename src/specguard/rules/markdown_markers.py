"""Markdown-aware marker detection: prose counts, quoted code does not."""

import re

from specguard.rules.slop_detectors import MARKER

_INLINE_CODE = re.compile(r"`[^`\n]*`")
# CommonMark fence: up to 3 spaces of indent, then 3+ backticks or 3+ tildes.
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def _closes(line: str, fence: str) -> bool:
    """Return True if line closes fence: same character, at least as long, nothing else."""
    stripped = line.strip()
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
