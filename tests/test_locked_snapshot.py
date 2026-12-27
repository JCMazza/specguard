"""LockedSnapshotService: which files a spec's patterns lock, and how their content is pinned."""

import hashlib

import pytest

from specguard.domain.models import LockedFile
from specguard.domain.policy import DEFAULT_LOCKED_PATTERNS
from specguard.services.locked_snapshot import LockedSnapshotService
from tests.fake_runners import FakeRepoScanner
from tests.fakes import FakeRepository

DEFAULT, GO = DEFAULT_LOCKED_PATTERNS


def _sha(text: str) -> str:
    """Return the SHA-256 the snapshot records for a file with this text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _snapshot(files: dict[str, str], *patterns: str) -> tuple[LockedFile, ...]:
    """Take the snapshot of a project that holds exactly files, listed in scanner order."""
    service = LockedSnapshotService(FakeRepoScanner(tuple(files)), FakeRepository(files))
    return service.snapshot(patterns)


def test_every_matching_file_is_pinned_by_its_content_sorted_by_path() -> None:
    """Files that match any pattern are returned with their own hash; the rest are not."""
    files = {
        "tests/b.locked.test.ts": "expect(1)\n",
        "src/app.py": "x = 1\n",
        "a.locked.test.py": "assert True\n",
        "conftest.py": "",
    }
    assert _snapshot(files, DEFAULT, "conftest.py") == (
        LockedFile(path="a.locked.test.py", sha256=_sha("assert True\n")),
        LockedFile(path="conftest.py", sha256=_sha("")),
        LockedFile(path="tests/b.locked.test.ts", sha256=_sha("expect(1)\n")),
    )


@pytest.mark.parametrize(
    ("pattern", "path", "locked"),
    [
        (DEFAULT, "deep/dir/login.locked.test.py", True),
        (GO, "pkg/login_locked_test.go", True),
        (GO, "pkg/login_locked_test.go.md", False),
        (DEFAULT, "x.locked.test.d/impl.py", False),
        (DEFAULT, "tests/Login.Locked.Test.py", False),
        ("*.Locked.Test.*", "tests/Login.Locked.Test.py", True),
        ("conftest.py", "tests/unit/conftest.py", True),
        ("tests/conftest.py", "tests/conftest.py", True),
        ("tests/conftest.py", "conftest.py", False),
        ("tests/conftest.py", "pkg/tests/conftest.py", False),
        ("tests/acceptance/*", "tests/acceptance/test_login.py", True),
        ("tests/acceptance/*", "tests/acceptance/api/test_orders.py", True),
        ("tests/acceptance/*", "tests/unit/test_login.py", False),
        ("Tests/acceptance/*", "tests/acceptance/test_login.py", False),
    ],
)
def test_a_pattern_matches_the_file_name_or_with_a_slash_the_path(
    pattern: str, path: str, locked: bool
) -> None:
    """Names match at any depth, a pattern with '/' matches the whole path; case always counts."""
    assert bool(_snapshot({path: "x"}, pattern)) is locked


def test_a_spec_without_patterns_locks_nothing() -> None:
    """An emptied locked_patterns yields an empty snapshot, whatever the project holds."""
    assert _snapshot({"a.locked.test.py": "x"}) == ()


def test_a_listed_file_that_is_absent_is_left_out() -> None:
    """Git still lists a file deleted from the working tree; it must not count as present."""
    scanner = FakeRepoScanner(("gone.locked.test.py", "kept.locked.test.py"))
    service = LockedSnapshotService(scanner, FakeRepository({"kept.locked.test.py": "x"}))
    assert [file.path for file in service.snapshot((DEFAULT,))] == ["kept.locked.test.py"]
