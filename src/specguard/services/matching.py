"""Word matching for framing: equal words, or one word plus an inflectional ending."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Self

# A shorter word matches only itself: 'use' plus 'r' must not make every `use_*` a 'user'.
MIN_STEM_LEN = 4
ENDINGS = frozenset(
    {"s", "es", "d", "ed", "r", "er", "rs", "ers", "or", "ors", "ing", "ings", "ion", "ions", "ly"}
)


def terms_match(keyword: str, token: str) -> bool:
    """Return True for equal terms, or when one is the other plus an inflectional ending.

    The shorter term needs at least 4 letters, and its last letter may be doubled before
    the ending. So 'interrupt' matches 'interrupts', 'stream' matches 'streaming' and
    'flag' matches 'flagged', while a shared prefix alone is never enough: 'repo' does
    not match 'report', nor 'spec' the package name 'specguard'.
    """
    if keyword == token:
        return True
    stem, word = sorted((keyword, token), key=len)
    if len(stem) < MIN_STEM_LEN or not word.startswith(stem):
        return False
    tail = word[len(stem) :]
    return tail in ENDINGS or (tail[0] == stem[-1] and tail[1:] in ENDINGS)


@dataclass(frozen=True)
class KeywordIndex:
    """An idea's keywords, indexed once so each file token costs one dictionary lookup.

    Terms that match are equal or share their first 4 letters, so a token is compared
    only with the keywords filed under its own prefix. Indexing the few keywords instead
    of every file's tokens keeps matching O(tokens) per file with nothing built per file.

    Attributes:
        by_prefix: Keywords grouped by their first 4 letters (shorter keywords whole).
    """

    by_prefix: Mapping[str, tuple[str, ...]]

    @classmethod
    def of(cls, keywords: Iterable[str]) -> Self:
        """Index keywords by their matching prefix."""
        groups: dict[str, list[str]] = {}
        for keyword in keywords:
            groups.setdefault(keyword[:MIN_STEM_LEN], []).append(keyword)
        return cls(MappingProxyType({prefix: tuple(words) for prefix, words in groups.items()}))

    def hits(self, tokens: Iterable[str]) -> frozenset[str]:
        """Return the keywords that match at least one token."""
        return frozenset(
            keyword
            for token in tokens
            for keyword in self.by_prefix.get(token[:MIN_STEM_LEN], ())
            if terms_match(keyword, token)
        )
