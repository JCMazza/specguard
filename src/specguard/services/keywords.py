"""Deterministic keyword extraction and slug generation for rough ideas."""

import re
import unicodedata
from collections.abc import Iterable, Sequence

from specguard.services.matching import terms_match

# Letters and digits of any script, without "_": a half-ASCII word must stay one word.
_WORD = re.compile(r"[^\W_]+")
# Splits camelCase / PascalCase / acronyms: "HTTPServerError" -> HTTP, Server, Error.
# The first branch keeps a plural acronym whole: "APIs" -> API, s (not AP, Is).
_CAMEL = re.compile(r"[A-Z]{2,}(?=s(?![a-z]))|[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
# "doesn't" -> "does", "user's" -> "user": what is left is an ordinary word or a stopword.
_CONTRACTION = re.compile(r"(?:n['\u2019]t|['\u2019](?:s|re|ve|ll|d|m))\b", re.IGNORECASE)
MIN_KEYWORD_LEN = 3
# Bounds matching cost for arbitrarily long ideas.
MAX_KEYWORDS = 12
MAX_SLUG_WORDS = 5
MAX_SLUG_LEN = 48
FALLBACK_SLUG = "task"

# English function words, contractions typed without their apostrophe, and generic dev
# words that say nothing about *where* code lives.
_STOPWORD_TEXT = """
    about above across after again against all almost along already also although always
    among and any anyone anything are around because been before being below between beyond
    both but can cannot could currently did does doing done during each either else ever every
    everyone everything everywhere few for from get gets got had has have having her here hers
    him his how however instead into its itself just let lets like make makes making many may
    maybe might more most much must need needs never new nor not nothing now off often once
    only onto other our out over per please rather really same several she should since some
    someone something still such than that the their them themselves then there these they
    this those though through too under unless until upon use used using very via want wants
    was were what when where whether which while who whose why will with within without would
    yet you your arent cant couldnt didnt doesnt dont hadnt hasnt havent isnt shouldnt wasnt
    werent wont wouldnt add adds added adding fix fixes fixed fixing bug bugs issue issues
    problem problems change changes changed changing implement implements implemented
    implementing handle handles handled handling support supports supported supporting thing
    things stuff work works worked working broken correct correctly properly
    """
STOPWORDS = frozenset(_STOPWORD_TEXT.split())


def _fold(text: str) -> str:
    """Fold accents to ASCII ('café' -> 'cafe') and blank out scripts without letter case.

    Cased letters that do not fold (ß, Cyrillic) stay, so their word is still seen as
    non-ASCII and dropped whole; ideographs become spaces, so '修复login' keeps 'login'.
    """
    if text.isascii():
        return text
    letters = (c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return "".join(c if c.isascii() or c.lower() != c.upper() else " " for c in letters)


def split_identifier(text: str) -> list[str]:
    """Split text into lowercase ASCII tokens across spaces, paths, snake_case and camelCase."""
    words = (word for word in _WORD.findall(_fold(text)) if word.isascii())
    return [part.lower() for word in words for part in _CAMEL.findall(word)]


def _merged(kept: list[str], token: str) -> list[str]:
    """Return kept plus token, or with token folded into the inflected forms it matches.

    The shortest form stays, in the earliest slot: 'test' matches every inflection of
    itself, and counting 'tests' as well would score one concept twice.
    """
    slots = [i for i, word in enumerate(kept) if terms_match(word, token)]
    if not slots:
        return [*kept, token]
    merged = [word for i, word in enumerate(kept) if i not in slots[1:]]
    merged[slots[0]] = min((token, *(kept[i] for i in slots)), key=len)
    return merged


def _distinct(tokens: Iterable[str]) -> tuple[str, ...]:
    """Return the first MAX_KEYWORDS words, one per group of inflected forms."""
    kept: list[str] = []
    for token in tokens:
        kept = _merged(kept, token)
        if len(kept) == MAX_KEYWORDS:
            break
    return tuple(kept)


def extract_keywords(raw_idea: str) -> tuple[str, ...]:
    """Return up to 12 meaningful terms in order of first appearance, one per inflected word."""
    tokens = split_identifier(_CONTRACTION.sub(" ", raw_idea))
    kept = (t for t in tokens if len(t) >= MIN_KEYWORD_LEN and not t.isdigit())
    return _distinct(t for t in kept if t not in STOPWORDS)


def slugify(keywords: Sequence[str]) -> str:
    """Join up to 5 keywords in kebab-case within 48 characters; 'task' when empty."""
    slug = ""
    for word in (k[:MAX_SLUG_LEN] for k in keywords[:MAX_SLUG_WORDS]):
        candidate = f"{slug}-{word}" if slug else word
        if len(candidate) > MAX_SLUG_LEN:
            break
        slug = candidate
    return slug or FALLBACK_SLUG
