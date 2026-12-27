"""The keyword index: every written form credits its keyword once; stopwords prove nothing."""

from specguard.services.matching import Keyword, KeywordIndex, terms_match

WORDS = (
    "cart", "carts", "car", "cartography", "stream", "streaming", "str",
    "voice", "invoice", "flag", "flagged", "api", "apis",
)  # fmt: skip


def _index(*words: str) -> KeywordIndex:
    """Index each word as a keyword the idea spells in one form."""
    return KeywordIndex.of(Keyword(word, (word,)) for word in words)


def test_keyword_index_agrees_with_pairwise_matching() -> None:
    """The prefix index finds exactly the keywords that comparing every pair finds."""
    index = _index(*WORDS)
    for token in (*WORDS, "cartographer", "x", "stre", "flags", "flagging", "strs", "ap"):
        expected = {keyword for keyword in WORDS if terms_match(keyword, token)}
        assert index.hits([token]) == expected, token


def test_keyword_index_collects_hits_across_tokens() -> None:
    """Hits are the union over all tokens; unrelated tokens and no tokens give none."""
    index = _index(*WORDS)
    assert index.hits(["carts", "streams", "unrelated"]) == {"cart", "carts", "stream"}
    assert index.hits([]) == frozenset()
    assert _index("run", "logging").hits(["runners", "log"]) == {"run", "logging"}


def test_every_written_form_credits_its_keyword_once() -> None:
    """A file word that matches any form is a hit for the keyword, however many forms match."""
    index = KeywordIndex.of([Keyword("scans", ("scanner", "scans")), Keyword("path", ("path",))])
    assert index.words == ("scans", "path")
    assert index.hits(["scanner"]) == {"scans"}
    assert index.hits(["scan", "scans", "scanner", "scanners", "paths"]) == {"scans", "path"}
    assert index.hits(["scanning"]) == frozenset()


def test_a_stopword_in_a_file_matches_no_keyword() -> None:
    """`set`, `get`, `handle` and `new` say nothing about settings, getters, handlers or news."""
    index = _index("settings", "getting", "handler", "news", "uses")
    assert index.hits(["set", "get", "handle", "new", "use"]) == frozenset()
    assert index.hits(["setting", "handlers"]) == {"settings", "handler"}
