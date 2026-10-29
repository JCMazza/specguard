"""End-to-end CLI tests against real git repositories (no mocks)."""

import json
from pathlib import Path

from typer.testing import CliRunner

from specguard.adapters.cli import EXIT_ERROR, EXIT_FAILED, app
from tests.conftest import git

RUNNER = CliRunner()
WIDE = {"COLUMNS": "200"}
DONE = "def add(a: int, b: int) -> int:\n    return a + b\n"


def _run(root: Path, *args: str) -> tuple[int, str]:
    result = RUNNER.invoke(app, ["-C", str(root), *args], env=WIDE)
    return result.exit_code, result.output


def _init(root: Path) -> None:
    code, _ = _run(root, "init", "calc", "-t", "calc.py", "--check-cmd", "git --version")
    assert code == 0
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "spec")


def test_init_renders_spec_and_defaults_title(git_repo: Path) -> None:
    code, out = _run(git_repo, "init", "calc", "-t", "calc.py", "-t", "util.py")
    assert code == 0
    assert "spec: calc" in out
    assert "util.py" in out
    assert (git_repo / "specs/calc.spec.yaml").is_file()


def test_full_lifecycle_fail_then_pass(git_repo: Path) -> None:
    _init(git_repo)
    code, out = _run(git_repo, "check")
    assert (code, "Declared files were not modified" in out) == (EXIT_FAILED, True)
    (git_repo / "calc.py").write_text("def add(a, b):\n    pass  # TODO\n", encoding="utf-8")
    code, out = _run(git_repo, "check")
    assert code == EXIT_FAILED
    assert "stub body in add()" in out
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    code, out = _run(git_repo, "check")
    assert (code, "VERDICT: PASS" in out) == (0, True)


def test_check_json_output_is_machine_readable(git_repo: Path) -> None:
    _init(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    code, out = _run(git_repo, "check", "--json", "--mode", "authoring")
    report = json.loads(out)
    assert code == 0
    assert (report["passed"], report["mode"], len(report["results"])) == (True, "authoring", 5)


def test_locked_test_tampering_fails_only_in_implementation_mode(git_repo: Path) -> None:
    _init(git_repo)
    (git_repo / "calc.py").write_text(DONE, encoding="utf-8")
    (git_repo / "calc.locked.test.py").write_text("x = 1\n", encoding="utf-8")
    assert _run(git_repo, "check", "-m", "implementation")[0] == EXIT_FAILED
    assert _run(git_repo, "check", "-m", "authoring")[0] == 0


def test_check_without_initial_commit_is_a_clean_error(empty_git_repo: Path) -> None:
    assert _run(empty_git_repo, "init", "calc", "-t", "calc.py")[0] == 0
    code, out = _run(empty_git_repo, "check")
    assert code == EXIT_ERROR
    assert "initial commit" in out


def test_assumptions_add_and_list(git_repo: Path) -> None:
    _init(git_repo)
    assert "No assumptions logged." in _run(git_repo, "assumptions")[1]
    code, out = _run(git_repo, "assumptions", "--add", "Ints only [not floats]")
    assert code == 0
    assert "Ints only [not floats]" in out
    assert "Ints only" in _run(git_repo, "assumptions")[1]
    assert _run(git_repo, "assumptions", "-a", "   ")[0] == EXIT_ERROR


def test_use_and_show(git_repo: Path) -> None:
    spec = 'id = "t"\ntitle = "Toml spec"\nintent = "I"\ntouches = ["a.py"]\n'
    (git_repo / "t.spec.toml").write_text(spec, encoding="utf-8")
    assert "Toml spec" in _run(git_repo, "use", "t.spec.toml")[1]
    assert "Toml spec" in _run(git_repo, "show")[1]


def test_expected_errors_exit_2_without_traceback(git_repo: Path) -> None:
    for args in (
        ("show",),
        ("check",),
        ("use", "missing.spec.yaml"),
        ("init", "Bad Id", "-t", "a"),
    ):
        code, out = _run(git_repo, *args)
        assert code == EXIT_ERROR
        assert "error:" in out
        assert "Traceback" not in out


def test_usage_errors(tmp_path: Path) -> None:
    assert RUNNER.invoke(app, ["-C", str(tmp_path / "missing"), "show"]).exit_code == EXIT_ERROR
    assert RUNNER.invoke(app, ["-C", str(tmp_path), "init", "x"]).exit_code == EXIT_ERROR
    assert RUNNER.invoke(app, []).exit_code == EXIT_ERROR


def test_verbose_logs_to_stderr(git_repo: Path) -> None:
    _init(git_repo)
    result = RUNNER.invoke(app, ["-C", str(git_repo), "-v", "show"], env=WIDE)
    assert result.exit_code == 0
    assert "Loaded active spec calc" in result.stderr
