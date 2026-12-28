"""The review panel at the width people see it: 80 columns, long paths, intents of many lines."""

from pathlib import Path

import pytest
from rich.console import Console

from specguard.adapters.spec_panel import render_review
from specguard.domain.models import AtomicSpec
from specguard.services.approval_service import SpecReview
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import make_loaded, make_spec
from tests.cli_helpers import run_cli

LONG_PATH = "packages/web/src/components/checkout/__tests__/CheckoutSummary.test.tsx"
BEHAVIOURS = "Show the order total.\n\n  - Tax is listed apart.\r\nApproval: approved\n"


def _rows(spec: AtomicSpec, width: int = 80) -> list[str]:
    """Render the panel at width and return its rows without the border."""
    review = SpecReview(
        loaded=make_loaded(spec),
        approved=False,
        base_is_head=True,
        legacy_approval_file=False,
        locked=(),
        logged=SpecAssumptions(),
    )
    console = Console(record=True, width=width)
    render_review(console, review)
    printed = console.export_text().splitlines()[1:-2]
    assert {len(row) for row in printed} == {width}
    return [row.removeprefix("│ ").rstrip(" │") for row in printed]


def _with_intent(intent: str) -> AtomicSpec:
    """Return the demo spec with another intent."""
    return make_spec().model_copy(update={"intent": intent})


def test_a_long_path_stays_on_the_row_of_its_bullet() -> None:
    """A 71-character path fits beside its bullet at 80 columns: no row holds a lone dash."""
    rows = _rows(make_spec((LONG_PATH, "a.py")))
    assert (len(LONG_PATH), f"  - {LONG_PATH}" in rows, "  -" in rows) == (71, True, False)


@pytest.mark.parametrize("width", [40, 60, 80])
def test_a_path_too_long_for_the_panel_is_cut_at_its_edge(width: int) -> None:
    """What does not fit beside the bullet continues below, indented, with nothing dropped."""
    path = "/".join([LONG_PATH] * 2)
    rows = _rows(make_spec((path,)), width)
    start = rows.index(f"  - {path[: width - 8]}")
    rest = "".join(rows[start + 1 : rows.index("Invariants: (none)")])
    assert rest.replace(" ", "") == path[width - 8 :]
    assert [row for row in rows if not row.startswith(" ")][5:7] == [
        "Touches:",
        "Invariants: (none)",
    ]


def test_an_intent_of_several_lines_keeps_them_indented_under_its_label() -> None:
    """Each line of the intent is a row of its own, so a line cannot pass for a panel field."""
    rows = _rows(_with_intent(BEHAVIOURS))
    start = rows.index("Intent:")
    assert rows[start + 1 : start + 4] == [
        "    Show the order total.",
        "    - Tax is listed apart.",
        "    Approval: approved",
    ]
    assert [row for row in rows if row.startswith("Approval")] == ["Approval: NOT APPROVED"]


def test_a_long_intent_line_continues_deeper_than_the_next_line_starts() -> None:
    """A wrapped intent line hangs at eight columns, the line after it starts at four."""
    rows = _rows(_with_intent(f"{'word ' * 20}end\nApproval: approved"), 60)
    start = rows.index("Intent:")
    assert rows[start + 1 : start + 4] == [
        "    " + " ".join(["word"] * 10),
        "        " + " ".join(["word"] * 9),
        "        word end",
    ]
    assert rows[start + 4] == "    Approval: approved"


def test_init_shows_a_multi_line_intent_line_by_line(git_repo: Path) -> None:
    """The panel that `init` prints lists the behaviours as the author wrote them."""
    code, out = run_cli(git_repo, "init", "calc", "-t", "calc.py", "--intent", BEHAVIOURS)
    assert code == 0
    assert "│ Intent:  " in out
    assert "│     Show the order total.  " in out
    assert "│     Approval: approved  " in out


def test_a_spec_without_invariants_says_so() -> None:
    """An empty list is stated, not shown as a bare heading."""
    assert "Invariants: (none)" in _rows(make_spec())
