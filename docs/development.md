# Development

## Setup and checks

```bash
git clone https://github.com/JCMazza/specguard.git
cd specguard
uv sync
```

The four checks CI runs, in the same order:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

`uv run pytest` measures branch coverage of `src/specguard` and fails below 100%. CI
adds `-n auto`, which runs the tests on every core. The tests use in-memory fakes and
real temporary git repositories; there are no mocks and no runtime patching, and a test
enforces that. `tests/e2e` starts the installed `specguard` and `specguard-mcp` in a
throwaway repository, takes a task from `frame_task` to `done`, and then spoils the
finished change in one way at a time to see that the right gate fails. It also plays
tricks that would get a PASS without the work, such as a test that overwrites a locked
file.

To try the tools against a scratch project without installing them:

```bash
uv run specguard -C /path/to/project frame "an idea"
SPECGUARD_ROOT=/path/to/project uv run specguard-mcp
```

## Layout

The code follows ports and adapters. Dependencies point inward.

| Package | Holds | May import, of specguard |
|---|---|---|
| `domain/` | The spec, policy and report models, the ports (`typing.Protocol`), and the pure rules of the contract: path spelling, shell syntax, commit ids | `domain` |
| `rules/` | The eight gates. Each implements `VerificationRulePort` and is one entry in the list in `rules/gates.py`; the gate that runs the commands is added in `adapters/gate_wiring.py` | `domain`, `rules` |
| `services/` | Use cases: framing, creating and loading specs, approval, verification, assumptions | `domain`, `services` |
| `infrastructure/` | git, the filesystem, subprocesses, the spec parsers, the per-user state record | `domain`, `infrastructure` |
| `adapters/` | The Typer CLI, the FastMCP server, the Rich output, and `wiring.py` with `gate_wiring.py`, where concrete classes are put together | everything |

Adding a gate means adding a `*_rule.py` under `rules/` and one line in `rules/gates.py`.
The verifier runs the spec's commands first and then every gate it is given; a gate that
raises is reported as a failed gate.

## Which rules a test enforces

[`CLAUDE.md`](../CLAUDE.md) states the project's rules for coding agents. The ones a
parser can check are enforced by `tests/test_architecture.py` and the detectors in
`tests/law_checks*.py`, for `src/` and for `tests/`:

- at most 120 lines per file and 25 per function; each `rules/*_rule.py` stays under 80;
- the import table above, read from import statements; relative imports are refused in
  the four inner layers, and a new package under `src/specguard` fails until it has a row;
- `domain/` imports only from a short allowlist of standard-library modules and
  `pydantic`, and does not call `open()`;
- the modules that define CLI commands and MCP tools import no parsing module (`re`,
  `yaml`, `tomllib`, `json`, `subprocess`, `ast`) and reach rules and infrastructure only
  through `wiring.py`;
- no `Any`, no function that returns a `dict`, no `pass` or `...` bodies, no placeholder
  markers, no `if`/`elif` chain with more than two `elif`s;
- dataclasses and Pydantic models are declared frozen;
- every module, class and function has a docstring;
- tests do not patch: no mock library, no `monkeypatch.setattr`, no assignment to an
  attribute of an imported name.

Kept by review, not by a test: a `Protocol` at every boundary, the strategy pattern for
gates, constructor injection, and keeping logic out of adapters beyond the import check.
The checks read source text, so they can be evaded by code written to evade them (an
import made through `importlib`, a model configured through a helper). They are there to
catch drift, not intent.

## Working on specguard with specguard

Changes to this repository go through the tool:

```bash
uv run specguard frame "what you want to change"
uv run specguard init <id> -t <file> ... --intent "..." --check-cmd "uv run pytest -q"
uv run specguard approve
# implement; uv run specguard assumptions --add "..." for each guess
uv run specguard check
git commit                     # spec, code, tests and .specguard/assumptions.jsonl together
uv run specguard done
```

Add `uv run pyright` and `uv run ruff check .` as further invariants before approving.
The documentation is covered as well: `tests/test_docs.py` fails when its tables leave out
a command, option, MCP tool, policy field, gate, environment variable or exit code, when a
page shows a command or option that does not exist, and when a relative link points
nowhere.

## Reading the spec trail

[`specs/`](../specs/) and [`.specguard/assumptions.jsonl`](../.specguard/assumptions.jsonl)
record how the project was built. Read them for what they are:

- The 0.4 specs were approved on the maintainer's behalf, with the headless override,
  after the maintainer approved the plan they come from. In several cases the agent
  changed `touches` during the work and approved the new text itself; the assumption log
  says where.
- The eighteen specs from 0.2 and 0.3 predate several gates, among them approval outside
  the repository, the locked-file snapshot and `strict_scope`. `release-0-3-0` describes a
  release that was never tagged.
- Some specs declare more than twenty files. Those are batches, not the single behaviour
  the format asks for.
- The initial build has no spec, and neither do a few later commits: the packaging commit
  for 0.2 and small repairs made while merging branches for 0.4.
- A spec is pinned to the commit it started from, so it verifies at the commit that
  introduced it, not at `HEAD`.
- No spec in the trail locks an acceptance test. The test suite covers that workflow in
  [`tests/test_locked_workflow.py`](../tests/test_locked_workflow.py).

## CI

| Workflow | Runs |
|---|---|
| `ci.yml` | On every pull request and every push to `main`: the four checks on Ubuntu with Python 3.12, 3.13 and 3.14 and on Windows with 3.12 and 3.14, then the package job |
| `ci-macos.yml` | The same checks on macOS with Python 3.14, in a workflow of its own |
| `package.yml` | Builds the sdist and the wheel, installs the wheel into a fresh environment outside the source tree, runs `specguard --help` and starts `specguard-mcp` |
| `release.yml` | On a `v*` tag, or by hand on one; see below |

Actions are pinned to commit ids.

## Releasing

1. Set `version` in `pyproject.toml` and run `uv lock`.
2. In `CHANGELOG.md`, give the new version a `## [X.Y.Z] - YYYY-MM-DD` section and a link
   at the bottom.
3. Change every `@vX.Y.Z`, release link and wheel file name in `README.md` and
   `docs/ci.md`. `tests/test_release_version.py` fails while any of them disagree.
4. Merge to `main`, then tag: `git tag vX.Y.Z && git push origin vX.Y.Z`.

The release workflow refuses to continue unless the tag, the project version, a `##
[X.Y.Z]` heading in the changelog and an `@vX.Y.Z` in the README agree. It then runs the
four checks, builds and smoke-tests the package, and creates a GitHub Release with the
sdist and the wheel attached; the release notes are that version's changelog section.
`gh workflow run release.yml --ref vX.Y.Z` runs it again, which replaces the files and
keeps the notes. Publishing to PyPI is a separate job that runs only when the repository
variable `PUBLISH_TO_PYPI` is `true`.
