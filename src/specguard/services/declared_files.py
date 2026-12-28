"""Refuses a declared path that only the project itself can show to be no file."""

from specguard.domain.exceptions import SpecValidationError
from specguard.domain.models import LoadedSpec
from specguard.domain.system_ports import ChangeSetPort
from specguard.domain.touch_path import NOT_A_FILE_PATH


def refuse_directories(changes: ChangeSetPort, loaded: LoadedSpec) -> None:
    """Raise if the spec declares a directory, which no change could ever satisfy.

    The version control reports the files in a directory, never the directory, so the spec
    would fail its check whatever the work.

    Raises:
        SpecValidationError: Names the first such entry.
        CommandExecutionError: The version control cannot be asked.
    """
    for index, path in enumerate(loaded.spec.touches):
        if changes.is_directory(path):
            refusal = NOT_A_FILE_PATH.format(entry=repr(path), reason="it names a directory")
            msg = f"Invalid spec '{loaded.spec.id}': touches.{index}: {refusal}"
            raise SpecValidationError(msg)
