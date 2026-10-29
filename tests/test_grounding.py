"""Keyword extraction, slugs and term matching for rough ideas."""

import pytest

from specguard.services.keywords import (
    TokenIndex,
    extract_keywords,
    slugify,
    split_identifier,
    terms_match,
)


def test_keywords_drop_stopwords_short_words_digits_and_duplicates() -> None:
    """Only meaningful terms survive, in order of first appearance."""
    idea = "Fix the race condition when a user interrupts the voice stream, fix it in 2 ms"
    assert extract_keywords(idea) == ("race", "condition", "user", "interrupts", "voice", "stream")


def test_keywords_split_identifiers_and_paths() -> None:
    """camelCase, snake_case, acronyms and paths are split into their words."""
    assert split_identifier("src/CartService.update_total HTTPServer") == [
        "src", "cart", "service", "update", "total", "http", "server",
    ]  # fmt: skip
    assert extract_keywords("CartService.update_total") == ("cart", "service", "update", "total")


def test_keywords_are_capped_to_bound_matching_cost() -> None:
    """Arbitrarily long ideas keep only the first 12 distinct keywords."""
    idea = " ".join(f"word{chr(97 + i)}x" for i in range(26))
    assert extract_keywords(idea) == tuple(f"word{chr(97 + i)}x" for i in range(12))


def test_keywords_all_noise_is_empty() -> None:
    """An idea made only of stopwords yields no keywords."""
    assert extract_keywords("please fix the bug when it is broken") == ()


@pytest.mark.parametrize(
    ("keywords", "slug"),
    [
        (("race", "condition"), "race-condition"),
        (("a1", "b2", "c3", "d4", "e5", "f6"), "a1-b2-c3-d4-e5"),
        (("x" * 30, "y" * 30), "x" * 30),
        (("z" * 60,), "z" * 48),
        ((), "task"),
    ],
)
def test_slugify_bounds(keywords: tuple[str, ...], slug: str) -> None:
    """Slugs keep at most 5 words and 48 characters, cutting at word boundaries."""
    assert slugify(keywords) == slug


@pytest.mark.parametrize(
    ("keyword", "token", "expected"),
    [
        ("cart", "cart", True),
        ("interrupt", "interrupts", True),
        ("streaming", "stream", True),
        ("cart", "carts", True),
        ("cart", "car", False),
        ("api", "apis", False),
        ("voice", "invoice", False),
    ],
)
def test_terms_match_requires_equality_or_a_four_letter_stem(
    keyword: str, token: str, expected: bool
) -> None:
    """Shared prefixes of 4+ characters match; shorter overlaps and infixes do not."""
    assert terms_match(keyword, token) is expected


WORDS = ("cart", "carts", "car", "cartography", "stream", "streaming", "str", "voice", "invoice")


def test_token_index_agrees_with_pairwise_matching() -> None:
    """The prefix index gives exactly the answers of checking every token pair."""
    index = TokenIndex.of([*WORDS, "cart"])
    for keyword in (*WORDS, "cartographer", "x", "stre"):
        expected = any(terms_match(keyword, token) for token in WORDS)
        assert index.matches(keyword) is expected, keyword
