"""How specguard invokes git: one command prefix, one timeout, one way to fail."""

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.domain.system_ports import CommandRunnerPort

GIT_TIMEOUT_S = 30.0
# The status git exits with when it gives up, such as at a path it cannot find or read.
FATAL = 128
# Refs and config that anyone with write access to .git can plant must not decide what a
# query sees: a replace ref swaps the pinned base commit for another one, and an
# fsmonitor hook can report an edited file as unchanged.
_PREFIX = ("git", "--no-replace-objects", "-c", "core.fsmonitor=false")


def git_argv(*args: str) -> tuple[str, ...]:
    """Return a git command line that ignores replace refs and asks no fsmonitor."""
    return (*_PREFIX, *args)


class GitCli:
    """Runs git subcommands in the project root, every one built by git_argv."""

    def __init__(self, runner: CommandRunnerPort, timeout_s: float = GIT_TIMEOUT_S) -> None:
        """Create the client.

        Args:
            runner: Executes git in the project root and returns its output whole.
            timeout_s: Timeout for each git call.
        """
        self._runner = runner
        self._timeout_s = timeout_s

    def run(self, *args: str) -> CommandResult:
        """Run a subcommand whose failure is itself an answer, such as an unknown object."""
        return self._runner.run(git_argv(*args), self._timeout_s)

    def output(self, *args: str) -> str:
        """Run a subcommand that has to succeed and return its stdout.

        Raises:
            CommandExecutionError: git failed or timed out.
        """
        result = self.run(*args)
        if not result.ok:
            raise failure(args[0], result)
        return result.stdout

    def probe(self, *args: str) -> str | None:
        """Run a subcommand that answers "no" with exit status 1, such as a ref lookup.

        Returns:
            The stripped stdout on success, or None when git exits with status 1.

        Raises:
            CommandExecutionError: git timed out or failed in any other way, which is
                not an answer.
        """
        result = self.run(*args)
        if result.ok:
            return result.stdout.strip()
        if result.exit_code != 1:
            raise failure(args[0], result)
        return None


def failure_detail(result: CommandResult) -> str:
    """Return one line saying why a git call failed, or '' if git itself said nothing."""
    return "timed out" if result.timed_out else " ".join(result.stderr.split())


def failure(subcommand: str, result: CommandResult) -> CommandExecutionError:
    """Describe a git call that produced no usable answer."""
    return CommandExecutionError(f"git {subcommand} failed: {failure_detail(result)}")
