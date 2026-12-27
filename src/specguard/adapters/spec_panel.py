"""The review panel: everything an approval covers, on one screen.

Presentation only. What is true of the spec (approved, based on HEAD, a legacy file, the
files it locks) is decided by ApprovalService and arrives in a SpecReview.
"""

import json
from collections.abc import Sequence

from rich.console import Console
from rich.panel import Panel
from rich.text import Text

from specguard.adapters.assumption_summary import render_assumption_summary
from specguard.adapters.one_line import command_line, exact, prose
from specguard.domain.models import AtomicSpec, LockedFile
from specguard.domain.policy import Policy
from specguard.services.approval_service import LEGACY_APPROVAL_FILE, SpecReview

LEGACY_NOTE = (
    f"Note: specguard 0.4 ignores {LEGACY_APPROVAL_FILE}, a leftover from 0.3; approvals "
    "are kept per user, outside the repository. Delete the file."
)
# Columns the panel border and its padding take from the console width.
_FRAME = 4
# Where a wrapped line continues: deeper than any line the panel starts itself.
_HANGING = " " * 8
_APPROVAL = {True: "approved", False: "NOT APPROVED"}
# The approval line while `specguard approve` runs, keyed by whether --yes skips the question.
IN_PROGRESS = {False: "waiting for your answer", True: "confirmed with --yes"}
_BASE = {True: "current HEAD", False: "NOT the current HEAD"}
# Policy values (as written in a spec) that switch a gate off or leave it without a
# limit. A reviewer must not have to know the defaults to notice a weakened contract.
_GATE_OFF = {
    ("require_tests", "false"): "tests-added gate only warns",
    ("strict_scope", "false"): "changes outside touches only warn",
    ("max_changed_files", "null"): "no limit on changed files",
    ("max_diff_lines", "null"): "no limit on changed lines",
    ("locked_patterns", "[]"): "locked-test gate disabled",
}
# Locked files the panel names; any beyond these are only counted, so that a long list
# cannot push the contract off the screen.
_LOCKED_NAMED = 5


def _invariant_lines(spec: AtomicSpec) -> list[str]:
    """List each invariant with its description and the argv that will be executed."""
    if not spec.invariants:
        return ["Invariants: (none)"]
    lines = ["Invariants (each command runs without a shell):"]
    for invariant in spec.invariants:
        lines.append(f"  - {exact(invariant.id)}: {prose(invariant.description)}")
        lines.append(f"    runs: {exact(command_line(invariant.argv))}")
    return lines


def _policy_lines(policy: Policy) -> list[str]:
    """List every policy field with its value, remarking on the ones that disable a gate.

    The fields are read from the model, so one added later is shown without a change here.
    """
    lines = ["Policy:"]
    for name, value in policy.model_dump(mode="json").items():
        shown = json.dumps(value, ensure_ascii=False)
        remark = _GATE_OFF.get((name, shown))
        lines.append(f"  {name}: {exact(shown)}" + (f"  ({remark})" if remark else ""))
    return lines


def _locked_line(locked: Sequence[LockedFile]) -> str:
    """Say how many files match the locked patterns now, and name the first few."""
    if not locked:
        return "Locked files (0): no file matches locked_patterns"
    names = ", ".join(exact(file.path) for file in locked[:_LOCKED_NAMED])
    rest = len(locked) - _LOCKED_NAMED
    return f"Locked files ({len(locked)}): {names}" + (f" and {rest} more" if rest > 0 else "")


def _lines(review: SpecReview, approval: str) -> list[str]:
    """Lay out the contract; every value from the spec file stays on its own line."""
    loaded, spec = review.loaded, review.loaded.spec
    return [
        f"Title: {prose(spec.title)}",
        f"File: {exact(loaded.path)} ({loaded.line_count} lines)",
        f"Base: {exact(spec.base_ref)} ({_BASE[review.base_is_head]})",
        f"Approval: {approval}",
        f"Intent: {prose(spec.intent)}",
        "Touches:",
        *(f"  - {exact(path)}" for path in spec.touches),
        *_invariant_lines(spec),
        *_policy_lines(spec.policy),
        _locked_line(review.locked),
    ]


def _body(console: Console, lines: list[str]) -> Text:
    """Wrap each line to the panel, indenting what does not fit on a line's first row.

    Left to the terminal, a long value would continue at the margin, where its words
    could be read as a field of their own. Only the panel's own lines start there.
    """
    width = max(console.width - _FRAME - len(_HANGING), 1)
    rows = (Text(line).wrap(console, width) for line in lines)
    return Text("\n").join(Text(f"\n{_HANGING}").join(row) for row in rows)


def render_review(console: Console, review: SpecReview, *, approval: str | None = None) -> None:
    """Print the contract as a panel, then its logged assumptions and any legacy-file note.

    Args:
        console: Where to print.
        review: The spec and its standing.
        approval: Text for the approval line when it must describe the moment (an
            approval in progress) instead of the stored record.
    """
    body = _body(console, _lines(review, approval or _APPROVAL[review.approved]))
    console.print(Panel(body, title=Text(f"spec: {exact(review.loaded.spec.id)}")))
    render_assumption_summary(console, review.logged.entries, review.logged.log_error)
    if review.legacy_approval_file:
        console.print(Text(LEGACY_NOTE))
