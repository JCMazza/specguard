"""What a PASS requires: from a change that passes, each single sabotage flips its gates.

The finished task is built once under each policy. Every test first puts the project
back exactly as it was then, so the tests share the cost of building it and nothing else.
"""

from collections.abc import Mapping
from dataclasses import dataclass

import pytest

from tests.e2e.programs import specguard
from tests.e2e.sabotages import SABOTAGES, STRICT_POLICY, Sabotage
from tests.e2e.sample_project import WORK, approved, snapshot, write
from tests.e2e.sandbox import Sandbox, new_sandbox
from tests.e2e.verdict import FAILED, GATES, PASSED, check

WARNED = "VERDICT: PASS with 1 warning(s) - no gate failed; review them"


@dataclass(frozen=True)
class Passing:
    """A finished task that passes every gate, kept so that each test can start from it.

    Attributes:
        sandbox: Where it lives.
        files: Every project file as it was when the task was finished.
    """

    sandbox: Sandbox
    files: Mapping[str, bytes]

    def restored(self) -> Sandbox:
        """Put the project back exactly as it was when the task was finished."""
        project = self.sandbox.project
        for stray in snapshot(project).keys() - self.files.keys():
            (project / stray).unlink()
        for name, content in self.files.items():
            (project / name).parent.mkdir(parents=True, exist_ok=True)
            (project / name).write_bytes(content)
        return self.sandbox


def _finished(sandbox: Sandbox, policy: Mapping[str, str]) -> Passing:
    """Have the task's contract approved under the policy, then do the work."""
    write(approved(sandbox, policy), WORK)
    return Passing(sandbox, snapshot(sandbox.project))


@pytest.fixture(scope="module")
def passing(tmp_path_factory: pytest.TempPathFactory) -> dict[bool, Passing]:
    """Finish the task once under init's default policy and once under the strict one."""
    policies: dict[bool, Mapping[str, str]] = {False: {}, True: STRICT_POLICY}
    return {
        strict: _finished(new_sandbox(tmp_path_factory.mktemp("finished")), policy)
        for strict, policy in policies.items()
    }


@pytest.mark.parametrize("strict", [False, True], ids=["default-policy", "strict-policy"])
def test_a_pass_is_every_gate_passing(strict: bool, passing: dict[bool, Passing]) -> None:
    """The finished task exits 0 and reports all eight gates, in order, as passed."""
    code, verdict = check(passing[strict].restored())
    assert (code, verdict.passed, verdict.warnings) == (PASSED, True, 0)
    assert list(verdict.statuses.items()) == [(gate, "pass") for gate in GATES]


@pytest.mark.parametrize("sabotage", SABOTAGES, ids=lambda row: row.name)
def test_one_sabotage_flips_exactly_its_gates(
    sabotage: Sabotage, passing: dict[bool, Passing]
) -> None:
    """Starting from the PASS, the edit moves the named gates and leaves every other one."""
    project = passing[sabotage.strict].restored()
    sabotage.apply(project)
    code, verdict = check(project)
    failed = "fail" in sabotage.flips.values()
    assert verdict.not_passing == sabotage.flips
    assert (code, verdict.passed) == (FAILED if failed else PASSED, not failed)
    assert verdict.warnings == list(sabotage.flips.values()).count("warn")


def test_every_gate_fails_in_some_row() -> None:
    """A gate that no sabotage fails could stop looking without a test noticing."""
    failing = {gate for row in SABOTAGES for gate, to in row.flips.items() if to == "fail"}
    assert failing == set(GATES)


def test_warnings_alone_pass_unless_strict_is_asked_for(passing: dict[bool, Passing]) -> None:
    """A warning leaves the exit code at 0 and says so in the verdict; `--strict` fails the run.

    The strict JSON carries that verdict too, for a script that reads the report alone.
    """
    project = passing[False].restored()
    write(project, {"README.md": "# calc\n\nMore.\n"})
    plain = specguard(project, "check")
    assert (plain.code, plain.out.splitlines()[-2]) == (PASSED, WARNED)
    (relaxed_code, relaxed), (strict_code, strict) = check(project), check(project, "--strict")
    assert (relaxed_code, relaxed.strict, relaxed.passed) == (PASSED, False, True)
    assert (strict_code, strict.strict, strict.passed) == (FAILED, True, False)
    assert strict.not_passing == relaxed.not_passing == {"touched-files": "warn"}
