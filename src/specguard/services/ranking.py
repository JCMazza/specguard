"""Scores files against prompt keywords using their paths and symbol definitions."""

import heapq
import re
from collections.abc import Collection, Iterable, Mapping, Sequence

from specguard.domain.conventions import is_code
from specguard.domain.framing import CandidateFile
from specguard.services.keywords import split_identifier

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


def score_file(
    path: str, in_path: Collection[str], in_symbols: Collection[str], keywords: Sequence[str]
) -> CandidateFile | None:
    """Score one file from the keywords found in its path and in its symbol names.

    Returns None when nothing matched; matched terms keep the order of the idea.
    """
    score = PATH_WEIGHT * len(in_path) + SYMBOL_WEIGHT * len(in_symbols)
    if not score:
        return None
    matched = tuple(kw for kw in keywords if kw in in_path or kw in in_symbols)
    return CandidateFile(path=path, score=score, matched_terms=matched)


def read_budget(path_hits: Mapping[str, Collection[str]], limit: int) -> set[str]:
    """Pick the code files worth a symbol scan: strongest path matches first, then by path.

    Takes each path's keyword hits as already computed, so a repository too large to
    read in full is not tokenised a second time to choose what to read.
    """
    code = [p for p in path_hits if is_code(p)]
    if len(code) <= limit:
        return set(code)
    return set(heapq.nsmallest(limit, code, key=lambda p: (-len(path_hits[p]), p)))


def top_candidates(scored: Iterable[CandidateFile], limit: int) -> tuple[CandidateFile, ...]:
    """Return the best `limit` candidates: highest score first, ties broken by path.

    A heap keeps this O(n log limit) rather than sorting every scored file.
    """
    return tuple(heapq.nsmallest(limit, scored, key=lambda c: (-c.score, c.path)))
