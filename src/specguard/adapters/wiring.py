"""Composition root: the only place concrete adapters are bound to ports."""

import os
from dataclasses import dataclass
from pathlib import Path

from specguard.domain.ports import VerificationRulePort
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.invariant_cmd_rule import DEFAULT_TIMEOUT_S, InvariantCommandRule
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.tests_added_rule import TestsAddedRule
from specguard.rules.touched_files_rule import TouchedFilesRule
from specguard.services.assumption_service import AssumptionService
from specguard.services.spec_service import SpecService
from specguard.services.verifier_service import VerifierService

ROOT_ENV = "SPECGUARD_ROOT"


@dataclass(frozen=True)
class Services:
    """The fully wired use cases that driving adapters (CLI, MCP) may call.

    Attributes:
        spec: Spec lifecycle use cases.
        assumptions: Assumption logging use cases.
        verifier: Verification gates.
    """

    spec: SpecService
    assumptions: AssumptionService
    verifier: VerifierService


def project_root() -> Path:
    """Return $SPECGUARD_ROOT if set and non-empty, else the working directory."""
    return Path(os.environ.get(ROOT_ENV) or Path.cwd())


def build_services(root: Path, invariant_timeout_s: float = DEFAULT_TIMEOUT_S) -> Services:
    """Wire the filesystem, git and subprocess adapters into the services.

    Args:
        root: Project root that specs, git and invariant commands operate in.
        invariant_timeout_s: Per-invariant command timeout.
    """
    repo = FsSpecRepository(root)
    runner = SubprocessRunner(root.resolve())
    # Report order: cheap static gates first, the expensive command gate last.
    rules: tuple[VerificationRulePort, ...] = (
        LineLimitRule(),
        TouchedFilesRule(),
        DiffBudgetRule(repo),
        TestsAddedRule(),
        AntiSlopRule(repo),
        LockedTestRule(),
        InvariantCommandRule(runner, invariant_timeout_s),
    )
    changes = GitChangeSet(runner)
    return Services(
        spec=SpecService(repo, changes),
        assumptions=AssumptionService(repo),
        verifier=VerifierService(repo, changes, rules),
    )
