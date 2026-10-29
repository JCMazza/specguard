"""Spec-side domain models: the atomic contract and what agents record against it.

Every model is a frozen Pydantic model, so values handed across layers cannot be
mutated after validation. This module is pure data: no I/O, no framework imports.
"""

import shlex
from datetime import datetime
from enum import StrEnum

from pydantic import Field, field_validator

from specguard.domain.base import FrozenModel
from specguard.domain.policy import Policy

MAX_SPEC_LINES = 50


class Mode(StrEnum):
    """Workflow phase, which changes what the verification gates allow.

    AUTHORING lets humans edit locked acceptance tests; IMPLEMENTATION forbids it.
    """

    AUTHORING = "authoring"
    IMPLEMENTATION = "implementation"


class Invariant(FrozenModel):
    """A behavioural guarantee proven by running a deterministic command.

    Attributes:
        id: Short identifier shown in reports.
        description: Human-readable statement of the guarantee.
        command: Shell-style command line; executed without a shell.
    """

    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    command: str = Field(min_length=1)

    @field_validator("command")
    @classmethod
    def _command_is_parsable(cls, value: str) -> str:
        """Reject commands that are blank or have unbalanced quotes."""
        if not shlex.split(value):
            msg = "invariant command must contain at least one token"
            raise ValueError(msg)
        return value

    @property
    def argv(self) -> tuple[str, ...]:
        """Return the command split into an argument vector, honouring quotes."""
        return tuple(shlex.split(self.command))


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

    id: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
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
