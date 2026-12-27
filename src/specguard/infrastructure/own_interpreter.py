"""Explains a check command that ran in specguard's own Python instead of the project's.

`python3 -m pytest` finds specguard's interpreter when its environment comes first on the
PATH, as it does for an MCP server started from there. All Python then says is that it has
no such module, which reads like a failure of the project.
"""

import re
from collections.abc import Sequence
from pathlib import Path

from specguard.domain.results import CommandResult
from specguard.domain.system_ports import CommandRunnerPort

# How `python -m <module>` reports a missing module: the interpreter's path comes first.
_NO_MODULE = re.compile(r"^(.+): No module named \S+$", re.MULTILINE)
HINT = (
    "That Python is specguard's own: commands resolve on the PATH of the specguard process. "
    "Put the project's environment first on it, or give the path."
)


class OwnInterpreterHint:
    """CommandRunnerPort that adds HINT to the output of a command that failed this way."""

    def __init__(self, runner: CommandRunnerPort, own_bin: Path) -> None:
        """Create the runner.

        Args:
            runner: Runs the command.
            own_bin: Directory of the interpreter that runs specguard.
        """
        self._runner = runner
        self._own_bin = own_bin

    def run(self, argv: Sequence[str], timeout_s: float) -> CommandResult:
        """Run argv; name the reason when specguard's own Python lacked a module."""
        outcome = self._runner.run(argv, timeout_s)
        missing = None if outcome.ok else _NO_MODULE.search(outcome.stderr)
        if missing is None or Path(missing[1]).parent != self._own_bin:
            return outcome
        return outcome.model_copy(update={"stderr": f"{outcome.stderr.rstrip()}\n{HINT}\n"})
