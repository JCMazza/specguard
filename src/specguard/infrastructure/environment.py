"""The environment specguard's child processes start in."""

from collections.abc import Mapping

# Git exports these to its hooks to say which repository, index, object store and work
# tree the hook runs for. A child that inherits them stops looking for the repository
# in its working directory. Variables that carry configuration (GIT_CONFIG_COUNT and
# friends) stay: CI images use them for settings such as safe.directory.
GIT_LOCATION_VARS = frozenset(
    {
        "GIT_DIR",
        "GIT_COMMON_DIR",
        "GIT_WORK_TREE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY",
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_PREFIX",
    }
)


def child_environment(parent: Mapping[str, str]) -> Mapping[str, str]:
    """Return parent without the variables that tell git where a repository is.

    Git and invariant commands then find the repository from the project root, also
    when specguard itself is started from a git hook.
    """
    return {name: value for name, value in parent.items() if name not in GIT_LOCATION_VARS}
