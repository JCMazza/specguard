"""Input for creating a spec: what a human or agent asks `init` to produce."""

from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import AtomicSpec, Invariant


@dataclass(frozen=True, kw_only=True)
class SpecDraft:
    """Unvalidated request to create a spec.

    Keyword-only: several fields are plain strings, and a positional call could swap
    two of them without any type error.

    Attributes:
        spec_id: Slug id; also names the file.
        touches: Files the implementation must modify.
        intent: The behaviour to deliver, e.g. the failure invariant chosen in triage.
            Required: a contract that states no behaviour proves nothing.
        check_cmd: Command for the starter invariant.
        title: Human title (defaults to the id).
        base: Ref whose commit becomes base_ref. It is resolved once, when the spec is
            written, so a branch name pins the commit at the branch's tip.
    """

    spec_id: str
    touches: Sequence[str]
    intent: str
    check_cmd: str = "pytest -q"
    title: str | None = None
    base: str = "HEAD"

    def to_spec(self, base_ref: str) -> AtomicSpec:
        """Validate the draft into an AtomicSpec with one starter invariant.

        Args:
            base_ref: Full id of the commit that `base` resolved to.

        Raises:
            SpecValidationError: Names the first invalid field, a blank intent included.
        """
        try:
            proves = f"`{self.check_cmd}` exits 0"
            check = Invariant(id="checks-pass", description=proves, command=self.check_cmd)
            return AtomicSpec(
                id=self.spec_id,
                title=self.title or self.spec_id,
                intent=self.intent.strip(),
                touches=tuple(self.touches),
                invariants=(check,),
                base_ref=base_ref,
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            field = ".".join(map(str, first["loc"]))
            msg = f"Invalid spec '{self.spec_id}': {field}: {first['msg']}"
            raise SpecValidationError(msg) from exc
