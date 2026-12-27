"""Word matching: inflectional endings match, bare prefixes do not."""

import pytest

from specguard.services.matching import ENDINGS, KeywordIndex, terms_match


@pytest.mark.parametrize(
    ("keyword", "token"),
    [
        ("cart", "cart"),
        ("api", "api"),
        ("interrupt", "interrupts"),
        ("streaming", "stream"),
        ("class", "classes"),
        ("rename", "renamed"),
        ("frame", "framer"),
        ("parse", "parsers"),
        ("edit", "editors"),
        ("connect", "connections"),
        ("quick", "quickly"),
        ("flag", "flagged"),
        ("scan", "scanners"),
        ("format", "formatting"),
    ],
)
def test_terms_match_equal_words_and_inflections(keyword: str, token: str) -> None:
    """A word matches itself and its inflected forms, whichever side is the keyword."""
    assert terms_match(keyword, token)
    assert terms_match(token, keyword)


def test_every_listed_ending_matches() -> None:
    """Each ending in the table turns a stem into a matching word."""
    assert all(terms_match("link", f"link{ending}") for ending in ENDINGS)
    assert len(ENDINGS) == 15


@pytest.mark.parametrize(
    ("keyword", "token"),
    [
        ("report", "repo"),
        ("spec", "specguard"),
        ("model", "mode"),
        ("readme", "read"),
        ("repository", "repo"),
        ("cart", "car"),
        ("user", "use"),
        ("apis", "api"),
        ("planet", "plan"),
        ("voice", "invoice"),
        ("parsing", "parser"),
    ],
)
def test_terms_do_not_match_on_a_shared_prefix_alone(keyword: str, token: str) -> None:
    """Prefixes, abbreviations, stems under 4 letters and sibling inflections do not match."""
    assert not terms_match(keyword, token)
    assert not terms_match(token, keyword)


WORDS = (
    "cart", "carts", "car", "cartography", "stream", "streaming", "str",
    "voice", "invoice", "flag", "flagged", "api", "apis",
)  # fmt: skip


def test_keyword_index_agrees_with_pairwise_matching() -> None:
    """The prefix index finds exactly the keywords that comparing every pair finds."""
    index = KeywordIndex.of(WORDS)
    for token in (*WORDS, "cartographer", "x", "stre", "flags", "flagging"):
        expected = {keyword for keyword in WORDS if terms_match(keyword, token)}
        assert index.hits([token]) == expected, token


def test_keyword_index_collects_hits_across_tokens() -> None:
    """Hits are the union over all tokens; unrelated tokens and no tokens give none."""
    index = KeywordIndex.of(WORDS)
    assert index.hits(["carts", "streams", "unrelated"]) == {"cart", "carts", "stream"}
    assert index.hits([]) == frozenset()
