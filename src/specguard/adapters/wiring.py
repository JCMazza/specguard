"""Composition root: the only place concrete adapters are bound to ports."""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from specguard.adapters.root_check import existing_root, working_directory
from specguard.domain.ports import VerificationRulePort
from specguard.domain.system_ports import LockedFilesPort
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.repo_scanner import GitRepoScanner
from specguard.infrastructure.state_location import state_home
from specguard.infrastructure.state_placement import ROOT_ENV, outside_project
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.infrastructure.user_state import UserStateStore
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.invariant_cmd_rule import DEFAULT_TIMEOUT_S, InvariantCommandRule
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.spec_integrity_rule import SpecIntegrityRule
from specguard.rules.tests_added_rule import TestsAddedRule
from specguard.rules.touched_files_rule import TouchedFilesRule
from specguard.services.approval_service import ApprovalService
from specguard.services.assumption_service import AssumptionService
from specguard.services.framing_service import FramingService
from specguard.services.locked_snapshot import LockedSnapshotService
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
    """

    spec: SpecService
    approval: ApprovalService
    assumptions: AssumptionService
    verifier: VerifierService
    framing: FramingService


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


def _rules(
    repo: FsSpecRepository, runner: SubprocessRunner, locked: LockedFilesPort, timeout_s: float
) -> tuple[VerificationRulePort, ...]:
    """Return every gate in report order: cheap static gates first, commands last."""
    return (
        LineLimitRule(),
        SpecIntegrityRule(),
        TouchedFilesRule(),
        DiffBudgetRule(repo),
        TestsAddedRule(repo),
        AntiSlopRule(repo),
        LockedTestRule(locked),
        InvariantCommandRule(runner, timeout_s),
    )


def build_services(root: Path, invariant_timeout_s: float = DEFAULT_TIMEOUT_S) -> Services:
    """Wire the filesystem, git, subprocess and per-user state adapters into the services.

    Args:
        root: Project root that specs, git and invariant commands operate in.
        invariant_timeout_s: Per-invariant command timeout.

    Raises:
        StateError: The state directory is relative or inside the project.
    """
    # State is keyed by the resolved root; only the repository needs the given spelling.
    repo, resolved = FsSpecRepository(root), root.resolve()
    store = UserStateStore(outside_project(state_dir(), resolved), resolved)
    runner = SubprocessRunner(resolved)
    changes, scanner = GitChangeSet(runner), GitRepoScanner(runner, resolved)
    locked = LockedSnapshotService(scanner, repo)
    rules = _rules(repo, runner, locked, invariant_timeout_s)
    return Services(
        spec=SpecService(repo, store, changes),
        approval=ApprovalService(repo, store, changes, locked, log=repo),
        assumptions=AssumptionService(repo, store),
        verifier=VerifierService(repo, store, changes, rules),
        framing=FramingService(scanner, repo),
    )
