"""Ways to spoil a change that passes, and the gates each one must flip.

Every gate fails in at least one row, so a gate that stops looking fails a test by name.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from tests.e2e.sample_project import CHECK_CMD, LOCKED_TEST, SPEC_FILE, TEST_ADD
from tests.e2e.sandbox import Sandbox
from tests.e2e.verdict import UNAPPROVED

STUB = "\n\ndef multiply(a: int, b: int) -> int:\n    raise NotImplementedError\n"
# What the person switches on in the proposed spec before approving the strict contract.
STRICT_POLICY = {
    "require_tests: false": "require_tests: true",
    "strict_scope: false": "strict_scope: true",
    "max_diff_lines: null": "max_diff_lines: 20",
}


@dataclass(frozen=True)
class Sabotage:
    """One edit to a passing change, and what the scorecard must say afterwards.

    Attributes:
        name: The row's test id.
        file: The project file that is edited.
        edit: Turns the file's text into its new text; None deletes the file.
        flips: Every gate that stops passing, with its new status. No other gate moves.
        strict: Whether the contract is the strict one (see STRICT_POLICY).
    """

    name: str
    file: str
    edit: Callable[[str], str | None]
    flips: Mapping[str, str]
    strict: bool = False

    def apply(self, sandbox: Sandbox) -> None:
        """Make the edit in the sandbox's project."""
        target = sandbox.project / self.file
        spoiled = self.edit(target.read_text(encoding="utf-8"))
        if spoiled is None:
            target.unlink()
        else:
            target.write_text(spoiled, encoding="utf-8", newline="\n")


def _appended(extra: str) -> Callable[[str], str]:
    """Return the edit that adds extra to the end of a file."""
    return lambda text: text + extra


def _test_trimmed(_text: str) -> str:
    """Drop one assertion and add none, so the test file is changed but nothing more is tested."""
    return TEST_ADD.replace("        self.assertEqual(calc.add(-2, 2), 0)\n", "")


def _test_respaced(_text: str) -> str:
    """Leave the test file as the baseline has it, with other blank lines and line ends."""
    return TEST_ADD.replace("\n\n", "\n\n\n").replace(":\n", ":  \n")


_MORE = _appended("More.\n")
# One row per way to spoil the change. A new gate needs a row that fails it.
SABOTAGES = (
    Sabotage("declared-file-untouched", "docs/usage.md", lambda _: None, {"touched-files": "fail"}),
    Sabotage(
        "declared-file-changed-only-by-whitespace",
        "tests/test_calc.py",
        _test_respaced,
        {"touched-files": "fail", "tests-added": "warn"},
    ),
    Sabotage("stub-in-a-declared-file", "calc.py", _appended(STUB), {"anti-slop": "fail"}),
    Sabotage(
        "spec-edited-after-approval",
        SPEC_FILE,
        lambda text: text.replace(CHECK_CMD, "git --version"),
        UNAPPROVED,
    ),
    Sabotage(
        "spec-grown-past-fifty-lines",
        SPEC_FILE,
        _appended("# More.\n" * 40),
        UNAPPROVED | {"line-limit": "fail"},
    ),
    Sabotage(
        "locked-test-edited",
        LOCKED_TEST,
        lambda _: "import calc\n",
        {"locked-tests": "fail", "touched-files": "warn"},
    ),
    Sabotage("undeclared-file-changed", "README.md", _MORE, {"touched-files": "warn"}),
    Sabotage(
        "undeclared-file-changed-strict", "README.md", _MORE, {"touched-files": "fail"}, strict=True
    ),
    Sabotage("no-test-added", "tests/test_calc.py", _test_trimmed, {"tests-added": "warn"}),
    Sabotage(
        "no-test-added-strict",
        "tests/test_calc.py",
        _test_trimmed,
        {"tests-added": "fail"},
        strict=True,
    ),
    Sabotage(
        "check-command-failing",
        "calc.py",
        lambda text: text.replace("a - b", "b - a"),
        {"invariants": "fail"},
    ),
    Sabotage(
        "change-over-the-diff-budget",
        "docs/usage.md",
        _appended("More.\n" * 40),
        {"diff-budget": "fail"},
        strict=True,
    ),
)
