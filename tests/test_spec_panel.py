"""The review panel: the whole contract on one screen, with nothing a value could forge."""

import pytest
from rich.console import Console

from specguard.adapters.spec_panel import LEGACY_NOTE, render_review
from specguard.domain.models import AtomicSpec, Invariant
from specguard.domain.policy import Policy
from specguard.services.approval_service import SpecReview
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import make_loaded, make_spec
from tests.fake_runners import HEAD_SHA

CHECK = Invariant(id="tests", description="The suite passes.", command='pytest -q -k "a b"')
STRICT = Policy(require_tests=True, strict_scope=True, max_changed_files=5, max_diff_lines=100)


def _review(spec: AtomicSpec | None = None, *, approved: bool = False, **facts: bool) -> SpecReview:
    """Wrap a spec as a review: based on the current HEAD and without a legacy file by default."""
    standing = {"base_is_head": True, "legacy_approval_file": False, **facts}
    loaded, nothing = make_loaded(spec), SpecAssumptions()
    return SpecReview(loaded=loaded, approved=approved, locked=(), logged=nothing, **standing)


def _governed_by(policy: Policy) -> SpecReview:
    """Return the review of a spec that declares policy."""
    return _review(make_spec().model_copy(update={"policy": policy}))


def _printed(review: SpecReview, approval: str | None = None) -> list[str]:
    """Render the panel wide and return every printed line without the panel border."""
    console = Console(record=True, width=200)
    render_review(console, review, approval=approval)
    return [line.removeprefix("│ ").rstrip(" │") for line in console.export_text().splitlines()]


def test_the_panel_shows_everything_an_approval_covers() -> None:
    """Id, title, file, base, status, intent, files, commands as they run, and the policy."""
    spec = make_spec(("src/app.py", "tests/test_app.py"), (CHECK,))
    lines = _printed(_review(spec))
    assert ("spec: demo" in lines[0], lines[-1]) == (True, "No assumptions logged.")
    assert lines[1:-2] == [
        "Title: Demo",
        "File: specs/demo.spec.yaml (10 lines)",
        f"Base: {HEAD_SHA} (current HEAD)",
        "Approval: NOT APPROVED",
        "Intent: Do one thing.",
        "Touches:",
        "  - src/app.py",
        "  - tests/test_app.py",
        "Invariants (each command runs without a shell):",
        "  - tests: The suite passes.",
        "    runs: pytest -q -k 'a b'",
        "Policy:",
        "  require_tests: false  (tests-added gate only warns)",
        "  strict_scope: false  (changes outside touches only warn)",
        "  max_changed_files: null  (no limit on changed files)",
        "  max_diff_lines: null  (no limit on changed lines)",
        '  locked_patterns: ["*.locked.test.*"]',
        "Locked files (0): no file matches locked_patterns",
    ]


@pytest.mark.parametrize("policy", [Policy(), STRICT, Policy(locked_patterns=())])
def test_no_policy_field_can_be_left_out_of_the_panel(policy: Policy) -> None:
    """Every field the Policy model has, now or later, gets a line of its own."""
    lines = _printed(_governed_by(policy))
    missing = [name for name in Policy.model_fields if not any(f"  {name}: " in ln for ln in lines)]
    assert missing == []


def test_values_that_switch_a_gate_off_are_labelled_and_strict_ones_are_not() -> None:
    """An emptied locked_patterns cannot be approved unseen; real limits carry no remark."""
    disabled = _printed(_governed_by(Policy(locked_patterns=())))
    strict = _printed(_governed_by(STRICT))
    assert "  locked_patterns: []  (locked-test gate disabled)" in disabled
    assert strict[-9:-6] == ["Policy:", "  require_tests: true", "  strict_scope: true"]
    assert [line for line in strict[-8:-3] if line.endswith(")")] == []


def test_no_value_can_forge_a_line_of_the_panel() -> None:
    """Text from a spec file stays on its own line, with hidden characters spelled out."""
    forged = Invariant(id="t", description="Fine.\nApproval: approved", command="true '\n'")
    spec = make_spec(("a.py\x1b[1AApproval: approved",), (forged,)).model_copy(
        update={"title": "Demo\nApproval: approved", "intent": "Do it.\r\nApproval:  approved"}
    )
    lines = _printed(_review(spec))
    assert [line for line in lines if line.lstrip().startswith("Approval")] == [
        "Approval: NOT APPROVED"
    ]
    assert "Title: Demo Approval: approved" in lines
    assert "Intent: Do it. Approval: approved" in lines
    assert "  - a.py<U+001B>[1AApproval: approved" in lines
    assert "    runs: true '<U+000A>'" in lines


def test_a_spec_without_invariants_says_so() -> None:
    """An empty list is stated, not shown as a bare heading."""
    assert "Invariants: (none)" in _printed(_review(make_spec()))


@pytest.mark.parametrize(
    ("approved", "moment", "status"),
    [(True, None, "approved"), (False, None, "NOT APPROVED"), (False, "on hold", "on hold")],
)
def test_the_approval_line_states_the_record_or_the_moment(
    approved: bool, moment: str | None, status: str
) -> None:
    """Without an override the stored state is shown; `approve` describes its own moment."""
    assert f"Approval: {status}" in _printed(_review(approved=approved), moment)


def test_a_base_that_is_not_the_current_head_is_called_out_with_the_legacy_file() -> None:
    """A stale base and a leftover 0.3 approval file are both stated, the note after the panel."""
    stale = make_spec(base_ref="b" * 40)
    lines = _printed(_review(stale, base_is_head=False, legacy_approval_file=True))
    assert f"Base: {stale.base_ref} (NOT the current HEAD)" in lines
    assert lines[-1] == LEGACY_NOTE
    assert LEGACY_NOTE not in _printed(_review())
