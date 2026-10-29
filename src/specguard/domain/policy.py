"""Per-spec policy: optional knobs that tune how strict the verification gates are."""

from typing import Annotated

from pydantic import Field

from specguard.domain.base import FrozenModel

DEFAULT_LOCKED_PATTERNS = ("*.locked.test.*",)

Pattern = Annotated[str, Field(min_length=1)]


class Policy(FrozenModel):
    """Gate settings a spec may override; every field has a lenient default.

    Attributes:
        require_tests: Fail (rather than warn) when no test file gained lines.
        max_changed_files: Most files the change may touch, or None for no limit.
        max_diff_lines: Most added + deleted lines allowed, or None for no limit.
        locked_patterns: fnmatch patterns (on file names) of locked acceptance tests;
            an empty tuple explicitly disables locked-test protection.
    """

    require_tests: bool = False
    max_changed_files: int | None = Field(default=None, ge=1)
    max_diff_lines: int | None = Field(default=None, ge=1)
    locked_patterns: tuple[Pattern, ...] = DEFAULT_LOCKED_PATTERNS
