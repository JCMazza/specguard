"""Rich rendering of a TaskFrame: grounding evidence plus a copy-pasteable triage prompt."""

from string import ascii_lowercase

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from specguard.adapters.formatters import plain, render_json
from specguard.domain.framing import TaskFrame

UNLISTED = "{count} more file(s) match and are not listed; a higher --top shows them (at most 20)."


def triage_prompt(frame: TaskFrame) -> str:
    """Return the triage as plain text a human can answer or paste into any agent."""
    lines = [
        f"Task: {frame.raw_idea}",
        f"Proposed spec id: {frame.slug}",
        "",
        "Answer in shorthand, e.g. '1a 2b 3a'. Where no option fits, answer in words:",
    ]
    for question in frame.triage_template:
        lines += ["", f"{question.index}. {question.category}: {question.prompt}"]
        lines += [f"   [{ascii_lowercase[i]}] {opt}" for i, opt in enumerate(question.options)]
    lines += [
        "",
        f"Then lock it: specguard init {frame.slug} -t <file> ... "
        '--intent "<what must be true>" --check-cmd "<command>"',
    ]
    return "\n".join(lines)


def _evidence(frame: TaskFrame) -> Table | Text:
    """Tabulate candidate files, or explain that nothing matched."""
    if not frame.candidates:
        return Text("No candidate files matched; question 1 asks where the change lives.")
    table = Table(title="Candidate seams (path hits x3, symbol hits x2)")
    for column in ("#", "File", "Score", "Matched terms"):
        table.add_column(column, overflow="fold")
    for rank, candidate in enumerate(frame.candidates, start=1):
        terms = ", ".join(candidate.matched_terms)
        table.add_row(str(rank), plain(candidate.path), str(candidate.score), plain(terms))
    return table


def render_frame(console: Console, frame: TaskFrame, *, as_json: bool) -> None:
    """Print the slug, keywords, candidate table and triage prompt, or the frame as JSON."""
    if as_json:
        render_json(console, frame)
        return
    keywords = ", ".join(frame.keywords) or "(none: every word was a stopword)"
    header = plain(f"Slug: {frame.slug}\nKeywords: {keywords}")
    console.print(Panel(header, title="specguard frame"))
    console.print(_evidence(frame))
    if frame.unlisted_matches:
        console.print(UNLISTED.format(count=frame.unlisted_matches))
    console.print(Panel(plain(triage_prompt(frame)), title="Triage: answer, then init"))
