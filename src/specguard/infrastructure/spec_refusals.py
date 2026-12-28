"""Why a path given as a spec file is refused before its text is parsed."""

from pathlib import Path

from specguard.domain.conventions import is_contract
from specguard.domain.exceptions import SpecGuardError, SpecNotFoundError, SpecValidationError


def unloadable(spec_path: str, target: Path) -> SpecGuardError:
    """Say whether a spec that could not be read is missing, a directory or not text.

    Args:
        spec_path: The path as it was given, for the message.
        target: The same path, resolved inside the project.
    """
    if target.is_dir():
        named = "is a directory. Name a spec file, such as specs/<id>.spec.yaml."
        return SpecValidationError(f"Spec '{spec_path}' {named}")
    if target.exists():
        readable = "is not a readable UTF-8 text file. Save it as UTF-8 text."
        return SpecValidationError(f"Spec '{spec_path}' {readable}")
    return SpecNotFoundError(f"Spec '{spec_path}' does not exist.")


def require_spec_name(spec_path: str, rel: str) -> None:
    """Raise unless rel is named as spec files are.

    By that name the gates tell the file of another spec from work, so one without it would
    be reported as scope creep under the next spec.

    Args:
        spec_path: The path as it was given, for the message.
        rel: The same path in its project-relative form.

    Raises:
        SpecValidationError: The name has another ending.
    """
    if not is_contract(rel):
        msg = (
            f"Spec '{spec_path}' is not named like a spec file. Give it a name that ends in "
            ".spec.yaml, .spec.yml or .spec.toml."
        )
        raise SpecValidationError(msg)
