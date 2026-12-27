"""Digests of project files: the bytes on disk, and a stand-in for what exists unread."""

import hashlib
from pathlib import Path

import pytest

from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.stand_in_digest import UNREAD


def _sha(data: bytes) -> str:
    """Return the SHA-256 of data as `sha256sum` would print it."""
    return hashlib.sha256(data).hexdigest()


def _link(link: Path, target: Path) -> None:
    """Create a symlink, skipping the test where the OS account may not."""
    try:
        link.symlink_to(target, target_is_directory=target.is_dir())
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")


@pytest.mark.parametrize(
    "data",
    [b"x = 1\n", b"x = 1\r\n", b"\xef\xbb\xbfx = 1\n", b"# caf\xe9\n", b"\x00\x01\xff", b""],
    ids=["text", "crlf", "bom", "latin-1", "binary", "empty"],
)
def test_a_file_is_digested_by_its_bytes_whatever_they_encode(tmp_path: Path, data: bytes) -> None:
    """Nothing is decoded or normalised, so no content is beyond the reach of a lock."""
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "file.bin").write_bytes(data)
    assert FsSpecRepository(tmp_path).digest("pkg/file.bin") == _sha(data)


@pytest.mark.parametrize("path", ["gone.py", "no/such/dir/gone.py", "file.py/gone.py"])
def test_a_path_with_nothing_at_it_has_no_digest(tmp_path: Path, path: str) -> None:
    """None means absent and nothing else: that is how a deleted locked file is told apart."""
    (tmp_path / "file.py").write_bytes(b"")
    assert FsSpecRepository(tmp_path).digest(path) is None


def test_a_directory_has_a_digest_although_it_has_no_bytes(tmp_path: Path) -> None:
    """Git lists a submodule as one path; it exists, so a snapshot must not lose it."""
    for name in ("vendored", "other"):
        (tmp_path / name).mkdir()
    repo = FsSpecRepository(tmp_path)
    digest = repo.digest("vendored")
    assert digest is not None
    assert digest == repo.digest("other")
    assert digest != _sha(b"")


def test_a_link_leaving_the_root_is_digested_by_where_it_points(tmp_path: Path) -> None:
    """What lies outside the project is never read, but the link itself cannot hide."""
    root, outside = tmp_path / "project", tmp_path / "outside"
    for directory in (root, outside):
        directory.mkdir()
    (outside / "a.py").write_bytes(b"a\n")
    (outside / "b.py").write_bytes(b"a\n")
    _link(root / "conftest.py", outside / "a.py")
    repo = FsSpecRepository(root)
    first = repo.digest("conftest.py")
    (outside / "a.py").write_bytes(b"edited\n")
    assert first is not None
    assert first not in {_sha(b"a\n"), _sha(b"edited\n")}
    assert repo.digest("conftest.py") == first
    (root / "conftest.py").unlink()
    _link(root / "conftest.py", outside / "b.py")
    assert repo.digest("conftest.py") not in {None, first}


def test_a_link_inside_the_root_is_digested_by_the_file_it_names(tmp_path: Path) -> None:
    """A link to a project file is that file's content; a link to nothing is still a link."""
    (tmp_path / "real.py").write_bytes(b"x = 1\n")
    _link(tmp_path / "alias.py", tmp_path / "real.py")
    _link(tmp_path / "dangling.py", tmp_path / "missing.py")
    repo = FsSpecRepository(tmp_path)
    assert repo.digest("alias.py") == _sha(b"x = 1\n")
    assert repo.digest("dangling.py") not in {None, repo.digest("gone.py")}


def test_a_path_anchored_outside_the_root_gets_a_stand_in_unseen(tmp_path: Path) -> None:
    """Nothing is asked about such a path (on Windows a lookup alone contacts a UNC host).

    It still has a digest, so a snapshot cannot lose a listed path of this kind.
    """
    root = tmp_path / "project"
    root.mkdir()
    (tmp_path / "outside.py").write_bytes(b"x = 1\n")
    repo = FsSpecRepository(root)
    assert repo.digest(str(tmp_path / "outside.py")) == UNREAD
    assert repo.digest(str(tmp_path / "missing.py")) == UNREAD
