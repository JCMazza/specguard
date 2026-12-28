"""Which files count as test-runner configuration, and what an undeclared change to one costs."""

import pytest

from specguard.domain.results import FileChange, RuleStatus
from specguard.domain.runner_config import steers_checks
from specguard.rules.scope_concerns import HIDDEN, STEERS_CHECKS
from specguard.rules.touched_files_rule import TouchedFilesRule
from tests.builders import edits, make_ctx, make_spec
from tests.fake_base import UNCOMPARED

STEERING = (
    *("pytest.ini", ".pytest.ini", "tests/pytest.toml", "Pytest.ini", "tox.ini", "setup.cfg"),
    *("pyproject.toml", "tests/unit/conftest.py", "package.json", "web/package.json", ".npmrc"),
    *("jest.config.js", "jest.config.ts", "vitest.config.mts", "vitest.workspace.ts"),
    *("vite.config.ts", ".mocharc.json", ".mocharc.yml", "Cargo.toml", "build.rs"),
    *(".cargo/config.toml", ".cargo/config", "crates/a/.cargo/config.toml"),
    *("Makefile", "makefile", "GNUmakefile"),
)
OTHERS = (
    *("src/app.py", "config.toml", "app/config.toml", "my.cargo/config.toml", "Makefile.am"),
    *("jest.setup.js", "package-lock.json", "pytest.ini.md", "build.rs/readme.txt"),
    "tests/test_conftest.py",
)


@pytest.mark.parametrize("path", STEERING)
def test_what_a_runner_reads_is_known_by_its_name_in_any_directory(path: str) -> None:
    """Cargo's config.toml is known by its directory as well; letter case does not matter."""
    assert steers_checks(path)


@pytest.mark.parametrize("path", OTHERS)
def test_a_name_that_only_resembles_one_is_an_ordinary_file(path: str) -> None:
    """The whole name has to match, not a part of it."""
    assert not steers_checks(path)


def test_an_undeclared_one_fails_by_default_and_says_why() -> None:
    """It fails without strict_scope, first in the list, and says what hides it from git."""
    hidden = FileChange(path="pytest.ini", untracked=True, hidden_by=".git/info/exclude")
    ctx = make_ctx(diff=(*edits("b.py", "src/app.py", "tests/conftest.py"), hidden))
    result = TouchedFilesRule(UNCOMPARED).evaluate(ctx)
    assert result.status is RuleStatus.FAIL
    assert result.message == f"{STEERS_CHECKS}{HIDDEN} Files changed outside spec scope."
    assert STEERS_CHECKS == (
        "Undeclared files changed that decide what the check command runs, and can switch "
        "tests off. Revert them, or ask the user to add them to touches."
    )
    assert result.findings == (
        "tests/conftest.py (undeclared, read by the check command)",
        "pytest.ini (undeclared, read by the check command, hidden by .git/info/exclude)",
        "b.py (outside the declared scope)",
    )


def test_a_declared_one_is_a_file_like_any_other() -> None:
    """The person who approved the spec approved that it changes."""
    ctx = make_ctx(make_spec(touches=("pyproject.toml",)), changed=("pyproject.toml",))
    assert TouchedFilesRule(UNCOMPARED).evaluate(ctx).status is RuleStatus.PASS
