"""A spec file has to be named like one, because the gates know other specs by their name."""

from pathlib import Path

import pytest

from specguard.domain.exceptions import SpecValidationError
from specguard.infrastructure.fs_repository import FsSpecRepository
from tests.builders import YAML_BASE
from tests.cli_helpers import run_cli

SPEC = f"id: demo\ntitle: T\nintent: I\ntouches: [a.py]\n{YAML_BASE}"


@pytest.mark.parametrize("name", ["foo.yaml", "spec.yaml", "README.md", "foo.spec.json"])
def test_a_spec_with_another_ending_is_refused(tmp_path: Path, name: str) -> None:
    """The message names the endings that work."""
    (tmp_path / name).write_text(SPEC, encoding="utf-8")
    with pytest.raises(SpecValidationError) as caught:
        FsSpecRepository(tmp_path).load_spec(name)
    assert str(caught.value) == (
        f"Spec '{name}' is not named like a spec file. Give it a name that ends in "
        ".spec.yaml, .spec.yml or .spec.toml."
    )


@pytest.mark.parametrize("name", ["foo.spec.yaml", "foo.spec.yml", "Foo.SPEC.YAML"])
def test_the_documented_endings_are_read_in_any_letter_case(tmp_path: Path, name: str) -> None:
    """The gates ignore the case of these names too."""
    (tmp_path / name).write_text(SPEC, encoding="utf-8")
    assert FsSpecRepository(tmp_path).load_spec(name).spec.id == "demo"


def test_use_refuses_a_misnamed_spec_and_activates_nothing(git_repo: Path) -> None:
    """Under the next spec, an edit to such a file would be reported as scope creep."""
    (git_repo / "foo.yaml").write_text(SPEC, encoding="utf-8")
    code, out = run_cli(git_repo, "use", "foo.yaml")
    assert (code, "error: Spec 'foo.yaml' is not named like a spec file." in out) == (2, True)
    assert "No active spec" in run_cli(git_repo, "show")[1]
