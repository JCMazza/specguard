"""Builds the view of a spec that agents receive, with the step that follows from it."""

from specguard.domain.models import LoadedSpec
from specguard.domain.spec_status import SpecStatus
from specguard.services.spec_assumptions import SpecAssumptions

UNAPPROVED_STEP = (
    "Not approved: ask the user to review {path} and run `specguard approve` in their own "
    "terminal (never run it yourself), and write no code until get_active_spec reports "
    "approved. To change the proposal, edit {path}, then ask the user to approve again."
)
APPROVED_STEP = (
    "Approved: implement exactly this contract, call log_assumption for every guess you "
    "make, then call verify_implementation and relay every warning and failure to the user."
)
_NEXT_STEP = {False: UNAPPROVED_STEP, True: APPROVED_STEP}


def spec_status(loaded: LoadedSpec, *, approved: bool, logged: SpecAssumptions) -> SpecStatus:
    """Describe loaded for an agent: what the file says, minus the fingerprint, and its log.

    Args:
        loaded: The spec as read from its file.
        approved: Whether the user approved exactly this text.
        logged: What the assumption log holds for the spec.
    """
    return SpecStatus(
        spec=loaded.spec,
        path=loaded.path,
        line_count=loaded.line_count,
        approved=approved,
        next_step=_NEXT_STEP[approved].format(path=loaded.path),
        assumptions=logged.entries,
        assumption_log_error=logged.log_error,
    )
