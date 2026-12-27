"""The part of the composition root that assembles the gates `specguard check` runs."""

import sys
from pathlib import Path

from specguard.domain.ports import SourceReaderPort
from specguard.domain.system_ports import BaseReaderPort, CommandRunnerPort, LockedFilesPort
from specguard.infrastructure.own_interpreter import OwnInterpreterHint
from specguard.rules.gates import file_gates
from specguard.rules.invariant_cmd_rule import InvariantCommandRule
from specguard.rules.nested_root import with_unseen_remark
from specguard.services.gate_set import GateSet


def check_commands(runner: CommandRunnerPort, timeout_s: float) -> InvariantCommandRule:
    """Return the gate that runs a spec's commands and recognises specguard's own Python."""
    return InvariantCommandRule(OwnInterpreterHint(runner, Path(sys.executable).parent), timeout_s)


def gate_set(
    commands: InvariantCommandRule,
    reader: SourceReaderPort,
    base: BaseReaderPort,
    locked: LockedFilesPort,
    *,
    nested: bool,
) -> GateSet:
    """Return every gate as it reports on this root.

    Args:
        commands: Runs the spec's check commands.
        reader: Reads the project's files as they are now.
        base: Reads them as they were at the spec's base commit.
        locked: Hashes the files the spec locks.
        nested: The root is a sub-directory of its repository, which hides part of the diff.
    """
    judges = file_gates(reader, base, locked)
    return GateSet(locked, commands, with_unseen_remark(judges) if nested else judges)
