"""Word matching for framing: equal words, or one word plus an inflectional ending."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Self

from specguard.services.stopwords import STOPWORDS

ENDINGS = frozenset(
    {"s", "es", "d", "ed", "r", "er", "rs", "ers", "or", "ors", "ing", "ings", "ion", "ions", "ly"}
)
# A three-letter word plus an ending is usually another word ('use' + 'r' is 'user', 'car'
# + 'd' is 'card', 'app' + 'ly' is 'apply'), so it keeps only the forms that are almost
# always its own: the plural and the doubled-letter forms. Shorter words match themselves.
MIN_STEM_LEN = 3
MIN_ENDING_STEM_LEN = 4
PLURAL = "s"
# The longest tail a stem can take: a doubled letter, then the longest ending.
MAX_TAIL_LEN = 1 + max(map(len, ENDINGS))


def terms_match(keyword: str, token: str) -> bool:
    """Return True for equal terms, or when one is the other plus an inflectional ending.

    The shorter term's last letter may be doubled before the ending. So 'interrupt'
    matches 'interrupts', 'stream' matches 'streaming' and 'flag' matches 'flagged', while
    a shared prefix alone is never enough: 'repo' does not match 'report', nor 'spec' the
    package name 'specguard'. A three-letter term matches only its plural and its doubled
    forms: 'key' matches 'keys' and 'run' matches 'running', but 'use' does not match 'user'.
    """
    if keyword == token:
        return True
    stem, word = sorted((keyword, token), key=len)
    if len(stem) < MIN_STEM_LEN or not word.startswith(stem):
        return False
    tail = word[len(stem) :]
    doubled = tail[0] == stem[-1] and tail[1:] in ENDINGS
    plain = tail in ENDINGS if len(stem) >= MIN_ENDING_STEM_LEN else tail == PLURAL
    return plain or doubled


def stems(word: str) -> frozenset[str]:
    """Return word and every shorter spelling it is an inflected form of."""
    cuts = range(max(MIN_STEM_LEN, len(word) - MAX_TAIL_LEN), len(word))
    return frozenset({word, *(word[:cut] for cut in cuts if terms_match(word[:cut], word))})


def same_word(first: str, second: str) -> bool:
    """Return True when the terms are forms of one word: they have a stem in common.

    'tests' and 'testing' do not match each other, yet a file's `test` matches both.
    Kept as two keywords, they would score that one word twice.
    """
    return not stems(first).isdisjoint(stems(second))


@dataclass(frozen=True)
class Keyword:
    """One word of an idea, with every inflected form the idea spells it in.

    Attributes:
        word: The form that stands for the keyword: the shortest one written.
        forms: Every written form, `word` included.
    """

    word: str
    forms: tuple[str, ...]


@dataclass(frozen=True)
class KeywordIndex:
    """An idea's keywords, indexed once so each file token costs one dictionary lookup.

    A token that matches any written form of a keyword is a hit for that keyword, so
    'scanner scans' finds `scanner.py` and still counts one word. Terms that match are
    equal or share their first 3 letters, so a token is compared only with the forms
    filed under its own prefix. Indexing the few keywords instead of every file's
    tokens keeps matching O(tokens) per file with nothing built per file.

    Attributes:
        words: The keywords, in the order of the idea.
        by_prefix: (form, keyword) pairs grouped by the form's first 3 letters.
    """

    words: tuple[str, ...]
    by_prefix: Mapping[str, tuple[tuple[str, str], ...]]

    @classmethod
    def of(cls, keywords: Iterable[Keyword]) -> Self:
        """Index every form of every keyword by its matching prefix."""
        words: list[str] = []
        groups: dict[str, list[tuple[str, str]]] = {}
        for keyword in keywords:
            words.append(keyword.word)
            for form in keyword.forms:
                groups.setdefault(form[:MIN_STEM_LEN], []).append((form, keyword.word))
        by_prefix = {prefix: tuple(pairs) for prefix, pairs in groups.items()}
        return cls(tuple(words), MappingProxyType(by_prefix))

    def hits(self, tokens: Iterable[str]) -> frozenset[str]:
        """Return the keywords that match at least one token.

        A stopword token matches nothing: `set_name` says no more about 'settings' than
        the idea's own "set" would, and that word is dropped from the idea.
        """
        return frozenset(
            word
            for token in tokens
            for form, word in self.by_prefix.get(token[:MIN_STEM_LEN], ())
            if token not in STOPWORDS and terms_match(form, token)
        )
