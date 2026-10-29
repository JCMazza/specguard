"""Input for creating a spec: what a human or agent asks `init` to produce."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import AtomicSpec, Invariant

DEFAULT_INTENT = "Describe the single observable behaviour this change delivers."


@dataclass(frozen=True)
class SpecDraft:
    """Unvalidated request to create a spec.

    Attributes:
        spec_id: Slug id; also names the file.
        touches: Files the implementation must modify.
        check_cmd: Command for the starter invariant.
        title: Human title (defaults to the id).
        intent: The behaviour to deliver, e.g. the failure invariant chosen in triage
            (defaults to a placeholder the author should replace).
        base: Ref whose commit becomes base_ref (resolved by SpecService).
    """

    spec_id: str
    touches: Sequence[str]
    check_cmd: str = "pytest -q"
    title: str | None = None
    intent: str | None = None
    base: str = "HEAD"

    def to_spec(self) -> AtomicSpec:
        """Validate the draft into an AtomicSpec with one starter invariant.

        Raises:
            SpecValidationError: Names the first invalid field.
        """
        try:
            check = Invariant(id="checks-pass", description="Checks pass.", command=self.check_cmd)
            return AtomicSpec(
                id=self.spec_id,
                title=self.title or self.spec_id,
                intent=self.intent or DEFAULT_INTENT,
                touches=tuple(self.touches),
                invariants=(check,),
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(map(str, first["loc"]))
            msg = f"Invalid spec '{self.spec_id}': {field}: {first['msg']}"
            raise SpecValidationError(msg) from exc
