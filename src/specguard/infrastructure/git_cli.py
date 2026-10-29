"""How specguard invokes git: one place for the command prefix and timeout."""

GIT_TIMEOUT_S = 30.0


def git_argv(*args: str) -> tuple[str, ...]:
    """Return a git command line; quotepath=off keeps non-ASCII paths readable."""
    return ("git", "-c", "core.quotepath=off", *args)
