"""What an agent is told about a spec: the contract, where it stands and what to do next."""

from pydantic import Field

from specguard.domain.base import FrozenModel
from specguard.domain.models import AtomicSpec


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
    """

    spec: AtomicSpec
    path: str
    line_count: int = Field(ge=0)
    approved: bool
    next_step: str = Field(min_length=1)
