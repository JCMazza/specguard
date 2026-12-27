"""Spec-side domain models: the contract, what agents record against it, and its approval.

Every model is a frozen Pydantic model, so values handed across layers cannot be
mutated after validation. This module is pure data: no I/O, no framework imports.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import Field

from specguard.domain.base import FrozenModel
from specguard.domain.conventions import SLUG_PATTERN
from specguard.domain.invariant import Invariant
from specguard.domain.policy import Policy

MAX_SPEC_LINES = 50


class Mode(StrEnum):
    """Workflow phase, which changes what the verification gates allow.

    AUTHORING lets humans edit locked acceptance tests; IMPLEMENTATION forbids it.
    """

    AUTHORING = "authoring"
    IMPLEMENTATION = "implementation"


class AtomicSpec(FrozenModel):
    """One atomic contract: a single behaviour, its file scope and its proofs.

    Attributes:
        id: Slug identifier (lowercase letters, digits, '-' and '_').
        title: Short human title.
        intent: The single observable behaviour the change must deliver.
        touches: Files the implementation is required to modify.
        invariants: Commands that must succeed once the work is done.
        base_ref: Git ref the working tree is compared against.
        policy: Optional gate settings; defaults are lenient.
    """

    id: str = Field(min_length=1, pattern=SLUG_PATTERN)
    title: str = Field(min_length=1)
    intent: str = Field(min_length=1)
    touches: tuple[str, ...] = Field(min_length=1)
    invariants: tuple[Invariant, ...] = ()
    base_ref: str = "HEAD"
    policy: Policy = Policy()


class LoadedSpec(FrozenModel):
    """A validated spec together with where it came from and its raw size.

    Attributes:
        spec: The parsed contract.
        path: Project-relative path of the spec file.
        line_count: Number of lines in the raw file, used by the line budget.
        fingerprint: SHA-256 of the raw text; approval pins this exact version.
    """

    spec: AtomicSpec
    path: str
    line_count: int = Field(ge=0)
    fingerprint: str = Field(min_length=1)


class Assumption(FrozenModel):
    """An explicit guess an agent made while implementing a spec.

    Attributes:
        spec_id: Spec that was active when the assumption was logged.
        text: The assumption itself.
        logged_at: Timezone-aware timestamp of when it was recorded.
    """

    spec_id: str
    text: str = Field(min_length=1)
    logged_at: datetime


class LockedFile(FrozenModel):
    """A file whose content was pinned when a spec was approved.

    Attributes:
        path: Project-relative posix path.
        sha256: SHA-256 of the file's content at approval time.
    """

    path: str = Field(min_length=1)
    sha256: str = Field(min_length=1)


class ApprovalRecord(FrozenModel):
    """What a human approved for one spec.

    Attributes:
        fingerprint: LoadedSpec.fingerprint of the approved text.
        locked: Files pinned together with the spec; empty when none were.
    """

    fingerprint: str = Field(min_length=1)
    locked: tuple[LockedFile, ...] = ()
