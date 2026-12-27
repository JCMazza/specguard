"""Words the last line of a report: whether the check passed, and if not, what failed it."""

from collections import Counter

from rich.text import Text

from specguard.domain.report import VerificationReport
from specguard.domain.results import RuleStatus

# Keyed by the worst status any gate reported. `count` is the number of gates with that
# status, `total` the number of gates that ran, `gates` what failed the run.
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


def verdict_line(report: VerificationReport) -> Text:
    """Word the verdict after the worst gate: a failure outranks a warning, a warning a pass."""
    counts = Counter(result.status for result in report.results)
    worst = next((s for s in (RuleStatus.FAIL, RuleStatus.WARN) if counts[s]), RuleStatus.PASS)
    wording, style = (_STRICT_VERDICT if report.strict else _VERDICT)[worst]
    failed = ", ".join(report.failed_by)
    line = wording.format(count=counts[worst], total=len(report.results), gates=failed)
    return Text(f"VERDICT: {line}", style=style)
