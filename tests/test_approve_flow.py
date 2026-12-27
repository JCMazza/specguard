"""The approval flow on the real CLI: init and use propose, approve decides, done closes."""

import re
from pathlib import Path

import pytest

from specguard.adapters.cli_support import EXIT_DECLINED, HEADLESS_APPROVAL_ENV
from tests.builders import TOML_BASE
from tests.cli_helpers import INTENT, init_committed_spec, run_as_person, run_cli

CALC = "specs/calc.spec.yaml"
INIT = ("init", "calc", "-t", "calc.py", *INTENT, "--check-cmd", "git --version")
REFUSAL = (
    "Approval needs an interactive terminal, and this command has none. A person runs "
    "`specguard approve` directly in a terminal; an agent asks the user to do so."
)
AFTER = re.escape("Tell the agent it is approved. When it reports done, run `specguard check`.")
APPROVED = rf"Approved {re.escape(CALC)} \([0-9a-f]{{12}}\)\. {AFTER}"


def _last_line(output: str) -> str:
    """Return the last line a command printed."""
    return output.rstrip().splitlines()[-1]


def test_init_shows_the_contract_and_the_next_step_but_does_not_approve(git_repo: Path) -> None:
    """Even for a person, init only proposes: the spec stays unapproved until `approve`."""
    code, out = run_as_person(git_repo, *INIT)
    assert (code, "Approval: NOT APPROVED" in out) == (0, True)
    assert _last_line(out) == "Review it, then run `specguard approve`."
    code, out = run_cli(git_repo, "check")
    assert (code, "Invariant commands not run" in out) == (1, True)


def test_use_only_activates(git_repo: Path) -> None:
    """A spec file nobody approved is activated unapproved, whoever runs `use`."""
    spec = 'id = "t"\ntitle = "Toml spec"\nintent = "I"\ntouches = ["a.py"]\n' + TOML_BASE
    (git_repo / "t.spec.toml").write_text(spec, encoding="utf-8")
    code, out = run_as_person(git_repo, "use", "t.spec.toml")
    assert (code, "Approval: NOT APPROVED" in out) == (0, True)
    assert "Approval: NOT APPROVED" in run_as_person(git_repo, "show")[1]


def test_use_keeps_a_stored_approval_only_when_a_person_is_present(git_repo: Path) -> None:
    """Switching back at a terminal needs no second review; from a bare shell it drops it."""
    init_committed_spec(git_repo)
    assert run_cli(git_repo, "init", "other", "-t", "other.py", *INTENT)[0] == 0
    assert "Approval: approved" in run_as_person(git_repo, "use", CALC)[1]
    assert run_cli(git_repo, "use", "specs/other.spec.yaml")[0] == 0
    code, out = run_cli(git_repo, "use", CALC)
    assert (code, "Approval: NOT APPROVED" in out) == (0, True)
    assert _last_line(out).endswith("Ask the user to run `specguard approve`.")
    assert "Approval: NOT APPROVED" in run_as_person(git_repo, "use", CALC)[1]


@pytest.mark.parametrize("flags", [(), ("--yes",)])
def test_approve_refuses_when_no_person_is_present(git_repo: Path, flags: tuple[str, ...]) -> None:
    """Without a terminal the contract is shown, nothing is recorded and the override is unnamed."""
    assert run_cli(git_repo, *INIT)[0] == 0
    code, out = run_cli(git_repo, "approve", *flags)
    assert (code, f"error: {REFUSAL}" in out) == (2, True)
    assert "Approval: NOT APPROVED" in out
    assert (HEADLESS_APPROVAL_ENV in out, "Approve this contract" in out) == (False, False)
    assert "Approval: NOT APPROVED" in run_cli(git_repo, "show")[1]


def test_approve_describes_the_moment_then_what_was_approved(git_repo: Path) -> None:
    """The panel says an answer is awaited, never NOT APPROVED above an Approved line."""
    assert run_cli(git_repo, *INIT)[0] == 0
    code, out = run_as_person(git_repo, "approve", answer="y\n")
    shown, asked, _ = out.partition("Approve this contract, including its commands?")
    assert (code, asked != "", "Approval: waiting for your answer" in shown) == (0, True, True)
    assert "NOT APPROVED" not in out
    assert re.fullmatch(APPROVED, _last_line(out))
    assert "Approval: approved" in run_cli(git_repo, "show")[1]


def test_approve_with_yes_skips_the_question_and_says_so(git_repo: Path) -> None:
    """--yes records without asking, and the panel states that instead of a stale status."""
    assert run_cli(git_repo, *INIT)[0] == 0
    code, out = run_as_person(git_repo, "approve", "--yes")
    assert (code, "Approval: confirmed with --yes" in out) == (0, True)
    assert ("Approve this contract" in out, "NOT APPROVED" in out) == (False, False)


@pytest.mark.parametrize("answer", ["n\n", "\n", ""], ids=["no", "default", "aborted"])
def test_declining_or_aborting_records_nothing_and_says_so(git_repo: Path, answer: str) -> None:
    """A no, an empty answer and a closed prompt all exit 3 with the spec left unapproved."""
    assert run_cli(git_repo, *INIT)[0] == 0
    code, out = run_as_person(git_repo, "approve", answer=answer)
    assert (code, _last_line(out)) == (EXIT_DECLINED, "Not approved. Nothing was recorded.")
    assert "Approval: NOT APPROVED" in run_cli(git_repo, "show")[1]


def test_the_panel_names_the_files_an_approval_locks(git_repo: Path) -> None:
    """Before answering, the person sees which files the approval pins; `show` lists them too."""
    assert run_cli(git_repo, *INIT)[0] == 0
    (git_repo / "calc.locked.test.py").write_text("assert True\n", encoding="utf-8")
    for command in (("approve", "--yes"), ("show",)):
        assert "Locked files (1): calc.locked.test.py" in run_as_person(git_repo, *command)[1]


def test_done_closes_the_spec_and_keeps_its_approval(git_repo: Path) -> None:
    """After done nothing is active, so later work is not checked against a finished spec."""
    init_committed_spec(git_repo)
    assert run_cli(git_repo, "done") == (0, "Closed calc.\n")
    for command in ("check", "show", "done"):
        code, out = run_cli(git_repo, command)
        assert (code, "No active spec" in out) == (2, True)
    assert "Approval: approved" in run_as_person(git_repo, "use", CALC)[1]


def test_done_clears_a_pointer_to_a_spec_file_that_is_gone(git_repo: Path) -> None:
    """A deleted spec file cannot strand its pointer: done names the path and clears it."""
    assert run_cli(git_repo, *INIT)[0] == 0
    (git_repo / CALC).unlink()
    assert run_cli(git_repo, "done") == (0, f"Closed {CALC}.\n")
    assert "No active spec" in run_cli(git_repo, "check")[1]
