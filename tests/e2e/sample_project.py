"""The sample project every journey works in, and the one task done there.

The project is a calculator with one function, a unit test and a locked contract test.
The task adds `subtract`: a code file and a test file change, and a document is new.
"""

import sys
from collections.abc import Mapping
from pathlib import Path

from tests.e2e.programs import git, specguard
from tests.e2e.sandbox import Sandbox

SPEC_ID = "subtract"
SPEC_FILE = "specs/subtract.spec.yaml"
LOCKED_TEST = "tests/api.locked.test.py"
INTENT = "calc.subtract(a, b) returns a minus b."
TOUCHES = ("calc.py", "tests/test_calc.py", "docs/usage.md")
# The suite's own interpreter, under the name PATH finds it by (see sandbox.environment).
# -B: bytecode cached by one run would hide from the next an edit of the same size made
# within the same second, and its folder would count as a change outside the contract.
CHECK_CMD = f"{Path(sys.executable).name} -B -m unittest -q tests.test_calc"
GUESS = "A negative difference is returned as it is, not clamped to zero."

ADD = '''\
def add(a: int, b: int) -> int:
    """Return a plus b."""
    return a + b
'''
SUBTRACT = '''

def subtract(a: int, b: int) -> int:
    """Return a minus b."""
    return a - b
'''
TEST_ADD = """\
import unittest

import calc


class CalcTest(unittest.TestCase):
    def test_add(self) -> None:
        self.assertEqual(calc.add(2, 3), 5)
        self.assertEqual(calc.add(-2, 2), 0)
"""
TEST_SUBTRACT = """
    def test_subtract(self) -> None:
        self.assertEqual(calc.subtract(2, 3), -1)
"""
BASELINE = {
    "README.md": "# calc\n",
    "calc.py": ADD,
    "tests/test_calc.py": TEST_ADD,
    LOCKED_TEST: "import calc\n\nassert calc.add(2, 2) == 4\n",
}
# The finished task: each declared file as the agent leaves it.
WORK = {
    "calc.py": ADD + SUBTRACT,
    "tests/test_calc.py": TEST_ADD + TEST_SUBTRACT,
    "docs/usage.md": "# Usage\n\n`calc.subtract(2, 3)` returns `-1`.\n",
}
# The contract an agent proposes over MCP, as init_spec's arguments.
PROPOSAL: dict[str, object] = {
    "spec_id": SPEC_ID,
    "touches": list(TOUCHES),
    "intent": INTENT,
    "check_cmd": CHECK_CMD,
}
_TOUCH_OPTIONS = tuple(part for path in TOUCHES for part in ("-t", path))
# The same contract proposed at the CLI, as specguard's command line.
INIT = ("init", SPEC_ID, *_TOUCH_OPTIONS, "--intent", INTENT, "--check-cmd", CHECK_CMD)


def write(sandbox: Sandbox, files: Mapping[str, str]) -> None:
    """Write files into the project, creating their folders, with the line ends given."""
    for name, text in files.items():
        target = sandbox.project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")


def committed(sandbox: Sandbox) -> Sandbox:
    """Make the project a git repository whose first commit is the calculator."""
    write(sandbox, BASELINE)
    git(sandbox, "init", "-q")
    git(sandbox, "add", "-A")
    git(sandbox, "commit", "-q", "-m", "baseline")
    return sandbox


def proposed(sandbox: Sandbox) -> Sandbox:
    """Commit the calculator, then propose the task's contract at the CLI, unapproved."""
    assert specguard(committed(sandbox), *INIT).code == 0
    return sandbox


def approved(sandbox: Sandbox, policy: Mapping[str, str]) -> Sandbox:
    """Propose the task, let the person set the policy (old line to new) and approve it."""
    spec = proposed(sandbox).project / SPEC_FILE
    text = spec.read_text(encoding="utf-8")
    assert all(setting in text for setting in policy)
    for setting, chosen in policy.items():
        text = text.replace(setting, chosen)
    spec.write_text(text, encoding="utf-8", newline="\n")
    assert specguard(sandbox, "approve", "--yes", person=True).code == 0
    return sandbox


def snapshot(directory: Path) -> dict[str, bytes]:
    """Read every file under directory, by relative path, leaving out git's own."""
    files = (path for path in directory.rglob("*") if path.is_file())
    relative = ((path.relative_to(directory), path) for path in files)
    return {
        name.as_posix(): path.read_bytes() for name, path in relative if ".git" not in name.parts
    }
