"""Rich renderers for domain models. Presentation only: no routing, no business rules."""

from collections.abc import Sequence

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from specguard.domain.models import Assumption, LoadedSpec, RuleStatus, VerificationReport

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
    """Print the scorecard, or the raw JSON report for machine consumers."""
    if as_json:
        console.print_json(report.model_dump_json())
        return
    table = Table(title=f"specguard scorecard: {report.spec_id} ({report.mode})")
    for column in ("Rule", "Status", "Details"):
        table.add_column(column)
    for result in report.results:
        label, style = _STATUS[result.status]
        details = "\n".join([result.message, *(f"- {item}" for item in result.findings)])
        table.add_row(result.rule_id, Text(label, style=style), Text(details))
    console.print(table)
    console.print(_VERDICT[report.passed])


def render_spec(console: Console, loaded: LoadedSpec) -> None:
    """Print the active spec contract as a panel."""
    spec = loaded.spec
    lines = [
        f"{spec.title}  [{loaded.path}, {loaded.line_count} lines, base {spec.base_ref}]",
        f"Intent: {spec.intent}",
        "Touches:",
        *(f"  - {path}" for path in spec.touches),
        "Invariants:",
        *(f"  - {inv.id}: {inv.command}" for inv in spec.invariants),
    ]
    console.print(Panel(Text("\n".join(lines)), title=f"spec: {spec.id}"))


def render_assumptions(console: Console, assumptions: Sequence[Assumption]) -> None:
    """Print logged assumptions, oldest first."""
    if not assumptions:
        console.print("No assumptions logged.")
        return
    table = Table(title="Logged assumptions")
    for column in ("Logged at", "Spec", "Assumption"):
        table.add_column(column)
    for item in assumptions:
        table.add_row(item.logged_at.isoformat(timespec="seconds"), item.spec_id, Text(item.text))
    console.print(table)


def render_error(console: Console, error: Exception) -> None:
    """Print an expected failure without a traceback."""
    console.print(Text(f"error: {error}", style="bold red"))
