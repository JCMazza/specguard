"""Composition root: the only place concrete adapters are bound to ports."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from specguard.adapters.gate_wiring import check_commands, gate_set
from specguard.adapters.root_check import existing_root, working_directory
from specguard.infrastructure.environment import child_environment
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.git_base import GitBaseReader
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.repo_scanner import GitRepoScanner
from specguard.infrastructure.state_location import state_home
from specguard.infrastructure.state_placement import ROOT_ENV, outside_project
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.infrastructure.user_state import UserStateStore
from specguard.rules.invariant_cmd_rule import DEFAULT_TIMEOUT_S
from specguard.services.approval_service import ApprovalService
from specguard.services.assumption_service import AssumptionService
from specguard.services.framing_service import FramingService
from specguard.services.locked_snapshot import LockedSnapshotService
from specguard.services.placement_service import PlacementService
from specguard.services.spec_service import SpecService
from specguard.services.verifier_service import VerifierService


@dataclass(frozen=True)
class Services:
    """The fully wired use cases that driving adapters (CLI, MCP) may call.

    Attributes:
        spec: Spec lifecycle use cases.
        approval: What a person reviews before approving a spec.
        assumptions: Assumption logging use cases.
        verifier: Verification gates.
        framing: Cold-start grounding of rough task ideas.
        placement: Where the project root lies in its repository.
    """

    spec: SpecService
    approval: ApprovalService
    assumptions: AssumptionService
    verifier: VerifierService
    framing: FramingService
    placement: PlacementService


def project_root(chosen: Path | None = None) -> Path:
    """Return the directory to work in, absolute and spelled as it was given.

    Args:
        chosen: The root an entry point was given outright (the CLI's -C/--root).
            Without one it is $SPECGUARD_ROOT if set and non-empty, else the working
            directory. A relative root starts at the working directory as the shell
            spells it.

    Raises:
        ProjectRootError: That is not an existing directory.
    """
    given = existing_root(chosen or Path(os.environ.get(ROOT_ENV) or "."))
    # An absolute root is usable even where the working directory has been deleted.
    return given if given.is_absolute() else working_directory(os.environ, Path.cwd()) / given


def state_dir() -> Path:
    """Return $SPECGUARD_STATE_DIR if set and non-empty, else this platform's per-user location."""
    return state_home(sys.platform, os.environ, Path.home())


def _runners(root: Path) -> tuple[SubprocessRunner, SubprocessRunner]:
    """Return the runner for git and the one for invariant commands, both working in root.

    Git's output is parsed, so it has to arrive whole; only command output is capped. A git
    hook's GIT_DIR and friends must aim neither of them at the hook's own repository.
    """
    env = child_environment(os.environ)
    return SubprocessRunner(root, max_output_bytes=None, env=env), SubprocessRunner(root, env=env)


def build_services(root: Path, invariant_timeout_s: float = DEFAULT_TIMEOUT_S) -> Services:
    """Wire the filesystem, git, subprocess and per-user state adapters into the services.

    Args:
        root: Project root as it was given; git, commands and the state key use it resolved.
        invariant_timeout_s: Per-invariant command timeout.

    Raises:
        StateError: The state directory is relative or inside the project.
    """
    repo, resolved = FsSpecRepository(root), root.resolve()
    store = UserStateStore(outside_project(state_dir(), resolved), resolved)
    git, runner = _runners(resolved)
    changes, scanner = GitChangeSet(git, resolved), GitRepoScanner(git, resolved)
    locked, placement = LockedSnapshotService(scanner, repo), PlacementService(repo)
    commands, nested = check_commands(runner, invariant_timeout_s), placement.nested_root()
    gates = gate_set(commands, repo, GitBaseReader(git), locked, nested=nested is not None)
    return Services(
        spec=SpecService(repo, store, changes),
        approval=ApprovalService(repo, store, changes, locked, log=repo),
        assumptions=AssumptionService(repo, store),
        verifier=VerifierService(repo, store, changes, gates),
        framing=FramingService(scanner, repo),
        placement=placement,
    )
