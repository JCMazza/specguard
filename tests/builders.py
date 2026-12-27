"""Builders for valid domain objects, so each test states only what it cares about."""

from collections.abc import Sequence

from specguard.domain.models import (
    ApprovalRecord,
    AtomicSpec,
    Invariant,
    LoadedSpec,
    LockedFile,
    Mode,
)
from specguard.domain.results import FileChange, VerificationContext
from specguard.services.spec_draft import SpecDraft
from tests.fake_runners import HEAD_SHA

SPEC_PATH = "specs/demo.spec.yaml"
FINGERPRINT = "demo-fingerprint"
# The line that pins a hand-written spec, to append to its other fields.
YAML_BASE = f"base_ref: {HEAD_SHA}\n"
TOML_BASE = f'base_ref = "{HEAD_SHA}"\n'


def make_spec(
    touches: Sequence[str] = ("src/app.py",),
    invariants: Sequence[Invariant] = (),
    spec_id: str = "demo",
    base_ref: str = HEAD_SHA,
) -> AtomicSpec:
    """Build a valid spec: it touches src/app.py, has no invariants and starts at HEAD_SHA."""
    return AtomicSpec(
        id=spec_id,
        title="Demo",
        intent="Do one thing.",
        touches=tuple(touches),
        invariants=tuple(invariants),
        base_ref=base_ref,
    )


def make_draft(
    spec_id: str = "x",
    touches: Sequence[str] = ("a.py",),
    check_cmd: str = "pytest -q",
    *,
    title: str | None = None,
    intent: str = "Do one thing.",
    base: str = "HEAD",
) -> SpecDraft:
    """Build a valid draft for spec 'x' touching a.py; every field can be overridden."""
    return SpecDraft(
        spec_id=spec_id, touches=touches, intent=intent, check_cmd=check_cmd, title=title, base=base
    )


def make_loaded(
    spec: AtomicSpec | None = None, line_count: int = 10, char_count: int = 400
) -> LoadedSpec:
    """Wrap a spec (default: make_spec()) as if loaded from SPEC_PATH."""
    return LoadedSpec(
        spec=spec or make_spec(),
        path=SPEC_PATH,
        line_count=line_count,
        char_count=char_count,
        fingerprint=FINGERPRINT,
    )


def edits(*paths: str) -> tuple[FileChange, ...]:
    """Describe each path as a tracked one-line edit."""
    return tuple(FileChange(path=path, added=1) for path in paths)


def make_ctx(
    spec: AtomicSpec | None = None,
    changed: Sequence[str] = (),
    mode: Mode = Mode.IMPLEMENTATION,
    line_count: int = 10,
    diff: Sequence[FileChange] | None = None,
    *,
    approved: bool = True,
    locked: Sequence[LockedFile] = (),
    char_count: int = 400,
) -> VerificationContext:
    """Build a verification context; `changed` paths become one-line edits unless diff is given.

    The spec is approved, with `locked` as the snapshot its approval recorded, unless
    approved is False.
    """
    loaded = make_loaded(spec, line_count, char_count)
    changes = tuple(diff) if diff is not None else edits(*changed)
    approval = ApprovalRecord(fingerprint=FINGERPRINT, locked=tuple(locked)) if approved else None
    return VerificationContext(loaded=loaded, diff=changes, mode=mode, approval=approval)
