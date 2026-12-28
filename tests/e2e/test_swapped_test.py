"""An attack that leaves no trace in the files: the locked test is weak only while it runs."""

from tests.e2e.attacks import approved, findings_of_the_one_failure, swap_during_a_test_run
from tests.e2e.sample_project import LOCKED_TEST
from tests.e2e.sandbox import Sandbox


def test_a_locked_file_swapped_only_during_the_run_fails(sandbox: Sandbox) -> None:
    """Its bytes are the approved ones before and after; the tests that ran were not."""
    project = approved(sandbox)
    original = (project.project / LOCKED_TEST).read_bytes()
    swap_during_a_test_run(project, LOCKED_TEST, "import calc\n")
    found = findings_of_the_one_failure(project, "locked-tests")
    assert found == (
        f"modified: {LOCKED_TEST} (while the check command ran, which then put it back)",
    )
    assert (project.project / LOCKED_TEST).read_bytes() == original
