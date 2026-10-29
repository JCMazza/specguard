"""Scores files against prompt keywords using their paths and symbol definitions."""

import heapq
import re
from collections.abc import Iterable, Sequence

from specguard.domain.conventions import is_code
from specguard.domain.framing import CandidateFile
from specguard.services.keywords import TokenIndex, split_identifier

# A path hit names the owning module; a symbol hit only shows the concept is used there.
PATH_WEIGHT = 3
SYMBOL_WEIGHT = 2
# "[^)\n]" stops at a line end: with "[^)]" an unclosed "func (" scanned to the end
# of the file from every such line, which is quadratic on hostile input.
_SYMBOL = re.compile(
    r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?(?:pub(?:\([^)\n]*\))?[ \t]+)?(?:async[ \t]+)?"
    r"(?:def|class|function|func|fn|interface|struct|enum|trait|type)[ \t]+"
    r"(?:\([^)\n]*\)[ \t]*)?([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)


def symbol_tokens(source: str) -> set[str]:
    """Return tokens from names of functions, classes and types defined in source."""
    return {token for name in _SYMBOL.findall(source) for token in split_identifier(name)}


def _hits(keywords: Sequence[str], tokens: Iterable[str]) -> set[str]:
    """Return the keywords that match at least one token."""
    index = TokenIndex.of(tokens)
    return {kw for kw in keywords if index.matches(kw)}


def score_file(path: str, source: str | None, keywords: Sequence[str]) -> CandidateFile | None:
    """Score one file from its path and, when given, its source; None when nothing matches."""
    in_path = _hits(keywords, split_identifier(path))
    in_symbols = _hits(keywords, symbol_tokens(source)) if source is not None else set[str]()
    score = PATH_WEIGHT * len(in_path) + SYMBOL_WEIGHT * len(in_symbols)
    if not score:
        return None
    matched = tuple(kw for kw in keywords if kw in in_path | in_symbols)
    return CandidateFile(path=path, score=score, matched_terms=matched)


def path_hits(path: str, keywords: Sequence[str]) -> int:
    """Return how many keywords match the path's own words."""
    return len(_hits(keywords, split_identifier(path)))


def read_budget(paths: Sequence[str], keywords: Sequence[str], limit: int) -> set[str]:
    """Pick the code files worth a symbol scan: strongest path matches first, then by path.

    Bounds I/O on huge repositories without the old alphabetical cut-off, which hid
    every file sorting after the first few thousand.
    """
    code = [p for p in paths if is_code(p)]
    if len(code) <= limit:
        return set(code)
    return set(heapq.nsmallest(limit, code, key=lambda p: (-path_hits(p, keywords), p)))


def top_candidates(scored: Iterable[CandidateFile], limit: int) -> tuple[CandidateFile, ...]:
    """Return the best `limit` candidates: highest score first, ties broken by path.

    A heap keeps this O(n log limit) rather than sorting every scored file.
    """
    return tuple(heapq.nsmallest(limit, scored, key=lambda c: (-c.score, c.path)))
