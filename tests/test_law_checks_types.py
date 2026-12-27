"""Each typing-law detector catches a violating snippet and accepts a compliant one."""

import ast
from collections.abc import Callable

import pytest

from tests.law_checks_frozen import unfrozen_violations
from tests.law_checks_types import any_usages, dict_return_violations

Detector = Callable[[ast.AST], list[str]]
FROZEN = "model_config = ConfigDict(frozen=True)"

ANY_CASES = [
    ("name", "x: Any = 1", "x: object = 1"),
    ("attribute", "import typing\nx: typing.Any = 1", "x: int = 1"),
    ("alias", "from typing import Any as A\nx: A = 1", "from typing import cast"),
    ("string", "def f(x: 'list[Any]') -> None: ...", "def f(x: 'int') -> None: ..."),
    ("nested-string", "x: \"list['Any']\" = []", "x: \"list['int']\" = []"),
    (
        "annotated",
        "x: Annotated['Any', Opt(help='h')] = 1",
        "x: Annotated[int, Opt(help='Any old text!')] = 1",
    ),
    ("union", "x: 'int' | 'Any' = 1", "x: Literal['Any', 'not a type'] = 1"),
    ("cast", "x = cast('typing.Any', raw)", "x = cast('int', 'Any')"),
    ("callable", "f: Callable[['typing.Any'], None] = g", "f: Callable[['int'], None] = g"),
    ("type-alias", "type J = dict[str, 'typing.Any']", "type J = dict[str, 'int']"),
    ("class-base", "class C(Box['typing.Any']): ...", "class C(Box['int']): ..."),
]
DICT_CASES = [
    ("bare", "def f() -> dict[str, int]: ...", "def f() -> tuple[int, ...]: ..."),
    ("attribute", "def f() -> typing.Dict: ...", "def f() -> int: ..."),
    ("optional", "def f() -> dict[str, int] | None: ...", "def f() -> int | None: ..."),
    ("quoted", "def f() -> 'dict[str, int]': ...", "def f() -> 'Mapping[str, int]': ..."),
    ("nested", "def f() -> list[dict[str, object]]: ...", "def f(x: dict[str, int]) -> int: ..."),
    ("async", "async def f() -> Optional['dict[str, int]']: ...", "async def f(): ..."),
]
FROZEN_CASES = [
    ("bare-dataclass", "@dataclass\nclass C: ...", "@dataclass(frozen=True)\nclass C: ..."),
    (
        "dataclass-options",
        "@dataclasses.dataclass(slots=True)\nclass C: ...",
        "@dataclasses.dataclass(frozen=True, slots=True)\nclass C: ...",
    ),
    ("dataclass-thawed", "@dataclass(frozen=False)\nclass C: ...", "class C: ..."),
    ("model", "class M(BaseModel): ...", f"class M(BaseModel):\n    {FROZEN}"),
    (
        "model-other-config",
        "class M(pydantic.BaseModel):\n    model_config = ConfigDict(extra='forbid')",
        "class M(FrozenModel): ...",
    ),
    ("model-frozen-field", "class M(BaseModel):\n    x: int = Field(frozen=True)", "x = 1"),
]
CASES: list[tuple[str, Detector, str, str]] = [
    *((f"any-{name}", any_usages, bad, good) for name, bad, good in ANY_CASES),
    *((f"dict-{name}", dict_return_violations, bad, good) for name, bad, good in DICT_CASES),
    *((f"frozen-{name}", unfrozen_violations, bad, good) for name, bad, good in FROZEN_CASES),
]


@pytest.mark.parametrize(
    ("detector", "bad", "good"), [c[1:] for c in CASES], ids=[c[0] for c in CASES]
)
def test_detector_catches_bad_and_accepts_good(detector: Detector, bad: str, good: str) -> None:
    """The detector registered for each law flags the bad snippet and passes the good one."""
    assert detector(ast.parse(bad)) != []
    assert detector(ast.parse(good)) == []
