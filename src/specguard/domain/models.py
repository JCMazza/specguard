"""Spec-side domain models: the contract, what agents record against it, and its approval.

Every model is frozen, so a value handed across layers cannot be mutated after validation.
"""

from collections.abc import Mapping
from enum import StrEnum
from typing import cast

from pydantic import AwareDatetime, Field, model_validator

from specguard.domain.base import FrozenModel
from specguard.domain.commit_id import CommitId
from specguard.domain.conventions import SLUG_PATTERN
from specguard.domain.invariant import Invariant
from specguard.domain.logged_text import LoggedText
from specguard.domain.policy import Policy
from specguard.domain.touch_path import TouchPath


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
        touches: Files the implementation is required to modify, as git lists them.
        invariants: Commands that must succeed once the work is done.
        base_ref: Full id of the commit the working tree is compared against. Required,
            and never a ref: a branch or HEAD would move once the work is committed.
        policy: Optional gate settings; defaults are lenient.
    """

    id: str = Field(min_length=1, pattern=SLUG_PATTERN)
    title: str = Field(min_length=1)
    intent: str = Field(min_length=1)
    touches: tuple[TouchPath, ...] = Field(min_length=1)
    invariants: tuple[Invariant, ...] = ()
    base_ref: CommitId
    policy: Policy = Policy()

    @model_validator(mode="before")
    @classmethod
    def _missing_base_ref_is_unpinned(cls, data: object) -> object:
        """Read an absent base_ref as an empty one, so that its error says how to pin it."""
        if not isinstance(data, Mapping):
            return data
        fields = cast("Mapping[str, object]", data)
        return fields if "base_ref" in fields else {**fields, "base_ref": ""}


class LoadedSpec(FrozenModel):
    """A validated spec together with where it came from and its raw size.

    Attributes:
        spec: The parsed contract.
        path: Project-relative path of the spec file.
        line_count: Number of lines in the raw file, used by the size budget.
        char_count: Number of characters in the raw file, the budget's second bound.
        fingerprint: SHA-256 of the raw text; approval pins this exact version.
    """

    spec: AtomicSpec
    path: str
    line_count: int = Field(ge=0)
    char_count: int = Field(ge=0)
    fingerprint: str = Field(min_length=1)


class Assumption(FrozenModel):
    """An explicit guess an agent made while implementing a spec.

    Attributes:
        spec_id: Id of the spec that was active when the assumption was logged.
        text: The assumption itself: not blank, at most MAX_ASSUMPTION_CHARS characters.
        logged_at: Timezone-aware timestamp of when it was recorded.
    """

    spec_id: str = Field(min_length=1, pattern=SLUG_PATTERN)
    text: LoggedText
    logged_at: AwareDatetime


class LockedFile(FrozenModel):
    """A file whose content is pinned: its project-relative posix path and its SHA-256.

    `stamp` is FileDigestPort.stamp at that moment. It is compared within one check only,
    so an approval does not record it.
    """

    path: str = Field(min_length=1)
    sha256: str = Field(min_length=1)
    stamp: str = Field(default="", exclude=True)


class ApprovalRecord(FrozenModel):
    """What a human approved for one spec.

    Attributes:
        fingerprint: LoadedSpec.fingerprint of the approved text.
        locked: Files pinned together with the spec; empty when none were.
        hidden: FileChange.pin of each file that was hidden from git at that moment.
        revoked: True once it approves nothing; `locked` is then kept only to compare with.
    """

    fingerprint: str = Field(min_length=1)
    locked: tuple[LockedFile, ...] = ()
    hidden: tuple[LockedFile, ...] = ()
    revoked: bool = False
