"""Verifies that every file the spec declares in `touches` was actually modified."""

import unicodedata
from collections.abc import Set as AbstractSet

from specguard.domain.results import RuleResult, RuleStatus, VerificationContext
from specguard.rules.base_comparison import BaseComparison
from specguard.rules.paths import is_bookkeeping
from specguard.rules.result import result
from specguard.rules.slight_changes import remarked

OWN_FILE = (
    "The spec declares its own file, which changes with every edit and proves nothing. "
    "Remove it from touches."
)
# What a change outside `touches` costs, keyed by policy.strict_scope.
_OUTSIDE_SCOPE: dict[bool, tuple[RuleStatus, str]] = {
    False: (RuleStatus.WARN, "Files changed outside spec scope."),
    True: (
        RuleStatus.FAIL,
        "Files changed outside spec scope, which strict_scope forbids. Revert them, or ask "
        "the user to add them to touches.",
    ),
}


def _folded(path: str) -> str:
    """Return path as a filesystem that ignores letter case and Unicode form would match it."""
    return unicodedata.normalize("NFC", path).casefold()


def _untouched(declared: AbstractSet[str], changed: AbstractSet[str]) -> list[str]:
    """List the declared files git does not report, sorted.

    Windows and macOS open a file under spellings git does not use, so a declared path
    that differs from a changed one only in case or Unicode form is listed with that path.
    """
    near = {_folded(path): path for path in changed - declared}
    missing = ((path, near.get(_folded(path))) for path in sorted(declared - changed))
    return [
        f"{path} (git reports {twin}: check the spelling in touches)" if twin else path
        for path, twin in missing
    ]


class TouchedFilesRule:
    """Fails on untouched declared files; warns, or fails under strict_scope, on scope creep."""

    def __init__(self, compared: BaseComparison) -> None:
        """Create the rule; compared tells what the change to a declared file amounts to."""
        self._compared = compared

    @property
    def rule_id(self) -> str:
        """Identifier shown in reports."""
        return "touched-files"

    def evaluate(self, ctx: VerificationContext) -> RuleResult:
        """Compare declared `touches` with the change set, each path exactly as git reports it."""
        spec, spec_path = ctx.loaded.spec, ctx.loaded.path
        declared, changed = set(spec.touches), set(ctx.changed_files)
        own = sorted(path for path in declared if _folded(path) == _folded(spec_path))
        if own:
            return result(self.rule_id, RuleStatus.FAIL, OWN_FILE, own)
        slight = self._compared.slight_changes(ctx)
        untouched = sorted([*_untouched(declared, changed), *slight.layout])
        if untouched:
            message = "Declared files were not modified."
            return result(self.rule_id, RuleStatus.FAIL, message, untouched)
        undeclared = sorted(p for p in changed - declared if not is_bookkeeping(p, spec_path))
        if undeclared:
            status, message = _OUTSIDE_SCOPE[spec.policy.strict_scope]
            return remarked(result(self.rule_id, status, message, undeclared), slight)
        message = f"All {len(declared)} declared files modified."
        return remarked(result(self.rule_id, RuleStatus.PASS, message), slight)
