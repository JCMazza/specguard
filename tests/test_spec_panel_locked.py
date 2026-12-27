"""The review panel's last line: how many files an approval locks, and which."""

from rich.console import Console

from specguard.adapters.spec_panel import render_review
from specguard.domain.models import LockedFile
from specguard.services.approval_service import SpecReview
from specguard.services.spec_assumptions import SpecAssumptions
from tests.builders import make_loaded


def _panel(*paths: str) -> list[str]:
    """Print the panel of a review that found these locked files; return its lines unframed."""
    review = SpecReview(
        loaded=make_loaded(),
        approved=False,
        base_is_head=True,
        legacy_approval_file=False,
        locked=tuple(LockedFile(path=path, sha256="0") for path in paths),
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
        '  locked_patterns: ["*.locked.test.*"]',
        "Locked files (2): a.locked.test.py, tests/b.locked.test.ts",
    ]


def test_a_spec_that_locks_no_file_says_so() -> None:
    """Nobody should approve believing tests are protected when no file matches."""
    assert _panel()[-1] == "Locked files (0): no file matches locked_patterns"


def test_only_the_first_five_are_named_and_the_rest_are_counted() -> None:
    """A long list cannot push the contract off the screen; five fit without a remainder."""
    paths = [f"t{number}.locked.test.py" for number in range(1, 8)]
    assert _panel(*paths[:5])[-1] == f"Locked files (5): {', '.join(paths[:5])}"
    assert _panel(*paths)[-1] == f"Locked files (7): {', '.join(paths[:5])} and 2 more"


def test_a_file_name_cannot_forge_a_line_of_the_panel() -> None:
    """A path is printed character for character, with a line break spelled out."""
    lines = _panel("x\nApproval: approved.locked.test.py")
    assert lines[-1] == "Locked files (1): x<U+000A>Approval: approved.locked.test.py"
    assert [line for line in lines if line.startswith("Approval")] == ["Approval: NOT APPROVED"]
