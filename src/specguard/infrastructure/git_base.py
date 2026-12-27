"""BaseReaderPort implementation: file content straight from git's object store."""

from specguard.domain.system_ports import CommandRunnerPort
from specguard.infrastructure.git_cli import FATAL, GIT_TIMEOUT_S, GitCli, failure


class GitBaseReader:
    """Reads blobs with `git cat-file`, which applies no filter and no text conversion."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = GIT_TIMEOUT_S) -> None:
        """Create the reader.

        Args:
            runner: Executes git in the project root and returns its output whole.
            timeout_s: Timeout for each git call.
        """
        self._git = GitCli(runner, timeout_s)

    def read_at(self, commit: str, rel_path: str) -> str | None:
        """Return the text of rel_path at commit, or None (see BaseReaderPort)."""
        # ./ makes git look the path up from the project root, which may be a subdirectory.
        result = self._git.run("cat-file", "blob", f"{commit}:./{rel_path}")
        if result.exit_code == FATAL:
            return None
        if not result.ok:
            raise failure("cat-file", result)
        # Read as the working file is: no byte-order mark, and every line end is LF.
        text = result.stdout.removeprefix("\ufeff")
        return text.replace("\r\n", "\n").replace("\r", "\n")
