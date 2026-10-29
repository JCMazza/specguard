"""Composition root: the only place concrete adapters are bound to ports."""

import os
from dataclasses import dataclass
from pathlib import Path

from specguard.domain.ports import VerificationRulePort
from specguard.infrastructure.fs_repository import FsSpecRepository
from specguard.infrastructure.git_changes import GitChangeSet
from specguard.infrastructure.subprocess_runner import SubprocessRunner
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.invariant_cmd_rule import DEFAULT_TIMEOUT_S, InvariantCommandRule
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.touched_files_rule import TouchedFilesRule
from specguard.services.spec_service import SpecService
from specguard.services.verifier_service import VerifierService

ROOT_ENV = "SPECGUARD_ROOT"


@dataclass(frozen=True)
class Services:
    spec: SpecService
    verifier: VerifierService


def project_root() -> Path:
    """Project root for long-lived adapters: $SPECGUARD_ROOT, else the working directory."""
    return Path(os.environ.get(ROOT_ENV) or Path.cwd())


def build_services(root: Path, invariant_timeout_s: float = DEFAULT_TIMEOUT_S) -> Services:
    """Wire the filesystem, git and subprocess adapters into the services."""
    repo = FsSpecRepository(root)
    runner = SubprocessRunner(root.resolve())
    rules: tuple[VerificationRulePort, ...] = (
        LineLimitRule(),
        TouchedFilesRule(),
        AntiSlopRule(repo),
        LockedTestRule(),
        InvariantCommandRule(runner, invariant_timeout_s),
    )
    return Services(
        spec=SpecService(repo),
        verifier=VerifierService(repo, GitChangeSet(runner), rules),
    )
