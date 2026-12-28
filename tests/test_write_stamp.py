"""The stamp tells a file that was rewritten from one that was left alone."""

import os
import sys
from pathlib import Path

import pytest

from specguard.domain.models import ApprovalRecord, LockedFile
from specguard.infrastructure.fs_repository import FsSpecRepository


def test_reading_a_file_leaves_its_stamp_as_it_was(tmp_path: Path) -> None:
    """A test runner reads the locked tests; that is not a change."""
    (tmp_path / "a.py").write_bytes(b"x = 1\n")
    repo = FsSpecRepository(tmp_path)
    stamp = repo.stamp("a.py")
    assert repo.digest("a.py") is not None
    assert (repo.stamp("a.py"), stamp == "") == (stamp, False)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows keeps no change time")
def test_restoring_bytes_and_modification_time_still_shows(tmp_path: Path) -> None:
    """What a program can put back is put back here; the change time is not among it."""
    path = tmp_path / "a.py"
    path.write_bytes(b"x = 1\n")
    repo, times = FsSpecRepository(tmp_path), path.stat()
    stamp = repo.stamp("a.py")
    path.write_bytes(b"x = 2\n")
    path.write_bytes(b"x = 1\n")
    os.utime(path, ns=(times.st_atime_ns, times.st_mtime_ns))
    assert repo.stamp("a.py") != stamp


def test_nothing_there_has_an_empty_stamp(tmp_path: Path) -> None:
    """An absent file or a dangling link is described by its digest alone."""
    assert FsSpecRepository(tmp_path).stamp("gone.py") == ""


def test_an_approval_does_not_record_the_stamp() -> None:
    """It differs on every clone, so a stored one could only mislead."""
    record = ApprovalRecord(fingerprint="f", locked=(LockedFile(path="a", sha256="1", stamp="t"),))
    assert "stamp" not in record.model_dump_json()
