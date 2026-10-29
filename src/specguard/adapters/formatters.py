"""Rich renderers for domain models. Presentation only: no routing, no business rules.

User- and agent-supplied strings are wrapped in Text so that '[...]' in file
contents or assumptions is printed literally instead of parsed as Rich markup.
"""

import re
from collections.abc import Sequence

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from specguard.domain.models import Assumption, LoadedSpec
from specguard.domain.results import RuleStatus, VerificationReport

# Terminal control characters (C0 except tab/newline, DEL, C1) let file contents or agent
# text move the cursor, recolour output or hide lines; strip them before display.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def plain(text: str) -> Text:
    """Wrap untrusted text for display: no Rich markup, no terminal control characters."""
    return Text(_CONTROL.sub("", text))


_STATUS: dict[RuleStatus, tuple[str, str]] = {
    RuleStatus.PASS: ("PASS", "bold green"),
    RuleStatus.WARN: ("WARN", "bold yellow"),
    RuleStatus.FAIL: ("FAIL", "bold red"),
}
_VERDICT: dict[bool, Text] = {
    True: Text("VERDICT: PASS - implementation satisfies the contract", style="bold green"),
    False: Text("VERDICT: FAIL - implementation does not satisfy the contract", style="bold red"),
}


def render_report(console: Console, report: VerificationReport, *, as_json: bool) -> None:
    """Print the scorecard table and verdict, or the raw JSON report for machines."""
    if as_json:
        console.print_json(report.model_dump_json())
        return
    table = Table(title=f"specguard scorecard: {report.spec_id} ({report.mode})")
    for column in ("Rule", "Status", "Details"):
        table.add_column(column)
    for result in report.results:
        label, style = _STATUS[result.status]
        details = "\n".join([result.message, *(f"- {item}" for item in result.findings)])
        table.add_row(plain(result.rule_id), Text(label, style=style), plain(details))
    console.print(table)
    console.print(_VERDICT[report.passed])


def render_spec(console: Console, loaded: LoadedSpec, *, approved: bool) -> None:
    """Print a spec contract as a panel, including whether a human approved it."""
    spec = loaded.spec
    approval = "approved" if approved else "NOT APPROVED - review it, then `specguard approve`"
    lines = [
        f"{spec.title}  [{loaded.path}, {loaded.line_count} lines, base {spec.base_ref}]",
        f"Approval: {approval}",
        f"Intent: {spec.intent}",
        "Touches:",
        *(f"  - {path}" for path in spec.touches),
        "Invariants:",
        *(f"  - {inv.id}: {inv.command}" for inv in spec.invariants),
    ]
    console.print(Panel(plain("\n".join(lines)), title=plain(f"spec: {spec.id}")))


def render_assumptions(console: Console, assumptions: Sequence[Assumption]) -> None:
    """Print logged assumptions oldest first, or a note when there are none."""
    if not assumptions:
        console.print("No assumptions logged.")
        return
    table = Table(title="Logged assumptions")
    for column in ("Logged at", "Spec", "Assumption"):
        table.add_column(column)
    for item in assumptions:
        logged = item.logged_at.isoformat(timespec="seconds")
        table.add_row(logged, plain(item.spec_id), plain(item.text))
    console.print(table)


def render_error(console: Console, error: Exception) -> None:
    """Print an expected failure as one red line, without a traceback."""
    message = plain(f"error: {error}")
    message.stylize("bold red")
    console.print(message)
