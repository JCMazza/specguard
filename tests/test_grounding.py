"""Keyword extraction and slugs for rough ideas."""

import time

import pytest

from specguard.services.keywords import extract_keywords, split_identifier
from specguard.services.matching import Keyword


def _words(idea: str) -> tuple[str, ...]:
    """Return the word that stands for each keyword of idea."""
    return tuple(keyword.word for keyword in extract_keywords(idea))


def test_keywords_drop_stopwords_short_words_digits_and_duplicates() -> None:
    """Only meaningful terms survive, in order of first appearance."""
    idea = "Fix the race condition when a user interrupts the voice stream, fix it in 2 ms"
    assert _words(idea) == ("race", "condition", "user", "interrupts", "voice", "stream")


def test_keywords_split_identifiers_and_paths() -> None:
    """camelCase, snake_case, acronyms and paths are split into their words."""
    assert split_identifier("src/CartService.update_total HTTPServer") == [
        "src", "cart", "service", "update", "total", "http", "server",
    ]  # fmt: skip
    assert _words("CartService.update_total") == ("cart", "service", "update", "total")


def test_keywords_are_capped_to_bound_matching_cost() -> None:
    """Arbitrarily long ideas keep only the first 12 distinct keywords."""
    idea = " ".join(f"word{chr(97 + i)}x" for i in range(26))
    assert _words(idea) == tuple(f"word{chr(97 + i)}x" for i in range(12))


def test_keywords_all_noise_is_empty() -> None:
    """An idea made only of stopwords yields no keywords."""
    assert _words("please fix the bug when it is broken") == ()


@pytest.mark.parametrize(
    ("idea", "keywords"),
    [
        ("login doesn't work when the password isn't set", "login password"),
        ("login DOESN\u2019T work, the user's token won't refresh", "login user token refresh"),
        ("retries dont stop and cannot be cancelled per call", "retries stop cancelled call"),
        ("token expires between calls instead of after logout", "token expires calls logout"),
        ("rename 'status' to 'state' in every model", "rename status state model"),
        ("the cart uses a stale total", "cart stale total"),
    ],
)
def test_keywords_ignore_contractions_and_function_words(idea: str, keywords: str) -> None:
    """Contractions leave no fragments ('doesn', 'isn'), and function words carry no meaning."""
    assert _words(idea) == tuple(keywords.split())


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
    assert _words(idea) == tuple(keywords.split())


@pytest.mark.parametrize(
    ("idea", "keywords"),
    [
        ("tests-added gate should count renamed test files", "test gate count renamed files"),
        ("testing the tests: test them", "test"),
        ("repeatedly repeat repeated uploads", "repeat uploads"),
        ("scanner scans; the scan scanned", "scan"),
        ("rotate API keys when a key leaks", "rotate api key leaks"),
        ("logging: one log line per logger", "log one line"),
        ("settings page should set the theme", "settings page theme"),
        ("tests for testing discounts", "tests discounts"),
        ("logging should rotate old logs", "logs rotate old"),
        ("checked gates and failing checks", "checks gates failing"),
        ("scanner keeps scanning: tester tested", "scanner keeps tester"),
    ],
)
def test_keywords_keep_one_form_of_each_inflected_word(idea: str, keywords: str) -> None:
    """Forms of one word merge into the shortest (the earliest of equals), in the earliest slot."""
    assert _words(idea) == tuple(keywords.split())


def test_a_keyword_remembers_every_form_the_idea_spells() -> None:
    """The dropped spellings stay with their keyword, so a file can match through any of them."""
    assert extract_keywords("the scanner scans; scanning repeatedly repeat repeated") == (
        Keyword("scans", ("scanner", "scans", "scanning")),
        Keyword("repeat", ("repeatedly", "repeat", "repeated")),
    )


def test_keyword_grouping_is_one_pass_over_a_hostile_idea() -> None:
    """Endless repeats of one word's forms and one enormous word do not slow extraction."""
    endless = "x" * 300_000
    started = time.perf_counter()
    assert _words("test tests testing " * 20_000 + endless) == ("test", endless)
    assert time.perf_counter() - started < 2.0


def test_split_identifier_gives_paths_the_same_treatment() -> None:
    """Path and symbol words are folded and split like idea words, so the two sides can match."""
    assert split_identifier("docs/Café_Menü.md listIDs größe") == [
        "docs", "cafe", "menu", "md", "list", "id", "s",
    ]  # fmt: skip
