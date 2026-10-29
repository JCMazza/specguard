"""Builders for valid domain objects, so each test states only what it cares about."""

from collections.abc import Sequence

from specguard.domain.models import AtomicSpec, Invariant, LoadedSpec, Mode
from specguard.domain.results import FileChange, VerificationContext

SPEC_PATH = "specs/demo.spec.yaml"
FINGERPRINT = "demo-fingerprint"


def make_spec(
    touches: Sequence[str] = ("src/app.py",),
    invariants: Sequence[Invariant] = (),
    spec_id: str = "demo",
) -> AtomicSpec:
    """Build a valid spec that touches src/app.py and declares no invariants by default."""
    return AtomicSpec(
        id=spec_id,
        title="Demo",
        intent="Do one thing.",
        touches=tuple(touches),
        invariants=tuple(invariants),
    )


def make_loaded(spec: AtomicSpec | None = None, line_count: int = 10) -> LoadedSpec:
    """Wrap a spec (default: make_spec()) as if loaded from SPEC_PATH."""
    spec = spec or make_spec()
    return LoadedSpec(spec=spec, path=SPEC_PATH, line_count=line_count, fingerprint=FINGERPRINT)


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
) -> VerificationContext:
    """Build a verification context; `changed` paths become one-line edits unless diff is given."""
    loaded = make_loaded(spec, line_count)
    changes = tuple(diff) if diff is not None else edits(*changed)
    return VerificationContext(loaded=loaded, diff=changes, mode=mode, approved=approved)
