"""The stand-in digest: only a path with nothing at it may have none."""

from pathlib import Path

import pytest

from specguard.infrastructure.stand_in_digest import UNREAD, stand_in_digest


@pytest.mark.parametrize(
    ("refusal", "digest"),
    [
        (PermissionError(13, "Permission denied"), UNREAD),
        (OSError(5, "Input/output error"), UNREAD),
        (FileNotFoundError(2, "No such file or directory"), None),
        (NotADirectoryError(20, "Not a directory"), None),
    ],
    ids=["shut directory", "failing disk", "missing", "under a regular file"],
)
def test_a_path_the_os_will_not_show_is_not_taken_for_an_absent_one(
    refusal: OSError, digest: str | None
) -> None:
    """The refusal is no crash, and no deletion either: only the OS saying 'nothing' is."""

    def refuse(_path: Path) -> Path:
        """Answer as the OS does for a path it will not look up."""
        raise refusal

    assert stand_in_digest(Path("shut/a.locked.test.py"), refuse) == digest


def test_a_path_that_is_no_link_has_the_same_stand_in(tmp_path: Path) -> None:
    """A file that could not be opened and a directory both exist, and neither was read."""
    (tmp_path / "file.py").write_bytes(b"x = 1\n")
    assert [stand_in_digest(path) for path in (tmp_path, tmp_path / "file.py")] == [UNREAD] * 2
    assert stand_in_digest(tmp_path / "file.py" / "below.py") is None
