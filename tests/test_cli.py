"""End-to-end CLI happy paths against real git repositories (no mocks)."""

import json
from pathlib import Path

from specguard.adapters.cli import app
from specguard.adapters.cli_support import EXIT_FAILED
from tests.builders import TOML_BASE
from tests.cli_helpers import (
    DONE,
    INTENT,
    RUNNER,
    WIDE,
    init_committed_spec,
    run_as_person,
    run_cli,
)
from tests.conftest import git


def test_init_renders_spec(git_repo: Path) -> None:
    """The init command writes the spec file and renders every declared file."""
    code, out = run_cli(git_repo, "init", "calc", "-t", "calc.py", "-t", "util.py", *INTENT)
    assert code == 0
    assert "spec: calc" in out
    assert "util.py" in out
    assert (git_repo / "specs/calc.spec.yaml").is_file()


def test_full_lifecycle_fail_then_pass(git_repo: Path) -> None:
    """Untouched, then stubbed, then complete work: exit codes 1, 1, 0."""
    init_committed_spec(git_repo)
    code, out = run_cli(git_repo, "check")
    assert (code, "Declared files were not modified" in out) == (EXIT_FAILED, True)
    (git_repo / "calc.py").write_text("def add(a, b):\n    pass  # TODO\n", encoding="utf-8")
    code, out = run_cli(git_repo, "check")
    assert code == EXIT_FAILED
    assert "stub body in add()" in out
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    code, out = run_cli(git_repo, "check")
    assert (code, "VERDICT: PASS with 1 warning(s)" in out) == (0, True)


def test_committed_work_stays_visible_after_init_pins_base(git_repo: Path) -> None:
    """Because init pins the base sha, work the agent commits is still verified."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    git(git_repo, "add", "-A")
    git(git_repo, "commit", "-q", "-m", "agent work")
    code, out = run_cli(git_repo, "check")
    assert (code, "The declared file was modified" in out) == (0, True)


def test_check_json_output_is_machine_readable(git_repo: Path) -> None:
    """--json emits a parseable report including the computed `passed` and `warnings`."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    code, out = run_cli(git_repo, "check", "--json", "--mode", "authoring")
    report = json.loads(out)
    assert code == 0
    assert (report["passed"], report["mode"], len(report["results"])) == (True, "authoring", 8)
    assert report["warnings"] == 1


def test_locked_test_tampering_fails_only_in_implementation_mode(git_repo: Path) -> None:
    """The same locked-test edit fails in implementation mode and passes in authoring mode."""
    init_committed_spec(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    (git_repo / "calc.locked.test.py").write_text("x = 1\n", encoding="utf-8")
    assert run_cli(git_repo, "check", "-m", "implementation")[0] == EXIT_FAILED
    assert run_cli(git_repo, "check", "-m", "authoring")[0] == 0


def test_assumptions_add_and_list(git_repo: Path) -> None:
    """Assumptions start empty, can be added (markup-like text kept literal) and listed."""
    init_committed_spec(git_repo)
    assert "No assumptions logged." in run_cli(git_repo, "assumptions")[1]
    code, out = run_cli(git_repo, "assumptions", "--add", "Ints only [not floats]")
    assert code == 0
    assert "Ints only [not floats]" in out
    assert "Ints only" in run_cli(git_repo, "assumptions")[1]


def test_assumptions_all_lists_every_spec(git_repo: Path) -> None:
    """--all shows assumptions logged against earlier specs too."""
    init_committed_spec(git_repo)
    run_cli(git_repo, "assumptions", "--add", "from calc")
    run_cli(git_repo, "init", "other", "-t", "other.py", *INTENT)
    assert "from calc" not in run_cli(git_repo, "assumptions")[1]
    assert "from calc" in run_cli(git_repo, "assumptions", "--all")[1]


def test_use_and_show(git_repo: Path) -> None:
    """A hand-written TOML spec can be activated with `use` and displayed with `show`."""
    spec = 'id = "t"\ntitle = "Toml spec"\nintent = "I"\ntouches = ["a.py"]\n' + TOML_BASE
    (git_repo / "t.spec.toml").write_text(spec, encoding="utf-8")
    assert "Toml spec" in run_cli(git_repo, "use", "t.spec.toml")[1]
    assert "Toml spec" in run_cli(git_repo, "show")[1]


def test_a_legacy_approval_file_is_called_out_as_ignored(git_repo: Path) -> None:
    """A 0.3 `.specguard/approved` left in the project approves nothing, and `show` says so."""
    init_committed_spec(git_repo)
    assert "ignores" not in run_cli(git_repo, "show")[1]
    (git_repo / ".specguard").mkdir()
    (git_repo / ".specguard" / "approved").write_text("0" * 64 + "\n", encoding="utf-8")
    for command in (("show",), ("approve", "--yes")):
        assert "specguard 0.4 ignores .specguard/approved" in run_as_person(git_repo, *command)[1]


def test_verbose_logs_to_stderr(git_repo: Path) -> None:
    """-v sends debug logs to stderr, keeping stdout for results."""
    init_committed_spec(git_repo)
    result = RUNNER.invoke(app, ["-C", str(git_repo), "-v", "show"], env=WIDE)
    assert result.exit_code == 0
    assert "Loaded spec calc" in result.stderr
