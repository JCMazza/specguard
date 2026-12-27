"""Rich renderers for domain models. Presentation only: no routing, no business rules.

User- and agent-supplied strings are wrapped in Text so that '[...]' in file
contents or assumptions is printed literally instead of parsed as Rich markup.
"""

import json
import unicodedata
from collections import Counter
from collections.abc import Sequence

from pydantic import BaseModel
from rich.console import Console
from rich.table import Table
from rich.text import Text

from specguard.adapters.assumption_summary import render_assumption_summary
from specguard.domain.models import Assumption
from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleStatus

# Unicode categories of characters that draw nothing yet change what a terminal shows:
# controls (Cc) move the cursor, recolour output or hide lines; format characters (Cf),
# such as bidi overrides and zero-width spaces, reorder or conceal text; line and
# paragraph separators (Zl, Zp) break a line where no newline is.
_INVISIBLE = frozenset({"Cc", "Cf", "Zl", "Zp"})
_KEPT = "\n\t"


def visible(text: str) -> str:
    """Return text without control and format characters; line breaks and tabs stay."""
    return "".join(c for c in text if c in _KEPT or unicodedata.category(c) not in _INVISIBLE)


def plain(text: str) -> Text:
    """Wrap untrusted text for display: no Rich markup, nothing invisible."""
    return Text(visible(text))


def render_json(console: Console, model: BaseModel) -> None:
    """Write model as JSON for a program to read: ASCII text that Rich never touches.

    Rich would colour it whenever FORCE_COLOR is set, and a character outside the
    stream's code page could not be written at all.
    """
    console.file.write(json.dumps(model.model_dump(mode="json"), indent=2) + "\n")


_STATUS: dict[RuleStatus, tuple[str, str]] = {
    RuleStatus.PASS: ("PASS", "bold green"),
    RuleStatus.WARN: ("WARN", "bold yellow"),
    RuleStatus.FAIL: ("FAIL", "bold red"),
}
# The verdict line, keyed by the worst status any gate reported. `count` is the number of
# gates with that status, `total` the number of gates that ran, `gates` what failed the run.
_VERDICT: dict[RuleStatus, tuple[str, str]] = {
    RuleStatus.PASS: ("PASS - all {total} gates passed", "bold green"),
    RuleStatus.WARN: ("PASS with {count} warning(s) - no gate failed; review them", "bold yellow"),
    RuleStatus.FAIL: ("FAIL - {count} gate(s) failed", "bold red"),
}
# A strict run fails on a warning although no gate failed, so its verdict has to say why.
_STRICT_VERDICT = _VERDICT | {
    RuleStatus.WARN: (
        "FAIL - {count} warning(s), which --strict does not allow: {gates}",
        "bold red",
    ),
}


def _verdict(report: VerificationReport) -> Text:
    """Word the verdict after the worst gate: a failure outranks a warning, a warning a pass."""
    counts = Counter(result.status for result in report.results)
    worst = next((s for s in (RuleStatus.FAIL, RuleStatus.WARN) if counts[s]), RuleStatus.PASS)
    wording, style = (_STRICT_VERDICT if report.strict else _VERDICT)[worst]
    failed = ", ".join(report.failed_by)
    line = wording.format(count=counts[worst], total=len(report.results), gates=failed)
    return Text(f"VERDICT: {line}", style=style)


def render_report(console: Console, report: VerificationReport, *, as_json: bool) -> None:
    """Print the gate table, the spec's assumptions and the verdict, or the report as JSON."""
    if as_json:
        render_json(console, report)
        return
    table = Table(title=f"specguard scorecard: {report.spec_id} ({report.mode})")
    for column in ("Rule", "Status", "Details"):
        table.add_column(column, overflow="fold")
    for result in report.results:
        label, style = _STATUS[result.status]
        details = "\n".join([result.message, *(f"- {item}" for item in result.findings)])
        table.add_row(plain(result.rule_id), Text(label, style=style), plain(details))
    console.print(table)
    render_assumption_summary(console, report.assumptions, report.assumption_log_error)
    console.print(_verdict(report))


def render_assumptions(console: Console, assumptions: Sequence[Assumption]) -> None:
    """Print logged assumptions oldest first, or a note when there are none."""
    if not assumptions:
        console.print("No assumptions logged.")
        return
    table = Table(title="Logged assumptions")
    for column in ("Logged at", "Spec", "Assumption"):
        table.add_column(column, overflow="fold")
    for item in assumptions:
        logged = item.logged_at.isoformat(timespec="seconds")
        table.add_row(logged, plain(item.spec_id), plain(item.text))
    console.print(table)


def render_error(console: Console, error: Exception) -> None:
    """Print an expected failure as one red line, without a traceback.

    Neither the console nor a line break inside a quoted name may split it: the rest
    would be hidden from `grep '^error:'`.
    """
    message = plain("error: " + " ".join(str(error).splitlines()))
    message.stylize("bold red")
    console.print(message, soft_wrap=True)
