"""Why specguard cannot compare a file that depends on a filter only the repository defines."""

# An agent can write to .git/config, so a filter command there is never run. The user's own
# configuration is out of its reach, and a filter defined there works.
FILTER_NOT_RUN = (
    "specguard does not run filter commands from the repository's own git configuration, so "
    "it cannot tell whether these files changed. Define the filter in your user configuration "
    "(git config --global), or remove it from the repository's."
)


def filter_finding(path: str, name: str) -> str:
    """Name a file and the filter driver that was not run for it."""
    return f"{path} (filter '{name}' was not run)"
