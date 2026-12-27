"""Read what a class statement sets `frozen` to, from keyword arguments and `model_config`.

Both readers return the expressions that decide `frozen`. What they cannot read (a shared
config, `**options`, a `model_config` bound in an unusual way or used after it is set)
comes back as it stands, so a caller that accepts only the literal True refuses it.
"""

import ast

from tests.law_checks_types import type_name


def keyword_values(keywords: list[ast.keyword]) -> list[ast.expr]:
    """Return what the keywords pass as `frozen`: its own value, else every `**mapping`.

    Python rejects a mapping that repeats an explicit keyword, so an explicit value is final.
    """
    explicit = [k.value for k in keywords if k.arg == "frozen"]
    return explicit or [k.value for k in keywords if k.arg is None]


def _configured(config: ast.expr) -> list[ast.expr]:
    """Return what a `model_config` value sets `frozen` to ([] if it leaves it alone).

    `ConfigDict(...)` and a dict literal can be read. In a literal a later entry wins, so
    `**mapping` and computed keys count as well. Any other value is returned whole.
    """
    match config:
        case ast.Call(func=func, args=[], keywords=keywords) if type_name(func) == "ConfigDict":
            return keyword_values(keywords)
        case ast.Dict(keys=keys, values=values):
            entries = zip(keys, values, strict=True)
            return [v for k, v in entries if not isinstance(k, ast.Constant) or k.value == "frozen"]
        case _:
            return [config]


def _config_value(stmt: ast.stmt) -> ast.expr | None:
    """Return the value a statement gives `model_config` (None if that variable is not in it).

    Only a plain assignment can be read. Any other statement holding the name as a
    variable yields that name, which is never the literal True: another way to bind it
    (a chained or tuple target, `:=`, `|=`, one under `if`), a change in place
    (`model_config[...] = ...`, `.update()`), and a read, since a second name for the
    config could change it unseen. Nested classes and functions are skipped, and a
    binding that spells no variable (an import alias, a `match` capture) is not seen.
    """
    match stmt:
        case ast.Assign(targets=[ast.Name(id="model_config")], value=value):
            return value
        case ast.AnnAssign(target=ast.Name(id="model_config"), value=ast.expr() as value):
            return value
        case ast.ClassDef() | ast.FunctionDef() | ast.AsyncFunctionDef():
            return None
        case _:
            names = (node for node in ast.walk(stmt) if isinstance(node, ast.Name))
            return next((name for name in names if name.id == "model_config"), None)


def config_values(body: list[ast.stmt]) -> list[ast.expr]:
    """Return what the last statement of a class body to use `model_config` sets `frozen` to."""
    used = [value for value in map(_config_value, body) if value is not None]
    return [v for config in used[-1:] for v in _configured(config)]
