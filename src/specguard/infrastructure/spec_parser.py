"""Parses raw `.spec.yaml` / `.spec.toml` text into a validated AtomicSpec."""

import logging
import tomllib
from collections import Counter
from collections.abc import Callable

import yaml
from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import AtomicSpec

logger = logging.getLogger(__name__)

Loader = Callable[[str], object]


def _reject_duplicate_keys(root: yaml.Node) -> None:
    """Fail on repeated mapping keys, which YAML would otherwise resolve as 'last one wins'.

    A second `invariants:` block could silently replace the one a reviewer read. The walk
    is iterative and tracks visited nodes, so recursive aliases (&a [*a]) terminate.
    """
    pending, seen = [root], set[int]()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, yaml.MappingNode):
            counts = Counter(str(key.value) for key, _ in node.value)
            repeated = sorted(key for key, count in counts.items() if count > 1)
            if repeated:
                line = node.start_mark.line + 1
                raise yaml.YAMLError(
                    f"duplicate key(s) {', '.join(repeated)} in mapping at line {line}"
                )
            pending += [value for _, value in node.value]
        elif isinstance(node, yaml.SequenceNode):
            pending += node.value


def _load_yaml(text: str) -> object:
    """Decode YAML safely (no arbitrary object construction), rejecting duplicate keys."""
    loader = yaml.SafeLoader(text)
    try:
        root = loader.get_single_node()
    finally:
        loader.dispose()
    if root is not None:
        _reject_duplicate_keys(root)
    loaded: object = yaml.safe_load(text)
    return loaded


# Strategy table keyed by lowercase suffix; adding a format is one entry here.
_LOADERS: dict[str, Loader] = {
    ".yaml": _load_yaml,
    ".yml": _load_yaml,
    ".toml": tomllib.loads,
}
SUPPORTED_SUFFIXES = tuple(_LOADERS)


def _loader_for(suffix: str, source: str) -> Loader:
    """Return the loader registered for suffix, or raise naming the supported formats."""
    loader = _LOADERS.get(suffix.lower())
    if loader is None:
        msg = f"{source}: unsupported spec format '{suffix}' (use {', '.join(SUPPORTED_SUFFIXES)})"
        raise SpecValidationError(msg)
    return loader


def _describe(exc: ValidationError) -> str:
    """Flatten Pydantic's nested errors into "field.path: message" pairs."""
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())


def parse_spec(text: str, suffix: str, source: str) -> AtomicSpec:
    """Decode text with the loader for suffix and validate it as an AtomicSpec.

    Args:
        text: Raw file contents.
        suffix: File suffix such as '.yaml' or '.toml' (case-insensitive).
        source: Label used in error messages, usually the file path.

    Returns:
        The validated spec.

    Raises:
        SpecValidationError: Unsupported format, malformed document or schema errors.
    """
    loader = _loader_for(suffix, source)
    try:
        return AtomicSpec.model_validate(loader(text))
    except (yaml.YAMLError, tomllib.TOMLDecodeError) as exc:
        logger.debug("Spec decode failure in %s", source, exc_info=True)
        msg = f"{source}: malformed {suffix} - {exc}"
        raise SpecValidationError(msg) from exc
    except ValidationError as exc:
        msg = f"{source}: invalid spec - {_describe(exc)}"
        raise SpecValidationError(msg) from exc
