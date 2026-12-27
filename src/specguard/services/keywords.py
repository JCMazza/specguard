"""Deterministic keyword extraction for rough ideas, and word splitting for identifiers."""

import re
import unicodedata
from collections.abc import Iterable

from specguard.services.matching import Keyword, same_word
from specguard.services.stopwords import STOPWORDS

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


def _joined(kept: list[Keyword], token: str) -> list[Keyword]:
    """Return kept plus token: as a keyword of its own, or as one more form of its word.

    A token can be a form of two keywords at once ('repeated' links 'repeatedly' and
    'repeat'); they become one, in the earlier slot. Comparing with the keyword's own
    word, not with each of its forms, keeps the cost per token fixed.
    """
    slots = [i for i, keyword in enumerate(kept) if same_word(keyword.word, token)]
    if not slots:
        return [*kept, Keyword(token, (token,))]
    forms = (*(form for i in slots for form in kept[i].forms), token)
    joined = [keyword for i, keyword in enumerate(kept) if i not in slots[1:]]
    joined[slots[0]] = Keyword(min(forms, key=len), forms)
    return joined


def _grouped(tokens: Iterable[str]) -> tuple[Keyword, ...]:
    """Return the first MAX_KEYWORDS words, each with the forms the tokens spell it in."""
    kept: list[Keyword] = []
    for token in dict.fromkeys(tokens):
        kept = _joined(kept, token)
        if len(kept) == MAX_KEYWORDS:
            break
    return tuple(kept)


def extract_keywords(raw_idea: str) -> tuple[Keyword, ...]:
    """Return up to 12 meaningful words in order of first appearance.

    Inflected forms of one word ('tests', 'testing') are one keyword, named by the
    shortest form and remembering the others, so the word is matched in any spelling
    the idea uses and still counted once.
    """
    tokens = split_identifier(_CONTRACTION.sub(" ", raw_idea))
    kept = (t for t in tokens if len(t) >= MIN_KEYWORD_LEN and not t.isdigit())
    return _grouped(t for t in kept if t not in STOPWORDS)
