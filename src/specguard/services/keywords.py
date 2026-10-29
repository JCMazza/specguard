"""Deterministic keyword extraction, token matching and slug generation for rough ideas."""

import re
from collections.abc import Sequence

_WORD = re.compile(r"[A-Za-z0-9]+")
# Splits camelCase / PascalCase / acronyms: "HTTPServerError" -> HTTP, Server, Error.
_CAMEL = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
MIN_KEYWORD_LEN = 3
MIN_STEM_LEN = 4
# Bounds matching cost (O(keywords x tokens) per file) for arbitrarily long ideas.
MAX_KEYWORDS = 12
MAX_SLUG_WORDS = 5
MAX_SLUG_LEN = 48
FALLBACK_SLUG = "task"

# English function words plus generic dev verbs that say nothing about *where* code lives.
_STOPWORD_TEXT = """
    about after again all also and any are because been before being but can could did
    does doing done during each either else every for from get gets got had has have having
    how into its just let lets like make makes making may might more most must need needs new
    not now off once only other our out over please same should some such than that the their
    them then there these they this those through too under until use used using very via want
    wants was were what when where which while who why will with within without would yet you
    your add adds added fix fixes fixed fixing bug bugs issue issues problem problems change
    changes changed implement implements implemented handle handles handling support supports
    thing things stuff work works working broken correct correctly properly
    """
STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def split_identifier(text: str) -> list[str]:
    """Split text into lowercase tokens across spaces, paths, snake_case and camelCase."""
    return [part.lower() for word in _WORD.findall(text) for part in _CAMEL.findall(word)]


def extract_keywords(raw_idea: str) -> tuple[str, ...]:
    """Return up to 12 meaningful, de-duplicated terms in order of first appearance."""
    tokens = split_identifier(raw_idea)
    kept = (t for t in tokens if len(t) >= MIN_KEYWORD_LEN and not t.isdigit())
    return tuple(dict.fromkeys(t for t in kept if t not in STOPWORDS))[:MAX_KEYWORDS]


def terms_match(keyword: str, token: str) -> bool:
    """Return True for equal terms, or a shared stem of at least 4 characters.

    The stem rule lets 'interrupt' match 'interrupts' and 'stream' match 'streaming'
    without a stemming dependency, while 'cart' never matches 'car'.
    """
    if keyword == token:
        return True
    shorter = min(len(keyword), len(token))
    return shorter >= MIN_STEM_LEN and (token.startswith(keyword) or keyword.startswith(token))


def slugify(keywords: Sequence[str]) -> str:
    """Join up to 5 keywords in kebab-case within 48 characters; 'task' when empty."""
    slug = ""
    for word in (k[:MAX_SLUG_LEN] for k in keywords[:MAX_SLUG_WORDS]):
        candidate = f"{slug}-{word}" if slug else word
        if len(candidate) > MAX_SLUG_LEN:
            break
        slug = candidate
    return slug or FALLBACK_SLUG
