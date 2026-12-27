"""The per-user state store: a pointer and per-spec approvals, one record per project."""

import json
from pathlib import Path

from specguard.domain.models import ApprovalRecord, LockedFile
from specguard.domain.state_ports import ApprovalStorePort
from specguard.infrastructure.state_location import project_key
from specguard.infrastructure.user_state import UserStateStore

A, B = "specs/a.spec.yaml", "specs/b.spec.yaml"


def open_store(tmp_path: Path, project: str = "project") -> ApprovalStorePort:
    """Open the store for a project root under tmp_path, sharing one state directory."""
    return UserStateStore(tmp_path / "state", tmp_path / project)


def record_file(tmp_path: Path, project: str = "project") -> Path:
    """Return where that project's record is kept."""
    key = project_key((tmp_path / project).resolve())
    return tmp_path / "state" / "projects" / f"{key}.json"


def test_a_missing_record_means_no_state(tmp_path: Path) -> None:
    """A project never seen before has no active spec and no approvals; reading creates nothing."""
    store = open_store(tmp_path)
    assert (store.active_path(), store.approval(A)) == (None, None)
    assert not (tmp_path / "state").exists()


def test_the_pointer_is_set_read_back_and_cleared(tmp_path: Path) -> None:
    """The active path survives a new store instance, and clearing it keeps approvals."""
    store = open_store(tmp_path)
    store.set_active(A)
    store.approve(A, ApprovalRecord(fingerprint="one"))
    assert open_store(tmp_path).active_path() == A
    store.clear_active()
    reopened = open_store(tmp_path)
    assert (reopened.active_path(), reopened.approval(A)) == (
        None,
        ApprovalRecord(fingerprint="one"),
    )


def test_approving_another_spec_keeps_earlier_approvals(tmp_path: Path) -> None:
    """Each spec path has its own approval; approving again replaces only that path's."""
    store = open_store(tmp_path)
    pinned = ApprovalRecord(fingerprint="b1", locked=(LockedFile(path="t.py", sha256="s"),))
    store.approve(A, ApprovalRecord(fingerprint="a1"))
    store.approve(B, pinned)
    store.approve(A, ApprovalRecord(fingerprint="a2"))
    reopened = open_store(tmp_path)
    assert reopened.approval(A) == ApprovalRecord(fingerprint="a2")
    assert reopened.approval(B) == pinned


def test_two_project_roots_do_not_share_state(tmp_path: Path) -> None:
    """Each root has its own record file, and writes leave no temp files beside them."""
    one, two = open_store(tmp_path, "one"), open_store(tmp_path, "two")
    one.set_active(A)
    one.approve(A, ApprovalRecord(fingerprint="a1"))
    assert (two.active_path(), two.approval(A)) == (None, None)
    two.set_active(B)
    assert one.active_path() == A
    kept = sorted(path.name for path in (tmp_path / "state" / "projects").iterdir())
    assert kept == sorted(record_file(tmp_path, name).name for name in ("one", "two"))


def test_the_record_is_plain_json_that_names_its_project(tmp_path: Path) -> None:
    """A person can open the record and see which project and which approvals it holds."""
    store = open_store(tmp_path)
    store.set_active(A)
    store.approve(A, ApprovalRecord(fingerprint="a1"))
    raw = record_file(tmp_path).read_bytes()
    assert json.loads(raw) == {
        "version": 1,
        "root": str((tmp_path / "project").resolve()),
        "active": A,
        "approvals": {A: {"fingerprint": "a1", "locked": []}},
    }
    assert (raw.endswith(b"}\n"), b"\r" in raw) == (True, False)
