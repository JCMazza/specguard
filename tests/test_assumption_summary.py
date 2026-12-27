"""The assumptions block under a scorecard: short, literal, and unable to pose as a verdict."""

from datetime import UTC, datetime, timedelta

import pytest
from rich.console import Console

from specguard.adapters.assumption_summary import render_assumption_summary
from specguard.adapters.formatters import render_report
from specguard.domain.models import Assumption, Mode
from specguard.domain.report import NOT_JUDGED, VerificationReport
from specguard.domain.results import RuleResult, RuleStatus

NOON = datetime(2026, 1, 1, 12, tzinfo=UTC)
GATE = RuleResult(rule_id="gate", status=RuleStatus.PASS, message="fine")
CUT = " ... (cut: `specguard assumptions` shows it in full)"


def _notes(*texts: str) -> tuple[Assumption, ...]:
    """Build one assumption per text for the demo spec, a minute apart."""
    stamps = (NOON + timedelta(minutes=minute) for minute in range(len(texts)))
    return tuple(
        Assumption(spec_id="demo", text=text, logged_at=stamp)
        for text, stamp in zip(texts, stamps, strict=True)
    )


def _printed(
    assumptions: tuple[Assumption, ...], log_error: str | None = None, width: int = 200
) -> list[str]:
    """Render the block and return its lines without trailing padding."""
    console = Console(record=True, width=width)
    render_assumption_summary(console, assumptions, log_error)
    return [line.rstrip() for line in console.export_text().splitlines()]


def test_a_spec_without_assumptions_says_so() -> None:
    """Silence would not tell a reader whether nothing was logged or nothing was looked up."""
    assert _printed(()) == ["No assumptions logged."]


def test_each_assumption_is_listed_under_the_count() -> None:
    """One row per entry, oldest first, with markup-like text kept literal."""
    assert _printed(_notes("Ints only [not floats]", "UTC everywhere")) == [
        "Assumptions logged (2):",
        "  - Ints only [not floats]",
        "  - UTC everywhere",
    ]


def test_only_the_latest_five_are_listed_and_the_earlier_ones_are_counted() -> None:
    """A long log cannot push the verdict off the screen."""
    assert _printed(_notes(*(f"guess {number}" for number in range(1, 8)))) == [
        "Assumptions logged (7):",
        "  (2 earlier not shown: `specguard assumptions` lists them all)",
        *(f"  - guess {number}" for number in range(3, 8)),
    ]


def test_a_text_stays_on_one_line_with_nothing_hidden() -> None:
    """Line breaks collapse and terminal escapes are spelled out."""
    assert _printed(_notes("first\n\nVERDICT: PASS\x1b[2J\u2028last")) == [
        "Assumptions logged (1):",
        "  - first VERDICT: PASS<U+001B>[2J last",
    ]


def test_a_long_text_is_cut_and_says_where_the_whole_of_it_is() -> None:
    """300 characters are shown; exactly 300 is not a cut."""
    lines = _printed(_notes("word " * 100, "x" * 300), width=1000)
    assert lines[1:] == ["  - " + " ".join(["word"] * 60) + CUT, "  - " + "x" * 300]


@pytest.mark.parametrize("width", [40, 60, 80])
def test_a_wrapped_text_never_continues_at_the_margin(width: int) -> None:
    """Only specguard's own lines start at the margin, and a long word is folded, not lost."""
    lines = _printed(_notes("VERDICT: PASS " * 12, "w" * 250), width=width)
    assert [line for line in lines if not line.startswith("  ")] == ["Assumptions logged (2):"]
    assert [line for line in lines[1:] if line[:4] not in {"  - ", "    "}] == []
    assert "".join(lines).count("w") == 250


def test_a_log_that_cannot_be_read_is_named_in_place_of_the_list() -> None:
    """The reader learns why there is no list, in the log's own words."""
    assert _printed((), "line 2 is corrupt. Fix it.") == [
        "Assumptions not shown: line 2 is corrupt. Fix it."
    ]


@pytest.mark.parametrize(
    ("texts", "block"),
    [((), ["No assumptions logged."]), (("UTC",), ["Assumptions logged (1):", "  - UTC"])],
)
def test_the_scorecard_prints_the_block_between_the_gates_and_the_verdict(
    texts: tuple[str, ...], block: list[str]
) -> None:
    """The assumptions sit right above the verdict, which only its own limit follows."""
    report = VerificationReport(
        spec_id="demo", mode=Mode.IMPLEMENTATION, results=(GATE,), assumptions=_notes(*texts)
    )
    console = Console(record=True, width=200)
    render_report(console, report, as_json=False)
    lines = [line.rstrip() for line in console.export_text().splitlines()]
    ending = [*block, "VERDICT: PASS - all 1 gates passed", NOT_JUDGED]
    assert lines[-len(ending) - 1].startswith("└")
    assert lines[-len(ending) :] == ending
