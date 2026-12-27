"""The scorecard as a program outside specguard reads it: `check --json` or the MCP report."""

from pydantic import BaseModel

from tests.e2e.programs import specguard
from tests.e2e.sandbox import Sandbox

# Every gate, in report order. A gate added to specguard has to be added here on purpose,
# and tests/e2e/sabotages.py then needs a row that makes it fail.
GATES = (
    "line-limit",
    "spec-integrity",
    "touched-files",
    "diff-budget",
    "tests-added",
    "anti-slop",
    "locked-tests",
    "invariants",
)
# Exit codes of `specguard check`.
PASSED, FAILED = 0, 1
# What an unapproved spec costs, whatever else is true: the approval itself, the snapshot
# of locked tests that comes with it, and the permission to run the spec's commands.
UNAPPROVED = {"spec-integrity": "fail", "locked-tests": "fail", "invariants": "fail"}


class Gate(BaseModel, frozen=True):
    """One gate's entry on a scorecard.

    Attributes:
        rule_id: The gate's name.
        status: "pass", "warn" or "fail".
        message: Its one-line explanation.
        findings: The files or commands the message is about.
    """

    rule_id: str
    status: str
    message: str
    findings: tuple[str, ...]


class Guess(BaseModel, frozen=True):
    """One logged assumption, as a scorecard lists it.

    Attributes:
        spec_id: The spec it was logged against.
        text: What the agent assumed.
    """

    spec_id: str
    text: str


class Verdict(BaseModel, frozen=True):
    """A scorecard, reduced to the fields a caller relies on and read by their names.

    Attributes:
        spec_id: The spec that was checked.
        strict: Whether a warning fails the run too, as `check --strict` asks.
        passed: False when any gate failed or, in a strict run, warned.
        warnings: How many gates warned.
        results: One entry per gate, in report order.
        assumptions: The guesses logged against the spec.
    """

    spec_id: str
    strict: bool
    passed: bool
    warnings: int
    results: tuple[Gate, ...]
    assumptions: tuple[Guess, ...]

    @property
    def statuses(self) -> dict[str, str]:
        """Each gate's status, in report order."""
        return {gate.rule_id: gate.status for gate in self.results}

    @property
    def not_passing(self) -> dict[str, str]:
        """The status of each gate that warned or failed."""
        return {gate: status for gate, status in self.statuses.items() if status != "pass"}

    def gate(self, rule_id: str) -> Gate:
        """Return the entry of the gate called rule_id."""
        return next(gate for gate in self.results if gate.rule_id == rule_id)


def check(sandbox: Sandbox, *options: str) -> tuple[int, Verdict]:
    """Run `specguard check --json` in the project; return its exit code and its scorecard."""
    ran = specguard(sandbox, "check", "--json", *options)
    assert ran.code in {PASSED, FAILED}, ran.err
    return ran.code, Verdict.model_validate_json(ran.out)
