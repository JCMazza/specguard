"""Builders for valid domain objects used across tests."""

from collections.abc import Sequence

from specguard.domain.models import (
    AtomicSpec,
    Invariant,
    LoadedSpec,
    Mode,
    VerificationContext,
)

SPEC_PATH = "specs/demo.spec.yaml"


def make_spec(
    touches: Sequence[str] = ("src/app.py",),
    invariants: Sequence[Invariant] = (),
    spec_id: str = "demo",
) -> AtomicSpec:
    return AtomicSpec(
        id=spec_id,
        title="Demo",
        intent="Do one thing.",
        touches=tuple(touches),
        invariants=tuple(invariants),
    )


def make_loaded(spec: AtomicSpec | None = None, line_count: int = 10) -> LoadedSpec:
    return LoadedSpec(spec=spec or make_spec(), path=SPEC_PATH, line_count=line_count)


def make_ctx(
    spec: AtomicSpec | None = None,
    changed: Sequence[str] = (),
    mode: Mode = Mode.IMPLEMENTATION,
    line_count: int = 10,
) -> VerificationContext:
    loaded = make_loaded(spec, line_count)
    return VerificationContext(loaded=loaded, changed_files=tuple(changed), mode=mode)
