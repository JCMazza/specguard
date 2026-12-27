"""Per-spec policy: optional knobs that tune how strict the verification gates are."""

from typing import Annotated

from pydantic import Field

from specguard.domain.base import FrozenModel

# `go test` runs a file only when its name ends in _test.go, so Go has a spelling of its own.
DEFAULT_LOCKED_PATTERNS = ("*.locked.test.*", "*_locked_test.go")

Pattern = Annotated[str, Field(min_length=1)]


class Policy(FrozenModel):
    """Gate settings a spec may override; every field has a lenient default.

    Attributes:
        require_tests: Fail (rather than warn) when no test file gained lines.
        strict_scope: Fail (rather than warn) when a file outside `touches` changed.
        max_changed_files: Most files the change may touch, or None for no limit.
        max_diff_lines: Most added + deleted lines allowed, or None for no limit.
        locked_patterns: Case-sensitive fnmatch patterns of the files an approval locks.
            A pattern containing '/' is matched against the project-relative path, any
            other against the file name; an empty tuple locks nothing.
    """

    require_tests: bool = False
    strict_scope: bool = False
    max_changed_files: int | None = Field(default=None, ge=1)
    max_diff_lines: int | None = Field(default=None, ge=1)
    locked_patterns: tuple[Pattern, ...] = DEFAULT_LOCKED_PATTERNS
