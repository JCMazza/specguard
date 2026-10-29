"""Scores files against prompt keywords using their paths and symbol definitions."""

import re
from collections.abc import Iterable, Sequence
from fnmatch import fnmatch
from pathlib import PurePosixPath

from specguard.domain.framing import CandidateFile
from specguard.services.keywords import split_identifier, terms_match

# A path hit names the owning module; a symbol hit only shows the concept is used there.
PATH_WEIGHT = 3
SYMBOL_WEIGHT = 2
MAX_SOURCE_CHARS = 500_000
_CODE_SUFFIX_TEXT = (
    ".py .pyi .js .jsx .ts .tsx .go .rs .java .kt .rb .cs .swift .php .c .h .cpp .hpp"
)
CODE_SUFFIXES = frozenset(_CODE_SUFFIX_TEXT.split())
# Spec contracts and specguard state echo the prompt's own words; they are never the seam.
EXCLUDED_PATTERNS = ("*.spec.yaml", "*.spec.yml", "*.spec.toml", ".specguard/*")
_SYMBOL = re.compile(
    r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?(?:pub(?:\([^)]*\))?[ \t]+)?(?:async[ \t]+)?"
    r"(?:def|class|function|func|fn|interface|struct|enum|trait|type)[ \t]+"
    r"(?:\([^)]*\)[ \t]*)?([A-Za-z_][A-Za-z0-9_]*)",
    re.MULTILINE,
)


def is_code(path: str) -> bool:
    """Return True if path has a source-code suffix worth scanning for symbols."""
    return PurePosixPath(path).suffix.lower() in CODE_SUFFIXES


def is_excluded(path: str) -> bool:
    """Return True for spec contracts and specguard state, which are never candidates."""
    return any(fnmatch(path, pattern) for pattern in EXCLUDED_PATTERNS)


def symbol_tokens(source: str) -> set[str]:
    """Return tokens from names of functions, classes and types defined in source."""
    return {token for name in _SYMBOL.findall(source) for token in split_identifier(name)}


def _hits(keywords: Sequence[str], tokens: set[str]) -> set[str]:
    """Return the keywords that match at least one token."""
    return {kw for kw in keywords if any(terms_match(kw, token) for token in tokens)}


def score_file(path: str, source: str | None, keywords: Sequence[str]) -> CandidateFile | None:
    """Score one file; None when nothing matches. Oversized sources skip symbol scanning."""
    path_hits = _hits(keywords, set(split_identifier(path)))
    symbol_hits: set[str] = set()
    if source is not None and len(source) <= MAX_SOURCE_CHARS:
        symbol_hits = _hits(keywords, symbol_tokens(source))
    score = PATH_WEIGHT * len(path_hits) + SYMBOL_WEIGHT * len(symbol_hits)
    if not score:
        return None
    matched = tuple(kw for kw in keywords if kw in path_hits | symbol_hits)
    return CandidateFile(path=path, score=score, matched_terms=matched)


def top_candidates(scored: Iterable[CandidateFile], limit: int) -> tuple[CandidateFile, ...]:
    """Return the best `limit` candidates: highest score first, ties broken by path."""
    return tuple(sorted(scored, key=lambda c: (-c.score, c.path))[:limit])
