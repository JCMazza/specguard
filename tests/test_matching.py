"""Word matching: inflectional endings match, bare prefixes and short look-alikes do not."""

import pytest

from specguard.services.matching import ENDINGS, same_word, stems, terms_match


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
        ("key", "keys"),
        ("apis", "api"),
        ("run", "running"),
        ("log", "logger"),
        ("map", "mapped"),
        ("tag", "taggings"),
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
        ("planet", "plan"),
        ("voice", "invoice"),
        ("parsing", "parser"),
    ],
)
def test_terms_do_not_match_on_a_shared_prefix_alone(keyword: str, token: str) -> None:
    """Prefixes, abbreviations and sibling inflections do not match."""
    assert not terms_match(keyword, token)
    assert not terms_match(token, keyword)


@pytest.mark.parametrize(
    ("keyword", "token"),
    [
        ("user", "use"),
        ("used", "use"),
        ("card", "car"),
        ("apply", "app"),
        ("error", "err"),
        ("order", "ord"),
        ("string", "str"),
        ("boxes", "box"),
        ("bill", "bil"),
        ("ids", "id"),
        ("idd", "id"),
    ],
)
def test_a_three_letter_word_takes_only_its_plural_and_doubled_forms(
    keyword: str, token: str
) -> None:
    """Short words plus an ending are usually other words; under 3 letters nothing matches."""
    assert not terms_match(keyword, token)
    assert not terms_match(token, keyword)


def test_stems_are_the_word_and_each_spelling_it_inflects() -> None:
    """A word's stems are itself and every shorter word it matches, however long it is."""
    assert stems("scanners") == {"scanners", "scanner", "scanne", "scann", "scan"}
    assert (stems("logs"), stems("user"), stems("id")) == ({"logs", "log"}, {"user"}, {"id"})
    endless = "x" * 100_000
    assert stems(f"{endless}ing") == {f"{endless}ing", endless, endless[:-1]}


SIBLINGS = (
    ("tests", "testing"), ("logs", "logging"), ("checked", "checks"), ("scanner", "scanning"),
    ("parser", "parsing"), ("timer", "times"), ("test", "tests"), ("cart", "cart"),
)  # fmt: skip
STRANGERS = (
    ("cars", "cart"), ("cars", "card"), ("uses", "user"), ("repo", "report"), ("mode", "model"),
    ("parse", "parsing"), ("query", "queries"), ("files", "filter"), ("ids", "id"),
)  # fmt: skip


@pytest.mark.parametrize(("first", "second"), SIBLINGS)
def test_forms_that_share_a_stem_are_one_word(first: str, second: str) -> None:
    """Two inflections of one stem are one word, though neither matches the other."""
    assert same_word(first, second)
    assert same_word(second, first)


@pytest.mark.parametrize(("first", "second"), STRANGERS)
def test_words_without_a_shared_stem_stay_apart(first: str, second: str) -> None:
    """Look-alikes and spelling changes (a dropped e, y to ies) are different words."""
    assert not same_word(first, second)
    assert not same_word(second, first)
