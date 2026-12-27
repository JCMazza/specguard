"""Which changed files are specguard's own bookkeeping rather than the work under review."""

import posixpath

from specguard.domain.conventions import ASSUMPTION_LOG, is_filed_contract


def is_bookkeeping(path: str, spec_path: str) -> bool:
    """Return True for the active spec, the spec files kept with it and the assumption log.

    Editing these is part of the workflow, so they never count as scope creep or against
    a diff budget. `init` starts a spec while another spec's file is still uncommitted;
    counted here, that file would be judged as the new spec's work. Only where specs are
    kept does the name make a spec file (see is_filed_contract). The active spec and the
    log are compared character for character: path is what git reports, and a file
    whose name only resembles one of them is not bookkeeping.
    """
    kept = is_filed_contract(path, posixpath.dirname(spec_path))
    return path in {spec_path, ASSUMPTION_LOG} or kept
