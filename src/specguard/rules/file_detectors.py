"""Chooses the detector for a file by its suffix and turns parser failures into findings."""

import posixpath
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from tokenize import TokenError

from specguard.rules.markdown_markers import markdown_markers
from specguard.rules.slop_detectors import python_markers, python_stubs, text_markers

Detector = Callable[[str], list[str]]
# What every kind of file is searched for.
_MARKER_WORDS = "marker words such as TODO"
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


@dataclass(frozen=True)
class FileScan:
    """How one kind of file is judged.

    Attributes:
        detect: Returns the findings in a source text.
        beyond_markers: What detect looks for besides marker words, "" for nothing.
    """

    detect: Detector
    beyond_markers: str = ""


# Strategy table keyed by lower-case suffix; anything unlisted gets the line scan.
# .pyi files are declarations only, so placeholder bodies are expected there.
_SCANS: dict[str, FileScan] = {
    ".py": FileScan(_guarded(_python_findings), "stub bodies in Python"),
    ".pyi": FileScan(_guarded(python_markers)),
    ".md": FileScan(markdown_markers),
    ".markdown": FileScan(markdown_markers),
}
_LINE_SCAN = FileScan(text_markers, 'placeholders such as todo!() or panic("not implemented")')


def _scan_for(path: str) -> FileScan:
    """Return the scan for the file type path names."""
    return _SCANS.get(posixpath.splitext(path)[1].lower(), _LINE_SCAN)


def findings_in(path: str, source: str) -> list[str]:
    """Return the unfinished-work findings in source, read as the file type path names."""
    return _scan_for(path).detect(source)


def looked_for(paths: Iterable[str]) -> str:
    """Name what findings_in searches these files for, so a clean result can be weighed."""
    beyond = dict.fromkeys(_scan_for(path).beyond_markers for path in paths)
    return ", ".join([_MARKER_WORDS, *filter(None, beyond)])
