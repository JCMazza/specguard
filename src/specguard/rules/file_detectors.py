"""Chooses the detector for a file by its suffix and turns parser failures into findings."""

import posixpath
import sys
from collections.abc import Callable
from tokenize import TokenError

from specguard.rules.markdown_markers import markdown_markers
from specguard.rules.slop_detectors import python_markers, python_stubs, text_markers

Detector = Callable[[str], list[str]]
_RUNTIME = f"Python {sys.version_info.major}.{sys.version_info.minor}"


def _guarded(detector: Detector) -> Detector:
    """Report source the interpreter cannot analyse as one finding instead of crashing."""

    def scan(source: str) -> list[str]:
        """Run detector, converting a parser failure into a single finding."""
        try:
            return detector(source)
        except RecursionError:
            return [f"too deeply nested for {_RUNTIME} to analyse"]
        except (SyntaxError, ValueError, TokenError) as exc:
            # The file may be valid for a newer Python than the one running specguard, so
            # the finding names the interpreter rather than calling the code broken.
            return [f"not parseable by {_RUNTIME}, which runs specguard: {exc}"]

    return scan


def _python_findings(source: str) -> list[str]:
    """Stub bodies and NotImplementedError raises, then comment and docstring markers."""
    return python_stubs(source) + python_markers(source)


# Strategy table keyed by lower-case suffix; anything unlisted gets the line scan.
# .pyi files are declarations only, so placeholder bodies are expected there.
_DETECTORS: dict[str, Detector] = {
    ".py": _guarded(_python_findings),
    ".pyi": _guarded(python_markers),
    ".md": markdown_markers,
    ".markdown": markdown_markers,
}


def findings_in(path: str, source: str) -> list[str]:
    """Return the unfinished-work findings in source, read as the file type path names."""
    suffix = posixpath.splitext(path)[1].lower()
    return _DETECTORS.get(suffix, text_markers)(source)
