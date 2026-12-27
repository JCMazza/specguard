"""Filter drivers a repository's own configuration defines, which specguard does not run.

Git pipes a file through its filter's `clean` or `process` command before comparing it. An
agent can define a filter in .git/config: it would run inside specguard's own calls, and
could print the committed text in place of an edited one. Filters from the user's or the
system's configuration, such as git-lfs, keep working.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from specguard.domain.exceptions import CommandExecutionError
from specguard.domain.results import FileChange
from specguard.infrastructure.git_cli import GitCli
from specguard.infrastructure.git_objects import batches, lstat_mode

SETTINGS = ("config", "--show-scope", "-z", "--get-regexp", r"^filter\..+\.")
# The scopes kept in files under .git, or in files those include.
REPOSITORY_SCOPES = frozenset({"local", "worktree"})
# What switches off a setting that only the repository defines. An empty command is none,
# but an empty `process` still keeps git from running `clean`.
_OFF = {"clean": "", "process": "", "smudge": "", "required": "false"}
_CONVERTING = frozenset({"clean", "process"})
_GITLINK = "160000 "
_UNNAMEABLE = (
    "The repository's own git configuration defines a filter named '{name}', and specguard "
    "cannot switch off a filter with '=' in its name. Remove it from .git/config."
)


@dataclass(frozen=True)
class RepositoryFilters:
    """The filter drivers that a repository, or a submodule in it, defines for itself.

    Attributes:
        overrides: `name=value` settings that switch them off, or bring back the user's own.
        unrun: The drivers left without a command, each after the work tree that defines
            it: Path() for the project itself, else the path of a submodule.
    """

    overrides: tuple[str, ...]
    unrun: tuple[tuple[Path, str], ...]


def _in(tree: Path) -> tuple[str, ...]:
    """Return the option that makes git work in tree, a path below the project root."""
    return ("-C", str(tree)) if tree.parts else ()


def _work_trees(git: GitCli, root: Path, tree: Path) -> Iterator[Path]:
    """Yield tree and every submodule checked out below it: `git diff` looks into those too."""
    yield tree
    for record in git.output(*_in(tree), "ls-files", "-s", "-z").split("\0"):
        details, _, path = record.partition("\t")
        if details.startswith(_GITLINK) and (root / tree / path / ".git").exists():
            yield from _work_trees(git, root, tree / path)


def _filters_of(git: GitCli, tree: Path) -> RepositoryFilters:
    """Read what one work tree's own configuration says about filters."""
    fields = (git.probe(*_in(tree), *SETTINGS) or "").split("\0")
    trusted: dict[tuple[str, str], str] = {}
    own: set[tuple[str, str]] = set()
    for scope, entry in zip(fields[0::2], fields[1::2], strict=False):
        key, _, value = entry.partition("\n")
        name, _, variable = key.removeprefix("filter.").rpartition(".")
        if scope not in REPOSITORY_SCOPES:
            trusted[name, variable] = value
        elif "=" in name:
            raise CommandExecutionError(_UNNAMEABLE.format(name=name))
        elif variable in _OFF:
            own.add((name, variable))
    return RepositoryFilters(
        overrides=tuple(
            f"filter.{name}.{variable}={trusted.get((name, variable), _OFF[variable])}"
            for name, variable in sorted(own)
        ),
        unrun=tuple((tree, n) for n, var in sorted(own - trusted.keys()) if var in _CONVERTING),
    )


def repository_filters(git: GitCli, root: Path) -> RepositoryFilters:
    """Read which filter drivers the project's repositories define, and how to stop them.

    Raises:
        CommandExecutionError: git cannot read its configuration, or a filter has a name
            that no command line can override.
    """
    found = [_filters_of(git, tree) for tree in _work_trees(git, root, Path())]
    return RepositoryFilters(
        overrides=tuple(setting for filters in found for setting in filters.overrides),
        unrun=tuple(driver for filters in found for driver in filters.unrun),
    )


def naming_unrun_filters(
    git: GitCli, root: Path, unrun: tuple[tuple[Path, str], ...], changes: list[FileChange]
) -> list[FileChange]:
    """Return changes, each with the filter that was not run for it and may explain it.

    A new file or a deleted one is a change whatever a filter would make of it.
    """
    here = {name for tree, name in unrun if not tree.parts}
    kept = [c.path for c in changes if not c.untracked and lstat_mode(root / c.path) is not None]
    names = {p: n for tree, n in unrun for p in kept if tree.is_relative_to(p)}
    for batch in batches(kept) if here else ():
        answers = git.output("check-attr", "-z", "filter", "--", *batch).split("\0")
        names |= {p: n for p, n in zip(answers[0::3], answers[2::3], strict=False) if n in here}
    return [
        change.model_copy(update={"unrun_filter": names.get(change.path, "")}) for change in changes
    ]
