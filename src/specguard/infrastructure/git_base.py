"""BaseReaderPort implementation: file content straight from git's object store."""

from specguard.domain.system_ports import CommandRunnerPort
from specguard.infrastructure.git_cli import GIT_TIMEOUT_S, git_argv
from specguard.infrastructure.subprocess_runner import MAX_OUTPUT_BYTES


class GitBaseReader:
    """Reads blobs with `git cat-file`, which applies no filter and no text conversion."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = GIT_TIMEOUT_S) -> None:
        """Create the reader.

        Args:
            runner: Executes git commands in the project root.
            timeout_s: Timeout for each git call.
        """
        self._runner = runner
        self._timeout_s = timeout_s

    def read_at(self, commit: str, rel_path: str) -> str | None:
        """Return the text of rel_path at commit, or None (see BaseReaderPort)."""
        # ./ makes git look the path up from the project root, which may be a subdirectory.
        blob = f"{commit}:./{rel_path}"
        size = self._runner.run(git_argv("cat-file", "-s", blob), self._timeout_s)
        # The runner keeps only the end of a longer output, and half a file compares as an edit.
        if not size.ok or int(size.stdout) > MAX_OUTPUT_BYTES:
            return None
        content = self._runner.run(git_argv("cat-file", "blob", blob), self._timeout_s)
        # A byte-order mark is dropped here as it is when the working file is read.
        return content.stdout.removeprefix("\ufeff") if content.ok else None
