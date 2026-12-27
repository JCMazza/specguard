"""The gates that judge the files of a project, in the order `specguard check` reports them."""

from specguard.domain.ports import SourceReaderPort, VerificationRulePort
from specguard.domain.system_ports import BaseReaderPort, LockedFilesPort
from specguard.rules.anti_slop_rule import AntiSlopRule
from specguard.rules.base_comparison import BaseComparison
from specguard.rules.diff_budget_rule import DiffBudgetRule
from specguard.rules.line_limit_rule import LineLimitRule
from specguard.rules.locked_test_rule import LockedTestRule
from specguard.rules.spec_integrity_rule import SpecIntegrityRule
from specguard.rules.tests_added_rule import TestsAddedRule
from specguard.rules.touched_files_rule import TouchedFilesRule


def file_gates(
    reader: SourceReaderPort, base: BaseReaderPort, locked: LockedFilesPort
) -> tuple[VerificationRulePort, ...]:
    """Return every gate but the one that runs the check commands, in report order.

    Args:
        reader: Reads the project's files as they are now.
        base: Reads them as they were at the spec's base commit.
        locked: Hashes the files the spec locks.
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
    )
