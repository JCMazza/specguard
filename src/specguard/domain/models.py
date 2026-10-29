"""Frozen domain models. Pure data: no I/O, no framework imports."""

import shlex
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

MAX_SPEC_LINES = 50


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Mode(StrEnum):
    AUTHORING = "authoring"
    IMPLEMENTATION = "implementation"


class RuleStatus(StrEnum):
    PASS = "pass"  # noqa: S105 - status label, not a credential
    WARN = "warn"
    FAIL = "fail"


class Invariant(_Frozen):
    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    command: str = Field(min_length=1)

    @field_validator("command")
    @classmethod
    def _command_is_parsable(cls, value: str) -> str:
        if not shlex.split(value):
            msg = "invariant command must contain at least one token"
            raise ValueError(msg)
        return value

    @property
    def argv(self) -> tuple[str, ...]:
        return tuple(shlex.split(self.command))


class AtomicSpec(_Frozen):
    id: str = Field(min_length=1, pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1)
    intent: str = Field(min_length=1)
    touches: tuple[str, ...] = Field(min_length=1)
    invariants: tuple[Invariant, ...] = ()
    base_ref: str = "HEAD"


class LoadedSpec(_Frozen):
    spec: AtomicSpec
    path: str
    line_count: int = Field(ge=0)


class Assumption(_Frozen):
    spec_id: str
    text: str = Field(min_length=1)
    logged_at: datetime


class CommandResult(_Frozen):
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out


class VerificationContext(_Frozen):
    loaded: LoadedSpec
    changed_files: tuple[str, ...]
    mode: Mode


class RuleResult(_Frozen):
    rule_id: str
    status: RuleStatus
    message: str
    findings: tuple[str, ...] = ()


class VerificationReport(_Frozen):
    spec_id: str
    mode: Mode
    results: tuple[RuleResult, ...]

    @computed_field
    @property
    def passed(self) -> bool:
        return all(r.status is not RuleStatus.FAIL for r in self.results)
