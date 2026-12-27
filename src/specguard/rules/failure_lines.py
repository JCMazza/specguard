"""Which lines of a command's output tell of a failure, by the format of the tool that ran."""

import re
from collections.abc import Iterator, Sequence

# How test runners head a failure: TAP and the spec reporter (node), go test, then pytest,
# jest and vitest, and a Rust panic. A bare "error" is left out: passing tests log it too.
_NAMES_FAILURE = re.compile(
    r"^\s*(?:not ok|--- FAIL|FAIL(?:ED)?)\b|\bpanicked at\b|^test at \S+:\d+:\d+$"
)
# A compiler's error is told from a logged one by the line below it, which says where it is.
_COMPILER_ERROR = re.compile(r"^error(?:\[E\d+\])?: ")
_LOCATION = re.compile(r"^\s*--> \S")

# What node prints around a failure and never says anything about it.
_NODE_NOISE = re.compile(
    r"^(?:#|\u2139) (?:(?:suites|cancelled|skipped|todo) 0|duration_ms [\d.]+)$"
    r"|^\s+(?:duration_ms: [\d.]+|type: '\w+'|failureType: '\w+')$"
)
_DIFF_LEGEND = re.compile(r"^(\s*)\+ actual - expected\b")
_STACK_FRAME = re.compile(r"^\s*at \S")


def first_failure(lines: Sequence[str]) -> int | None:
    """Return the index of the first line that names a failure, or None."""
    following = (*lines[1:], "")
    for index, (line, below) in enumerate(zip(lines, following, strict=False)):
        if _NAMES_FAILURE.search(line):
            return index
        if _COMPILER_ERROR.match(line) and _LOCATION.match(below):
            return index
    return None


def telling(lines: Sequence[str]) -> Iterator[str]:
    """Yield lines without what node adds that explains nothing.

    That is its counters that stand at zero, its timings, and in the comparison of two
    values the lines both have in common: in a large value those would push the actual and
    the expected line out of an excerpt.
    """
    indent: str | None = None
    for line in lines:
        legend = _DIFF_LEGEND.match(line)
        if legend:
            indent = legend[1]
        elif indent is not None and line.startswith(f"{indent}  ") and not _STACK_FRAME.match(line):
            continue
        elif indent is not None and not line.startswith((f"{indent}+", f"{indent}-")):
            indent = None
        if not _NODE_NOISE.match(line):
            yield line
