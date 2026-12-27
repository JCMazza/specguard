"""Scores files against an idea's keywords and ranks the strongest candidates."""

import heapq
from collections.abc import Collection, Iterable, Mapping, Sequence

from specguard.domain.conventions import is_code
from specguard.domain.framing import CandidateFile

# A path hit names the owning module; a symbol hit only shows the concept is used there.
PATH_WEIGHT = 3
SYMBOL_WEIGHT = 2
# A candidate must reach half the best score. Every file accepted into `touches` has to
# be modified, so offering a weak match as scope costs the user more than omitting it.
FLOOR_DIVISOR = 2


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
    """Return up to `limit` candidates that score at least half the best one.

    Highest score first, ties broken by path. A heap keeps this O(n log limit) rather
    than sorting every scored file.
    """
    ranked = heapq.nsmallest(limit, scored, key=lambda c: (-c.score, c.path))
    return tuple(c for c in ranked if c.score * FLOOR_DIVISOR >= ranked[0].score)
