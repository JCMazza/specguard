"""The format of the record kept for one project in the per-user state directory."""

from typing import Final, Literal

from pydantic import Field

from specguard.domain.base import FrozenModel
from specguard.domain.models import ApprovalRecord

FORMAT_VERSION: Final = 1


class ProjectState(FrozenModel):
    """The record kept for one project.

    Attributes:
        version: Record format; a file in any other format is refused, never guessed at.
        root: Project root the record belongs to; for people, as lookups go by file name.
        active: Project-relative path of the active spec, or None.
        approvals: What was approved, per project-relative spec path.
    """

    version: Literal[1] = FORMAT_VERSION
    root: str
    active: str | None = None
    approvals: dict[str, ApprovalRecord] = Field(default_factory=dict)
