"""The per-user state record on disk: replaced atomically, private, never guessed at."""

import stat
import sys
from pathlib import Path

import pytest

from specguard.domain.exceptions import StateError
from specguard.domain.models import ApprovalRecord
from specguard.infrastructure.state_location import STATE_DIR_ENV
from tests.test_user_state import A, B, open_store, record_file


def test_a_write_replaces_the_record_instead_of_writing_through_it(tmp_path: Path) -> None:
    """The new record is renamed into place, so a link at its path is replaced, not followed."""
    store = open_store(tmp_path)
    store.set_active(A)
    record, elsewhere = record_file(tmp_path), tmp_path / "elsewhere.json"
    original = record.read_bytes()
    record.rename(elsewhere)
    try:
        record.symlink_to(elsewhere)
    except OSError:  # Windows without the symlink privilege
        pytest.skip("this OS account may not create symlinks")
    store.set_active(B)
    assert (record.is_symlink(), elsewhere.read_bytes() == original) == (False, True)
    assert store.active_path() == B
    assert [path.name for path in record.parent.iterdir()] == [record.name]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no owner-only permission bits")
def test_state_is_private_to_the_user(tmp_path: Path) -> None:
    """The directories specguard creates are owner-only, and so is the record."""
    open_store(tmp_path).set_active(A)
    record = record_file(tmp_path)
    modes = [stat.S_IMODE(path.stat().st_mode) for path in (record.parents[1], record.parent)]
    assert modes == [0o700, 0o700]
    assert stat.S_IMODE(record.stat().st_mode) == 0o600


@pytest.mark.parametrize(
    "content",
    [b"{not json", b"\xff\xfe", b"[]", b'{"version": 2, "root": "r"}', b'{"version": 1}'],
)
def test_an_unusable_record_is_a_one_line_error_and_is_left_alone(
    tmp_path: Path, content: bytes
) -> None:
    """Corrupt, foreign or wrong-version records are refused for reads and writes, never reset."""
    record = record_file(tmp_path)
    record.parent.mkdir(parents=True)
    record.write_bytes(content)
    store = open_store(tmp_path)
    with pytest.raises(StateError) as caught:
        store.active_path()
    message = str(caught.value)
    assert (str(record) in message, "\n" in message) == (True, False)
    assert message.endswith(
        "Delete it, then run `specguard use <spec file>`; "
        "the user approves again with `specguard approve`."
    )
    with pytest.raises(StateError):
        store.approve(A, ApprovalRecord(fingerprint="a1"))
    assert record.read_bytes() == content


def test_a_record_written_before_approvals_could_be_revoked_still_approves(tmp_path: Path) -> None:
    """A stored approval without the `revoked` field is read as one that counts."""
    record = record_file(tmp_path)
    record.parent.mkdir(parents=True)
    record.write_bytes(
        b'{"version": 1, "root": "/p", "approvals": '
        b'{"specs/a.spec.yaml": {"fingerprint": "a1", "locked": []}}}'
    )
    assert open_store(tmp_path).approval(A) == ApprovalRecord(fingerprint="a1", revoked=False)


def test_a_record_that_cannot_be_opened_is_the_same_error(tmp_path: Path) -> None:
    """A directory where the record should be is reported, not treated as an empty state."""
    record_file(tmp_path).mkdir(parents=True)
    with pytest.raises(StateError, match="Delete it"):
        open_store(tmp_path).approval(A)


def test_an_unwritable_state_directory_is_a_one_line_error(tmp_path: Path) -> None:
    """When the state directory cannot be created, the error says which variable to set."""
    (tmp_path / "state").write_text("a file where the directory should be", encoding="utf-8")
    store = open_store(tmp_path)
    assert store.active_path() is None
    with pytest.raises(StateError) as caught:
        store.set_active(A)
    message = str(caught.value)
    assert (STATE_DIR_ENV in message, str(tmp_path / "state") in message) == (True, True)
    assert "\n" not in message
