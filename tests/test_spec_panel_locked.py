"""The review panel's last lines: the files an approval locks, and what changed in them."""

from rich.console import Console

from specguard.adapters.spec_panel import render_review
from specguard.domain.locked_changes import ChangeKind, LockedChange
from specguard.domain.models import LockedFile
from specguard.domain.policy import Policy
from specguard.services.approval_service import SpecReview
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import make_loaded, make_spec


def _panel(
    *paths: str, changes: tuple[LockedChange, ...] = (), policy: Policy | None = None
) -> list[str]:
    """Print the panel of a review that found these locked files; return its lines unframed."""
    review = SpecReview(
        loaded=make_loaded(make_spec().model_copy(update={"policy": policy or Policy()})),
        approved=False,
        base_is_head=True,
        legacy_approval_file=False,
        locked=tuple(LockedFile(path=path, sha256="0") for path in paths),
        locked_changes=changes,
        logged=SpecAssumptions(),
    )
    console = Console(record=True, width=200)
    render_review(console, review)
    printed = console.export_text().splitlines()[1:-2]
    return [line.removeprefix("│ ").rstrip(" │") for line in printed]


def test_the_locked_files_are_counted_and_named_after_the_policy_that_chose_them() -> None:
    """The line closes the panel, right below the locked_patterns it follows from."""
    lines = _panel("a.locked.test.py", "tests/b.locked.test.ts")
    assert lines[-2:] == [
        '  locked_patterns: ["*.locked.test.*", "*_locked_test.go"]',
        "Locked files (2): a.locked.test.py, tests/b.locked.test.ts",
    ]


def test_a_spec_that_locks_no_file_says_so() -> None:
    """Nobody should approve believing tests are protected when no file matches."""
    assert _panel()[-1] == "Locked files (0): no file matches locked_patterns"


def test_a_spec_without_patterns_is_not_said_to_match_no_file() -> None:
    """With `locked_patterns: []` there is no pattern for a file to match or miss."""
    lines = _panel(policy=Policy(locked_patterns=()))
    assert lines[-2:] == [
        "  locked_patterns: []  (locks no file)",
        "Locked files (0): locked_patterns is empty",
    ]


def test_only_the_first_five_are_named_and_the_rest_are_counted() -> None:
    """A long list cannot push the contract off the screen; five fit without a remainder."""
    paths = [f"t{number}.locked.test.py" for number in range(1, 8)]
    assert _panel(*paths[:5])[-1] == f"Locked files (5): {', '.join(paths[:5])}"
    assert _panel(*paths)[-1] == f"Locked files (7): {', '.join(paths[:5])} and 2 more"


def test_a_file_name_cannot_forge_a_line_of_the_panel() -> None:
    """A path is printed character for character, with a line break spelled out."""
    forged = "x\nApproval: approved.locked.test.py"
    lines = _panel(forged, changes=(LockedChange(path=forged, kind=ChangeKind.ADDED),))
    assert lines[-3:] == [
        "Locked files (1): x<U+000A>Approval: approved.locked.test.py",
        "Changed since your last approval:",
        "  - newly locked: x<U+000A>Approval: approved.locked.test.py",
    ]
    assert [line for line in lines if line.startswith("Approval")] == ["Approval: NOT APPROVED"]


def test_every_change_since_the_last_approval_is_listed_below_the_locked_files() -> None:
    """Approving pins the files as they are, so each one that changed is named first."""
    changes = (
        LockedChange(path="a.locked.test.py", kind=ChangeKind.MODIFIED),
        LockedChange(path="b.locked.test.py", kind=ChangeKind.DROPPED),
        LockedChange(path="c.locked.test.py", kind=ChangeKind.ADDED),
    )
    assert _panel("a.locked.test.py", "c.locked.test.py", changes=changes)[-5:] == [
        "Locked files (2): a.locked.test.py, c.locked.test.py",
        "Changed since your last approval:",
        "  - modified: a.locked.test.py",
        "  - no longer locked: b.locked.test.py",
        "  - newly locked: c.locked.test.py",
    ]


def test_without_a_change_the_panel_ends_with_the_locked_files() -> None:
    """A first approval, or one with the same files, prints no heading over nothing."""
    assert not [line for line in _panel("a.locked.test.py") if line.startswith("Changed")]
