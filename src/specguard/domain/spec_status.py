"""What an agent is told: about a spec, and about a guess it has just logged against one."""

from pydantic import Field

from specguard.domain.base import FrozenModel
from specguard.domain.models import Assumption, AtomicSpec


class SpecStatus(FrozenModel):
    """A spec as an agent may see it.

    It carries no fingerprint: that digest is all an approval records, so an agent
    that was handed it could write the approval itself.

    Attributes:
        spec: The parsed contract.
        path: Project-relative path of the spec file, to show the user.
        line_count: Number of lines in the raw file.
        approved: Whether the user approved exactly the text the file has now.
        next_step: What the agent should do now, given `approved`.
        assumptions: What has been logged against the spec so far, oldest first, so that
            an agent need not read the log file.
        assumption_log_error: Why `assumptions` is empty although the log may hold
            entries: the one-line reason the log could not be read. Otherwise None.
    """

    spec: AtomicSpec
    path: str
    line_count: int = Field(ge=0)
    approved: bool
    next_step: str = Field(min_length=1)
    assumptions: tuple[Assumption, ...]
    assumption_log_error: str | None


class AssumptionReceipt(FrozenModel):
    """The answer to logging an assumption.

    Attributes:
        assumption: The record as it was stored.
        logged_for_spec: How many assumptions its spec has now, this one included.
    """

    assumption: Assumption
    logged_for_spec: int = Field(ge=1)
