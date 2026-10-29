"""Pure grounding functions: keyword extraction, slugs, matching, symbols and scoring."""

import pytest

from specguard.domain.conventions import is_code, is_contract, is_state
from specguard.domain.framing import CandidateFile
from specguard.services.keywords import extract_keywords, slugify, split_identifier, terms_match
from specguard.services.ranking import MAX_SOURCE_CHARS, score_file, symbol_tokens, top_candidates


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


def test_symbol_tokens_across_languages() -> None:
    """def/class/function/func/fn/interface definitions are recognised; calls are not."""
    source = "\n".join(
        [
            "async def flush_cart(): pass",
            "class VoiceStream:",
            "export default function handleInterrupt() {}",
            "func (s *Server) ResetSession() {}",
            "pub(crate) fn apply_update() {}",
            "    interface CartState {}",
            "flush_everything()",
        ]
    )
    assert symbol_tokens(source) == {
        "flush", "cart", "voice", "stream", "handle", "interrupt",
        "reset", "session", "apply", "update", "state",
    }  # fmt: skip


def test_score_weights_path_hits_over_symbol_hits() -> None:
    """Each keyword scores 3 in the path and 2 in symbols; matched terms keep idea order."""
    keywords = ("cart", "voice", "stream")
    hit = score_file("src/cart.py", "class VoiceStream: ...", keywords)
    assert hit == CandidateFile(path="src/cart.py", score=7, matched_terms=keywords)
    assert score_file("src/other.py", "x = 1", keywords) is None


def test_score_skips_symbols_for_missing_or_oversized_sources() -> None:
    """Without readable or reasonably sized source, only the path counts."""
    big = "def cart(): ...\n" * (MAX_SOURCE_CHARS // 10)
    assert score_file("cart.py", None, ("cart",)) == CandidateFile(
        path="cart.py", score=3, matched_terms=("cart",)
    )
    assert score_file("x.py", big, ("cart",)) is None


def test_top_candidates_sort_by_score_then_path_and_cap() -> None:
    """Ranking is deterministic: score descending, then path ascending."""
    files = [
        CandidateFile(path=p, score=s, matched_terms=("k",))
        for p, s in (("b", 2), ("a", 2), ("c", 5))
    ]
    assert [c.path for c in top_candidates(files, 2)] == ["c", "a"]


def test_code_and_exclusion_filters() -> None:
    """Only source files are read; spec contracts and specguard state are never candidates."""
    assert (is_code("a/b.TS"), is_code("README.md")) == (True, False)
    assert is_contract("specs/cart.spec.yaml") and is_state(".specguard/assumptions.jsonl")
    assert not (is_contract("src/spec_service.py") or is_state("src/.specguard.py"))
