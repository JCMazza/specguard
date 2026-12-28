"""The GitHub workflows keep the promises the README makes about CI and releases."""

import re
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW_DIR = ROOT / ".github" / "workflows"
WORKFLOWS = sorted(WORKFLOW_DIR.glob("*.yml"))
PACKAGE = "./.github/workflows/package.yml"
PINNED = re.compile(r"[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+")
CLASSIFIER = "Programming Language :: Python :: 3."


def _name(path: Path) -> str:
    """Return a readable test id for a workflow file."""
    return path.name


def _jobs(name: str) -> dict[str, dict[str, object]]:
    """Return the jobs of a workflow, keyed by job id."""
    return yaml.safe_load((WORKFLOW_DIR / name).read_text(encoding="utf-8"))["jobs"]


def _tested_pythons() -> set[str]:
    """Return every Python version in the matrix of ci.yml's check job."""
    workflow = yaml.safe_load((WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8"))
    matrix = workflow["jobs"]["check"]["strategy"]["matrix"]
    versions: list[str] = matrix["python"]
    included: list[dict[str, str]] = matrix["include"]
    return {*versions, *(entry["python"] for entry in included)}


def _version_key(version: str) -> tuple[int, ...]:
    """Order '3.9' before '3.12'."""
    return tuple(int(part) for part in version.split("."))


@pytest.mark.parametrize("name", ["ci.yml", "ci-macos.yml"])
def test_ci_runs_once_per_change(name: str) -> None:
    """Pushes start CI on main only: a pull-request commit runs once and a tag never does."""
    workflow = yaml.safe_load((WORKFLOW_DIR / name).read_text(encoding="utf-8"))
    # YAML 1.1 reads the key `on` as the boolean True.
    assert workflow[True] == {"push": {"branches": ["main"]}, "pull_request": None}


def test_a_release_starts_on_a_version_tag_or_by_hand_and_needs_a_tag_either_way() -> None:
    """Started by hand on a branch, it stops in its first job, on which all others depend."""
    workflow = yaml.safe_load((WORKFLOW_DIR / "release.yml").read_text(encoding="utf-8"))
    assert workflow[True] == {"push": {"tags": ["v*"]}, "workflow_dispatch": None}
    assert '[ "$GITHUB_REF_TYPE" != "tag" ]' in repr(workflow["jobs"]["verify"]["steps"])
    assert workflow["jobs"]["package"]["needs"] == "verify"


@pytest.mark.parametrize("name", ["ci.yml", "ci-macos.yml"])
def test_only_a_newer_commit_on_the_same_pull_request_cancels_a_run(name: str) -> None:
    """Runs are grouped by workflow and pull request, else by commit: main keeps every run."""
    workflow = yaml.safe_load((WORKFLOW_DIR / name).read_text(encoding="utf-8"))
    group = name.removesuffix(".yml") + "-${{ github.event.pull_request.number || github.sha }}"
    assert workflow["concurrency"] == {"group": group, "cancel-in-progress": True}


@pytest.mark.parametrize("path", WORKFLOWS, ids=_name)
def test_every_job_has_a_timeout(path: Path) -> None:
    """A job sets timeout-minutes, or calls a workflow of this repository whose jobs do."""
    unbounded = [
        job_id
        for job_id, job in _jobs(path.name).items()
        if "timeout-minutes" not in job and not str(job.get("uses")).startswith("./")
    ]
    assert unbounded == []


@pytest.mark.parametrize("path", WORKFLOWS, ids=_name)
def test_actions_are_pinned_to_a_commit_and_name_its_release(path: Path) -> None:
    """Every external action is a full commit SHA followed by the release it was cut as.

    Whether the SHA really is that release is checked by hand when a pin changes
    (`git ls-remote --tags <action repository>`); this only keeps the form.
    """
    lines = path.read_text(encoding="utf-8").splitlines()
    used = [line.split("uses:", 1)[1].strip() for line in lines if "uses:" in line]
    assert [use for use in used if not (use.startswith("./") or PINNED.fullmatch(use))] == []


def test_macos_runs_the_same_steps_as_the_main_matrix() -> None:
    """ci-macos.yml is ci.yml's check job on another runner, not a lighter gate."""
    assert _jobs("ci-macos.yml")["check"]["steps"] == _jobs("ci.yml")["check"]["steps"]
    assert _jobs("ci-macos.yml")["check"]["runs-on"] == "macos-latest"


def test_the_badge_workflow_has_no_macos_job() -> None:
    """A macOS runner that never arrives cannot fail the workflow behind the README badge."""
    assert "macos" not in repr(_jobs("ci.yml"))


@pytest.mark.parametrize("name", ["ci.yml", "release.yml"])
def test_ci_and_release_build_the_package_the_same_way(name: str) -> None:
    """A release ships artifacts from the job definition CI runs on every change."""
    assert _jobs(name)["package"]["uses"] == PACKAGE


def test_ci_tests_exactly_the_python_versions_the_package_declares() -> None:
    """Each Python classifier has a CI leg and the oldest one is the requires-python floor."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    classifiers: list[str] = project["classifiers"]
    declared = {c.rsplit(" ", 1)[1] for c in classifiers if c.startswith(CLASSIFIER)}
    assert _tested_pythons() == declared
    assert project["requires-python"] == f">={min(declared, key=_version_key)}"
