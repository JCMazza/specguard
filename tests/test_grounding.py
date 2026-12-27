"""Keyword extraction and slugs for rough ideas."""

import pytest

from specguard.services.keywords import extract_keywords, slugify, split_identifier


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
    ("idea", "keywords"),
    [
        ("login doesn't work when the password isn't set", "login password set"),
        ("login DOESN\u2019T work, the user's token won't refresh", "login user token refresh"),
        ("retries dont stop and cannot be cancelled per call", "retries stop cancelled call"),
        ("token expires between calls instead of after logout", "token expires calls logout"),
        ("rename 'status' to 'state' in every model", "rename status state model"),
    ],
)
def test_keywords_ignore_contractions_and_function_words(idea: str, keywords: str) -> None:
    """Contractions leave no fragments ('doesn', 'isn'), and function words carry no meaning."""
    assert extract_keywords(idea) == tuple(keywords.split())


@pytest.mark.parametrize(
    ("idea", "keywords"),
    [
        ("validate UUIDs in URLs", "validate uuid url"),
        ("rate limit the REST APIs", "rate limit rest api"),
        ("parseURLsFromText", "parse url text"),
        ("HTTPServerError in the CSS loader", "http server error css loader"),
        ("café menu export fails for résumé uploads", "cafe menu export fails resume uploads"),
        ("cafe\u0301 menu", "cafe menu"),
        ("поиск по größe index", "index"),
        ("修复login接口的timeout", "login timeout"),
    ],
)
def test_keywords_keep_plural_acronyms_and_fold_accents(idea: str, keywords: str) -> None:
    """'APIs' is 'api', accents fold to ASCII, and other scripts never leave half a word."""
    assert extract_keywords(idea) == tuple(keywords.split())


@pytest.mark.parametrize(
    ("idea", "keywords"),
    [
        ("tests-added gate should count renamed test files", "test gate count renamed files"),
        ("testing the tests: test them", "test"),
        ("repeatedly repeat repeated uploads", "repeat uploads"),
        ("scanner scans; the scan scanned", "scan"),
    ],
)
def test_keywords_keep_one_form_of_each_inflected_word(idea: str, keywords: str) -> None:
    """Inflections of one word merge into its shortest form, in the earliest slot."""
    assert extract_keywords(idea) == tuple(keywords.split())


def test_split_identifier_gives_paths_the_same_treatment() -> None:
    """Path and symbol words are folded and split like idea words, so the two sides can match."""
    assert split_identifier("docs/Café_Menü.md listIDs größe") == [
        "docs", "cafe", "menu", "md", "list", "id", "s",
    ]  # fmt: skip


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
