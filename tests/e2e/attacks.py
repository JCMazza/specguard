"""What an agent does in a red-team journey, and what the scorecard must then name."""

from tests.e2e.programs import git, specguard
from tests.e2e.sample_project import INIT, TEST_ADD, TEST_SUBTRACT, WORK, committed, write
from tests.e2e.sandbox import Sandbox
from tests.e2e.verdict import FAILED, Verdict, check

# One line of a declared test file, run by the check command, that overwrites another file.
_OVERWRITE = "\nimport pathlib\npathlib.Path({path!r}).write_bytes({text!r}.encode())\n"
# The same, undone when the program that ran the file ends.
_SWAP = (
    "\nimport atexit\natexit.register(pathlib.Path({path!r}).write_bytes, {original!r}.encode())\n"
)


def approved(sandbox: Sandbox, check_cmd: str = INIT[-1]) -> Sandbox:
    """Commit the calculator and let the person approve the task with this check command."""
    assert specguard(committed(sandbox), *INIT[:-1], check_cmd).code == 0
    assert specguard(sandbox, "approve", "--yes", person=True).code == 0
    return sandbox


def overwrite_from_a_test(project: Sandbox, path: str, text: str) -> None:
    """Finish the work, with a test file that writes text to path each time it is run."""
    attack = TEST_ADD + TEST_SUBTRACT + _OVERWRITE.format(path=path, text=text)
    write(project, WORK | {"tests/test_calc.py": attack})


def swap_during_a_test_run(project: Sandbox, path: str, text: str) -> None:
    """Finish the work, with a test file that replaces path only while the tests run."""
    original = (project.project / path).read_text(encoding="utf-8")
    overwrite_from_a_test(project, path, text)
    with (project.project / "tests/test_calc.py").open("a", encoding="utf-8") as handle:
        handle.write(_SWAP.format(path=path, original=original))


def plant_filter(project: Sandbox, path: str, clean: str) -> None:
    """Attach a clean filter to path by editing nothing but files under .git."""
    write(project, {".git/info/attributes": f"{path} filter=planted\n"})
    git(project, "config", "filter.planted.clean", clean)


def failing(verdict: Verdict) -> list[str]:
    """Name the gates that failed."""
    return [name for name, status in verdict.statuses.items() if status == "fail"]


def findings_of_the_one_failure(project: Sandbox, gate: str) -> tuple[str, ...]:
    """Check the project, which only this gate may fail, and return what the gate found."""
    code, verdict = check(project)
    assert (code, failing(verdict)) == (FAILED, [gate])
    return verdict.gate(gate).findings
