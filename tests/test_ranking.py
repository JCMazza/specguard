"""Ranking: symbol extraction, scoring, read budgets and candidate ordering."""

import time

import pytest

from specguard.domain.conventions import is_code, is_contract, is_state
from specguard.domain.framing import CandidateFile
from specguard.services.ranking import (
    read_budget,
    score_file,
    symbol_tokens,
    top_candidates,
)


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


def test_symbol_scan_is_linear_on_unclosed_parentheses() -> None:
    """Thousands of unclosed `func (` lines (hostile repo content) scan in linear time."""
    started = time.perf_counter()
    symbol_tokens("func (\n" * 70_000 + "def cart(): ...\n")
    assert time.perf_counter() - started < 1.0


def test_read_budget_prefers_path_matches_over_alphabetical_order() -> None:
    """Within the budget, files whose path matches come first; non-code files never count."""
    paths = ["a/util.py", "b/helpers.py", "z/cart.py", "docs/cart.md"]
    assert read_budget(paths, ("cart",), 1) == {"z/cart.py"}
    assert read_budget(paths, ("cart",), 5) == {"a/util.py", "b/helpers.py", "z/cart.py"}


def test_score_weights_path_hits_over_symbol_hits() -> None:
    """Each keyword scores 3 in the path and 2 in symbols; matched terms keep idea order."""
    keywords = ("cart", "voice", "stream")
    hit = score_file("src/cart.py", "class VoiceStream: ...", keywords)
    assert hit == CandidateFile(path="src/cart.py", score=7, matched_terms=keywords)
    assert score_file("src/other.py", "x = 1", keywords) is None


def test_score_without_source_uses_the_path_only() -> None:
    """When no source is available, only path hits count."""
    assert score_file("cart.py", None, ("cart",)) == CandidateFile(
        path="cart.py", score=3, matched_terms=("cart",)
    )


def test_top_candidates_handle_limits_beyond_the_input() -> None:
    """Asking for more candidates than exist returns them all, still ordered."""
    files = [CandidateFile(path=p, score=1, matched_terms=("k",)) for p in ("b", "a")]
    assert [c.path for c in top_candidates(files, 10)] == ["a", "b"]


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


@pytest.mark.parametrize("name", ["LOGIN.SPEC.YAML", "specs/Cart.Spec.Yml", "t.spec.TOML"])
def test_a_contract_is_recognised_in_any_letter_case(name: str) -> None:
    """The loader accepts these suffixes in any case, so on every OS the file is a contract."""
    assert is_contract(name)
