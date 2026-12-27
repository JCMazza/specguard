"""The steps a release depends on are still in the workflows.

GitHub Actions cannot run in the suite, so nothing here executes a script. These tests
read the workflow files and keep a step from being dropped without anyone noticing.
"""

from pathlib import Path

import pytest
import yaml

WORKFLOW_DIR = Path(__file__).resolve().parents[1] / ".github" / "workflows"
COMMANDS = [
    ("wheel-runs-cli", "package.yml", "build", 'uvx --from "$wheel" specguard --help'),
    ("wheel-runs-mcp", "package.yml", "build", 'uvx --from "$wheel" specguard-mcp > reply.json'),
    ("mcp-answers", "package.yml", "build", '.result.serverInfo.name == "specguard"'),
    ("tag-is-version", "release.yml", "verify", '[ "$project" != "$version" ]'),
    ("tag-in-changelog", "release.yml", "verify", 'grep -qF "## [$version]" CHANGELOG.md'),
    ("tag-in-readme", "release.yml", "verify", 'grep -qE "@${GITHUB_REF_NAME//./[.]}'),
    ("mismatch-fails", "release.yml", "verify", 'exit "$failed"'),
    ("release-exists", "release.yml", "github-release", 'gh release view "$GITHUB_REF_NAME"'),
    (
        "files-replaced",
        "release.yml",
        "github-release",
        'gh release upload "$GITHUB_REF_NAME" dist/* --clobber',
    ),
]


def _jobs(name: str) -> dict[str, dict[str, object]]:
    """Return the jobs of a workflow, keyed by job id."""
    return yaml.safe_load((WORKFLOW_DIR / name).read_text(encoding="utf-8"))["jobs"]


def _steps(name: str, job: str) -> list[dict[str, object]]:
    """Return the steps of one job of a workflow."""
    workflow = yaml.safe_load((WORKFLOW_DIR / name).read_text(encoding="utf-8"))
    return workflow["jobs"][job]["steps"]


@pytest.mark.parametrize(
    ("name", "job", "command"), [c[1:] for c in COMMANDS], ids=[c[0] for c in COMMANDS]
)
def test_the_job_still_runs_the_command(name: str, job: str, command: str) -> None:
    """The wheel smoke test, the tag checks and the re-runnable upload stay in their jobs."""
    assert command in "\n".join(str(step.get("run", "")) for step in _steps(name, job))


def test_each_release_job_waits_for_the_one_before_it() -> None:
    """Nothing is built before the tag is checked, and PyPI, which cannot be undone, is last."""
    assert {job_id: job.get("needs") for job_id, job in _jobs("release.yml").items()} == {
        "verify": None,
        "package": "verify",
        "github-release": "package",
        "publish-pypi": ["package", "github-release"],
    }


def test_a_rerun_replaces_the_package_it_uploaded_before() -> None:
    """The files go up once, as `dist`, and a second upload under that name is no error."""
    steps = _steps("package.yml", "build")
    uploads = [step["with"] for step in steps if "upload-artifact" in str(step.get("uses"))]
    assert uploads == [
        {
            "name": "dist",
            "path": "dist/",
            "if-no-files-found": "error",
            "overwrite": True,
            "retention-days": 7,
        }
    ]
