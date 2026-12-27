"""Where a project root lies in its git repository, for a person who may not have meant it."""

from specguard.domain.ports import SpecRepositoryPort


def nested_directory(repo: SpecRepositoryPort) -> str | None:
    """Return the project root when it is a sub-directory of a git repository, else None."""
    return None if repo.enclosing_repository in {None, repo.root} else repo.root


class PlacementService:
    """Tells a root that is a project of its own from one inside a larger repository."""

    def __init__(self, repo: SpecRepositoryPort) -> None:
        """Create the service; repo knows the root and the repository around it."""
        self._repo = repo

    def nested_root(self) -> str | None:
        """Name the root when it is a sub-directory of a repository, else return None.

        A package of a monorepo is a legitimate root, so this is a remark, not a refusal.
        """
        root, top = nested_directory(self._repo), self._repo.enclosing_repository
        if root is None:
            return None
        return (
            f"Project root: {root}, a sub-directory of the git repository {top}. "
            f'If you meant the whole repository, pass -C "{top}".'
        )
