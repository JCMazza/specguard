"""Parses raw `.spec.yaml` / `.spec.toml` text into a validated AtomicSpec."""

import logging
import tomllib
from collections.abc import Callable

import yaml
from pydantic import ValidationError

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import AtomicSpec
from specguard.infrastructure.strict_yaml import load_yaml

logger = logging.getLogger(__name__)

Loader = Callable[[str], object]


# Strategy table keyed by lowercase suffix; adding a format is one entry here.
_LOADERS: dict[str, Loader] = {
    ".yaml": load_yaml,
    ".yml": load_yaml,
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


# What a loader raises for text it cannot decode. ValueError covers TOMLDecodeError and the
# numbers YAML's grammar accepts but Python cannot build (`0x_`, or more digits than int()
# converts); both parsers recurse once per level of nesting.
_DECODE_ERRORS = (yaml.YAMLError, ValueError, RecursionError)


def _marked(exc: yaml.MarkedYAMLError) -> str:
    """Join PyYAML's context and problem, each with the line its mark points at.

    Both lines matter: an unclosed quote is found at the end of the file but opened earlier.
    """
    parts = ((exc.context, exc.context_mark), (exc.problem, exc.problem_mark))
    return ", ".join(f"{text} (line {mark.line + 1})" for text, mark in parts if text and mark)


def _reason(exc: Exception) -> str:
    """Describe a decoding failure on one line, with line numbers when YAML gives them."""
    text = str(exc)
    if isinstance(exc, RecursionError):
        text = "the document is nested too deeply"
    elif isinstance(exc, yaml.MarkedYAMLError):
        text = _marked(exc) or text
    return " ".join(text.split())


def _decode(text: str, suffix: str, source: str) -> object:
    """Decode text with the loader for suffix into plain data.

    Raises:
        SpecValidationError: Unsupported format or malformed document.
    """
    loader = _loader_for(suffix, source)
    try:
        return loader(text)
    except _DECODE_ERRORS as exc:
        logger.debug("Spec decode failure in %s", source, exc_info=True)
        msg = f"{source}: malformed {suffix} - {_reason(exc)}"
        raise SpecValidationError(msg) from exc


def _describe(exc: ValidationError) -> str:
    """Flatten Pydantic's nested errors into "field.path: message" pairs."""
    return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())


def parse_spec(text: str, suffix: str, source: str) -> AtomicSpec:
    """Decode text with the loader for suffix and validate it as an AtomicSpec.

    The two steps fail separately: Pydantic's ValidationError is a ValueError, which the
    decoding step has to catch.

    Args:
        text: Raw file contents.
        suffix: File suffix such as '.yaml' or '.toml' (case-insensitive).
        source: Label used in error messages, usually the file path.

    Returns:
        The validated spec.

    Raises:
        SpecValidationError: Unsupported format, malformed document or schema errors.
    """
    data = _decode(text, suffix, source)
    try:
        return AtomicSpec.model_validate(data)
    except ValidationError as exc:
        msg = f"{source}: invalid spec - {_describe(exc)}"
        raise SpecValidationError(msg) from exc
