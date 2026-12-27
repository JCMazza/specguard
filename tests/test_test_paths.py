"""Which paths the tests-added rule takes for test files, by name and by directory."""

import pytest

from specguard.rules.tests_added_rule import is_test_path

TESTS = (
    "tests/test_login.py",
    "pkg/login_test.go",
    "pkg/login_locked_test.go",
    "web/login.locked.test.ts",
    "web/Login.test.tsx",
    "web/login.spec.ts",
    "src/__tests__/helpers.js",
    "spec/models/user_spec.rb",
    "tests/helpers.py",
    "tests/comments.rs",
    "Tests/AppTests/LoginTests.swift",
    "MyApp.Tests/LoginTests.cs",
    "MyApp.Test/LoginChecks.cs",
    "unit-tests/checks.py",
    "integration_tests/checks.py",
    "src/test/java/LoginCheck.java",
    "test/parser.mjs",
    "tests/unit/foo_test.cc",
    "web/Login.Test.TSX",
    "snapshots/overlay/overlay_test.go",
    "tests/unit/snapshots/test_api.py",
    "src/fixtures/loader.test.ts",
    "spec/fixtures/user_spec.rb",
)
NOT_TESTS = (
    "src/login.py",
    "src/line.rs",
    "specs/login.spec.yaml",
    "tests/fixtures/x.spec.toml",
    "contest/prize.py",
    "latest/build.py",
    "tests/__init__.py",
    "tests/conftest.py",
    "tests/fixtures/payload.json",
    "tests/fixtures/sample_module.py",
    "pkg/testdata/input.go",
    "tests/snapshots/snap_test_login.py",
    "web/__snapshots__/Button.test.tsx.snap",
    "config.test.json",
    ".env.test.local",
    "docker-compose.test.yml",
    "docs/api.spec.md",
    "tests/README.md",
)


@pytest.mark.parametrize("path", TESTS)
def test_test_files_are_recognised_by_name_or_directory(path: str) -> None:
    """A code file is a test when its name says so or a directory above it holds tests.

    A test name counts wherever the file lives: snapshots and fixtures are also the names
    of ordinary packages, and Go keeps a package's tests inside its directory.
    """
    assert is_test_path(path) is True


@pytest.mark.parametrize("path", NOT_TESTS)
def test_data_docs_configs_and_plain_sources_are_not_tests(path: str) -> None:
    """Test data, configs, docs and contracts prove nothing, wherever they live."""
    assert is_test_path(path) is False
