"""Verifies that every file the spec declares in `touches` was modified, and no other one."""

import unicodedata
from collections.abc import Set as AbstractSet

from specguard.domain.results import RuleResult, VerificationContext
from specguard.rules.base_comparison import BaseComparison
from specguard.rules.paths import is_bookkeeping
from specguard.rules.scope_concerns import (
    combined,
    declared_concerns,
    undeclared_concerns,
    unknown_concern,
)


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
        f"{path} (git reports {twin}: check the spelling in touches)"
        if twin
        else f"{path} (not modified)"
        for path, twin in missing
    ]


def _all_modified(count: int) -> str:
    """Word a pass for this many declared files."""
    return (
        "The declared file was modified." if count == 1 else f"All {count} declared files modified."
    )


class TouchedFilesRule:
    """Fails on untouched declared files and undeclared runner configuration.

    Any other change outside the scope is a warning, or a failure under strict_scope.
    """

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
        own = {path for path in declared if _folded(path) == _folded(spec_path)}
        undeclared = [
            change
            for change in ctx.diff
            if change.path not in declared and not is_bookkeeping(change.path, spec_path)
        ]
        concerns = (
            unknown_concern(ctx.diff),
            *declared_concerns(
                sorted(own),
                _untouched(declared - own, changed),
                self._compared.slight_changes(ctx),
            ),
            *undeclared_concerns(undeclared, strict_scope=spec.policy.strict_scope),
        )
        return combined(self.rule_id, concerns, _all_modified(len(declared)))
