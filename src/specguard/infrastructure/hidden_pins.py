"""What an approval records of the files that something hides from git's listing.

A developer's notes, or a node_modules/ named in .git/info/exclude, are there before a task
begins. Pinned when the user approves, they can be told from a file that an agent hides later.
"""

from collections.abc import Iterator
from pathlib import Path

from specguard.domain.models import LockedFile
from specguard.domain.results import FileChange
from specguard.domain.runner_config import steered_folder, steers_checks
from specguard.infrastructure.git_cli import GitCli
from specguard.infrastructure.git_objects import batches
from specguard.infrastructure.project_files import ProjectFiles


def _excluded(git: GitCli, folders: list[str]) -> set[str]:
    """Return those folders that an exclude names as a whole and that hold no tracked file.

    Git puts a name with a quote or a control character in quotes, so such a folder is not
    recognised, and its files are pinned one by one.
    """
    plain = git.overriding(("core.quotePath=false",))
    answers = (plain.probe("check-ignore", "--", *batch) for batch in batches(folders))
    return {folder for answer in answers for folder in (answer or "").split("\n")}


def _whole_folders(git: GitCli, paths: list[str]) -> Iterator[tuple[str, str]]:
    """Yield each path in a folder excluded as a whole, with the outermost such folder.

    Folders end in '/'. They are asked about from the top down, so the many inside
    node_modules/ never are.
    """
    depth, pending = 1, paths
    while pending := [path for path in pending if path.count("/") >= depth]:
        around = {path: "/".join(path.split("/")[:depth]) + "/" for path in pending}
        excluded = _excluded(git, sorted(set(around.values())))
        yield from ((path, folder) for path, folder in around.items() if folder in excluded)
        pending = [path for path in pending if around[path] not in excluded]
        depth += 1


def _reaches_out(path: str, folder: str) -> bool:
    """Return True for runner configuration in folder that takes effect outside it."""
    return not f"{steered_folder(path)}/".startswith(folder) and steers_checks(path)


def pinning_hidden_files(git: GitCli, root: Path, changes: list[FileChange]) -> list[FileChange]:
    """Return changes, each hidden one with its pin (see FileChange).

    Args:
        git: Runs git in the project root.
        root: Absolute project root, where the files are hashed.
        changes: Every change, hidden or not.
    """
    files = ProjectFiles(root)
    names = {change.path: change.path for change in changes if change.hidden_by}
    folders = _whole_folders(git, list(names))
    names |= {path: folder for path, folder in folders if not _reaches_out(path, folder)}
    digests = {name: files.digest(name) for name in set(names.values())}
    pins = {name: LockedFile(path=name, sha256=sha) for name, sha in digests.items() if sha}
    return [
        change.model_copy(update={"pin": pins.get(names[change.path])})
        if change.path in names
        else change
        for change in changes
    ]
