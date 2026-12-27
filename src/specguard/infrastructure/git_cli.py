"""How specguard invokes git: one command prefix, one timeout, one way to fail."""

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import CommandResult
from specguard.domain.system_ports import CommandRunnerPort

GIT_TIMEOUT_S = 30.0
# The status git exits with when it gives up, such as at a path it cannot find or read.
FATAL = 128
# Whoever can write to .git must decide neither what a query sees nor what it runs: a
# replace ref swaps the pinned base commit for another one, an fsmonitor hook can report an
# edited file as unchanged, and laxer stat checks let an edit of the same size keep the old
# time stamp. `git diff` runs a hook too, when it writes back a refreshed index.
_PINNED = (
    "core.fsmonitor=false",
    "core.hooksPath=/dev/null",
    "core.trustctime=true",
    "core.checkStat=default",
)
_PREFIX = ("git", "--no-replace-objects", *(part for pin in _PINNED for part in ("-c", pin)))

# For every diff: no program named in configuration compares or converts a file.
BUILT_IN_DIFF = ("--no-ext-diff", "--no-textconv")


def git_argv(*args: str) -> tuple[str, ...]:
    """Return a git command line that ignores replace refs and runs no hook."""
    return (*_PREFIX, *args)


class GitCli:
    """Runs git subcommands in the project root, every one built by git_argv."""

    def __init__(
        self,
        runner: CommandRunnerPort,
        timeout_s: float = GIT_TIMEOUT_S,
        overrides: tuple[str, ...] = (),
    ) -> None:
        """Create the client.

        Args:
            runner: Executes git in the project root and returns its output whole.
            timeout_s: Timeout for each git call.
            overrides: `name=value` settings every call uses in place of the configured ones.
        """
        self._runner = runner
        self._timeout_s = timeout_s
        self._options = tuple(part for setting in overrides for part in ("-c", setting))

    def overriding(self, settings: tuple[str, ...]) -> "GitCli":
        """Return a client for the same project whose every call uses these settings."""
        return GitCli(self._runner, self._timeout_s, settings)

    def run(self, *args: str) -> CommandResult:
        """Run a subcommand whose failure is itself an answer, such as an unknown object."""
        return self._runner.run(git_argv(*self._options, *args), self._timeout_s)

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
