"""Parses raw `.spec.yaml` / `.spec.toml` text into a validated AtomicSpec."""

import logging
import tomllib
from collections.abc import Callable

import yaml
from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import AtomicSpec

logger = logging.getLogger(__name__)

Loader = Callable[[str], object]


def _load_yaml(text: str) -> object:
    loaded: object = yaml.safe_load(text)
    return loaded


_LOADERS: dict[str, Loader] = {
    ".yaml": _load_yaml,
    ".yml": _load_yaml,
    ".toml": tomllib.loads,
}
SUPPORTED_SUFFIXES = tuple(_LOADERS)


def parse_spec(text: str, suffix: str, source: str) -> AtomicSpec:
    """Decode text with the loader for suffix and validate it as an AtomicSpec."""
    loader = _LOADERS.get(suffix.lower())
    if loader is None:
        msg = f"{source}: unsupported spec format '{suffix}' (use {', '.join(_LOADERS)})"
        raise SpecValidationError(msg)
    try:
        return AtomicSpec.model_validate(loader(text))
    except (yaml.YAMLError, tomllib.TOMLDecodeError) as exc:
        logger.debug("Spec decode failure in %s", source, exc_info=True)
        msg = f"{source}: malformed {suffix} - {exc}"
        raise SpecValidationError(msg) from exc
    except ValidationError as exc:
        errors = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
        msg = f"{source}: invalid spec - {errors}"
        raise SpecValidationError(msg) from exc
