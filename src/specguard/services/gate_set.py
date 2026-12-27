"""The gates of one verification run, grouped by when they look at the project."""

from collections.abc import Sequence
from dataclasses import dataclass

from specguard.domain.ports import VerificationRulePort
from specguard.domain.system_ports import LockedFilesPort


@dataclass(frozen=True)
class GateSet:
    """What VerifierService runs: the check commands first, then every gate that judges files.

    Attributes:
        locked: Takes the snapshot of the locked files before any command runs.
        commands: Runs the spec's check commands. They execute code the agent wrote, which
            can edit any file, so nothing else is judged until they are done.
        judges: The gates that judge the files the commands left, in report order. The
            result of `commands` is reported after theirs.
    """

    locked: LockedFilesPort
    commands: VerificationRulePort
    judges: Sequence[VerificationRulePort]
