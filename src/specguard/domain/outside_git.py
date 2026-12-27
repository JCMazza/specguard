"""The refusal for a root outside any git repository, worded once for every command."""

_OUTSIDE_GIT = (
    "Project root '{root}' is not in a git repository, and specguard checks work against a "
    "commit. Run it in your repository or pass -C <repository>; for a new project, run "
    "`git init` and make a first commit."
)


def outside_git(root: str) -> str:
    """Return the message for a project root no repository holds, spelled for display."""
    return _OUTSIDE_GIT.format(root=root)
