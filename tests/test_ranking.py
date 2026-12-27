"""Ranking: symbol extraction, scoring, read budgets and candidate ordering."""

import time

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
    cart = frozenset({"cart"})
    hits = {"a/util.py": frozenset[str](), "b/lib.py": frozenset[str](), "z/cart.py": cart}
    hits["docs/cart.md"] = cart
    assert read_budget(hits, 1) == {"z/cart.py"}
    assert read_budget(hits, 5) == {"a/util.py", "b/lib.py", "z/cart.py"}


def test_score_weights_path_hits_over_symbol_hits() -> None:
    """Each keyword scores 3 in the path and 2 in symbols; matched terms keep idea order."""
    keywords = ("cart", "voice", "stream")
    hit = score_file("src/cart.py", {"cart"}, {"stream", "voice"}, keywords)
    assert hit == CandidateFile(path="src/cart.py", score=7, matched_terms=keywords)
    assert score_file("src/other.py", (), (), keywords) is None


def test_score_counts_a_keyword_in_both_places_once_each() -> None:
    """A keyword in the path and in a symbol scores 3 + 2 but is listed once."""
    assert score_file("cart.py", {"cart"}, {"cart"}, ("cart",)) == CandidateFile(
        path="cart.py", score=5, matched_terms=("cart",)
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
