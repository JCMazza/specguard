"""The gates `specguard check` runs, and the order in which it reports them."""

from specguard.domain.ports import SourceReaderPort, VerificationRulePort
from specguard.domain.system_ports import BaseReaderPort, LockedFilesPort
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.base_comparison import BaseComparison
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.invariant_cmd_rule import InvariantCommandRule
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.spec_integrity_rule import SpecIntegrityRule
from specguard.rules.tests_added_rule import TestsAddedRule
from specguard.rules.touched_files_rule import TouchedFilesRule


def gates(
    reader: SourceReaderPort,
    base: BaseReaderPort,
    locked: LockedFilesPort,
    commands: InvariantCommandRule,
) -> tuple[VerificationRulePort, ...]:
    """Return every gate in report order: cheap static gates first, commands last.

    Args:
        reader: Reads the project's files as they are now.
        base: Reads them as they were at the spec's base commit.
        locked: Hashes the files the spec locks.
        commands: The gate that runs the invariant commands.
    """
    compared = BaseComparison(reader, base)
    return (
        LineLimitRule(),
        SpecIntegrityRule(),
        TouchedFilesRule(compared),
        DiffBudgetRule(reader),
        TestsAddedRule(compared),
        AntiSlopRule(reader),
        LockedTestRule(locked),
        commands,
    )
