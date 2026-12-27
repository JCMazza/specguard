"""Which changed files are specguard's own bookkeeping rather than the work under review."""

from specguard.domain.conventions import ASSUMPTION_LOG


def is_bookkeeping(path: str, spec_path: str) -> bool:
    """Return True for the active spec file and the assumption log, and for nothing else.

    Editing these two is part of the workflow, so they never count as scope creep or
    against a diff budget. Both arguments are compared character for character: path is
    what git reports, and a file whose name only resembles a bookkeeping path is not one.
    """
    return path in {spec_path, ASSUMPTION_LOG}
