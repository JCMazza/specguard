"""The immutability detector flags every spelling of mutable data and accepts the frozen ones."""

import ast

import pytest

from tests.law_checks_frozen import unfrozen_violations

ROOT = "class M(BaseModel):\n    model_config"
CHILD = "class M(FrozenModel):\n    model_config"
FROZEN_ROOT = ROOT + " = ConfigDict(frozen=True)"
ALIASED = (
    FROZEN_ROOT + "\n    spare: ClassVar[ConfigDict] = model_config\n    spare['frozen'] = False"
)
NESTED = (
    "class M(FrozenModel):\n"
    "    class Inner(FrozenModel):\n"
    "        model_config = ConfigDict(extra='forbid')\n"
    "    def load(self):\n"
    "        model_config = self.read()\n"
    "    async def fetch(self):\n"
    "        model_config = await self.get()\n"
)
MUTABLE = [
    ("dataclass", "@dataclass\nclass C: ..."),
    ("dataclass-options", "@dataclasses.dataclass(slots=True)\nclass C: ..."),
    ("dataclass-thawed", "@dataclass(frozen=False)\nclass C: ..."),
    ("dataclass-unpacked", "@dataclass(**OPTIONS)\nclass C: ..."),
    ("dataclass-renamed", "from dataclasses import dataclass as record"),
    ("model", "class M(BaseModel): ..."),
    ("model-other-config", "class M(pydantic.BaseModel):\n    model_config = {'extra': 'forbid'}"),
    ("model-frozen-field", "class M(BaseModel):\n    x: int = Field(frozen=True)"),
    ("model-config-replaced", ROOT + " = ConfigDict(frozen=True)\n    model_config = {}"),
    ("model-renamed", "from pydantic import BaseModel as Base"),
    ("root-model", "class M(RootModel[list[int]]): ..."),
    ("thawed", CHILD + " = ConfigDict(frozen=False)"),
    ("thawed-annotated", CHILD + ": ClassVar[ConfigDict] = ConfigDict(frozen=False)"),
    ("thawed-dict", CHILD + " = {'frozen': False}"),
    ("thawed-keyword", "class M(FrozenModel, frozen=False): ..."),
    ("computed", CHILD + " = ConfigDict(frozen=STRICT)"),
    ("unreadable-name", CHILD + " = SHARED"),
    ("unreadable-call", CHILD + " = shared_config()"),
    ("unreadable-arguments", CHILD + " = ConfigDict(SHARED)"),
    ("unreadable-unpacking", CHILD + " = ConfigDict(**SHARED)"),
    ("unreadable-dict", CHILD + " = {'frozen': True, **SHARED}"),
    ("unreadable-key", CHILD + " = {KEY: False}"),
    ("unreadable-keywords", "class M(FrozenModel, **OPTIONS): ..."),
    ("hidden-chained", CHILD + " = _spare = ConfigDict(frozen=False)"),
    ("hidden-tuple", CHILD + ", _spare = ConfigDict(frozen=False), 1"),
    ("hidden-update", FROZEN_ROOT + "\n    model_config |= THAW"),
    ("hidden-walrus", "class M(FrozenModel):\n    (model_config := ConfigDict(frozen=False))"),
    ("hidden-branch", "class M(FrozenModel):\n    if THAW:\n        model_config = THAW"),
    ("changed-item", FROZEN_ROOT + "\n    model_config['frozen'] = False"),
    ("changed-update", FROZEN_ROOT + "\n    model_config.update(frozen=False)"),
    ("changed-delete", FROZEN_ROOT + "\n    del model_config['frozen']"),
    ("changed-through-alias", ALIASED),
]
FROZEN = [
    ("dataclass", "@dataclass(frozen=True)\nclass C: ..."),
    ("dataclass-options", "@dataclasses.dataclass(frozen=True, slots=True)\nclass C: ..."),
    ("dataclass-unpacked", "@dataclass(frozen=True, **OPTIONS)\nclass C: ..."),
    ("plain-class", "@final\nclass C(Base, metaclass=Meta): ..."),
    ("model", ROOT + " = ConfigDict(frozen=True)"),
    ("model-annotated", ROOT + ": ClassVar[ConfigDict] = ConfigDict(frozen=True)"),
    ("model-dict", ROOT + " = {'frozen': True, 'extra': 'forbid'}"),
    ("model-keyword", "class M(pydantic.BaseModel, frozen=True): ..."),
    ("model-config-replaced", ROOT + " = {}\n    model_config = ConfigDict(frozen=True)"),
    ("root-model", "class M(RootModel[list[int]], frozen=True): ..."),
    ("child", "class M(FrozenModel):\n    x: int = 1\n    _hits = 0"),
    ("child-other-config", CHILD + " = ConfigDict(extra='forbid')"),
    ("child-other-keyword", "class M(FrozenModel, extra='allow'): ..."),
    ("config-in-nested-scopes", NESTED),
    ("imports", "from dataclasses import dataclass\nfrom pydantic import BaseModel as BaseModel"),
]


@pytest.mark.parametrize("source", [c[1] for c in MUTABLE], ids=[c[0] for c in MUTABLE])
def test_mutable_data_is_flagged(source: str) -> None:
    """A class left mutable, thawed, or frozen in a way the detector cannot read, fails."""
    assert unfrozen_violations(ast.parse(source)) != []


@pytest.mark.parametrize("source", [c[1] for c in FROZEN], ids=[c[0] for c in FROZEN])
def test_frozen_data_is_accepted(source: str) -> None:
    """Every way of writing frozen=True out, and inheriting it untouched, passes."""
    assert unfrozen_violations(ast.parse(source)) == []


def test_each_violation_names_the_line_the_class_and_what_was_found() -> None:
    """The message tells a missing `frozen` from one set to something else."""
    source = (
        "from pydantic import BaseModel as Base\n"
        "@dataclass\n"
        "class A: ...\n"
        "class B(FrozenModel):\n"
        "    model_config = ConfigDict(frozen=not STRICT)\n"
    )
    assert unfrozen_violations(ast.parse(source)) == [
        "line 3: A does not set frozen=True",
        "line 5: B takes frozen from 'not STRICT', not the literal True",
        "line 1: import BaseModel under its own name, not as Base",
    ]
