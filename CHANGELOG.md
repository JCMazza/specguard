# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-10-29

### Added
- Cold-start framing: `specguard frame "<rough idea>"` and the `frame_task` MCP tool
  turn a one-line idea into a `TaskFrame`. A frame holds keywords, a kebab-case slug,
  up to 5 candidate files and a 3-question `[a]/[b]/[c]` triage covering scope,
  failure invariant and verification gate. It also carries an instruction telling
  agents to stop and ask before coding. Candidates are ranked deterministically by
  keyword hits in paths (x3) and symbol definitions (x2). There is no LLM.
- `init_spec` MCP tool, so agents can lock triage answers into an active spec.
- `init --intent` (and `SpecDraft.intent`) records the chosen invariant instead of a
  placeholder; the title now defaults to the spec id in the service layer.
- `RepoScannerPort` with `GitRepoScanner`: tracked plus untracked, non-ignored files
  from `git ls-files`, with a deterministic, capped directory walk outside git.

### Changed
- Releases are private by default: a version tag builds, verifies and attaches the
  sdist and wheel to a GitHub Release. Publishing to PyPI only happens when the
  repository variable `PUBLISH_TO_PYPI` is `true`.
- README rewritten: install, workflow, agent setup, spec/policy/gate/CLI reference.

## [0.2.0] - 2026-10-29

### Added
- `init --base REF`: the starting commit is resolved to a full sha and pinned as
  `base_ref`, so work an agent commits stays visible to every gate.
- Optional per-spec `policy` block: `require_tests`, `max_changed_files`,
  `max_diff_lines`, `locked_patterns`. `init` writes the defaults.
- `tests-added` gate: passes when a test file gained lines; warns otherwise, or
  fails when `policy.require_tests` is set.
- `diff-budget` gate: fails when changed files or added + deleted lines exceed the
  policy limits (untracked files are measured from disk).
- Cross-platform CI (Ubuntu, Windows, macOS × Python 3.12, 3.13) and a PyPI
  release workflow using trusted publishing.
- Docstrings on every module, class and function, enforced by ruff pydocstyle and
  an architecture test.
- Dogfood specs under `specs/`: specguard verifies its own changes.

### Changed
- `locked-tests` reads its patterns from the spec's policy (empty list opts out).
- Change detection uses NUL-delimited `git diff --numstat --no-renames`, so paths
  with tabs, newlines or quotes are handled and renames show as delete + add.
- Assumption use cases moved from `SpecService` to `AssumptionService`.

### Fixed
- `anti-slop` no longer flags marker words quoted in Markdown inline code spans or
  fenced code blocks, so docs can describe the gate without failing it.
- Subprocess output is decoded as UTF-8 instead of the locale codec, which
  garbled non-ASCII paths on Windows.
- `init` in a repository without commits now fails with guidance before writing
  anything (previously the error only surfaced at `check`).

## [0.1.0] - 2026-10-29

### Added
- Atomic `.spec.yaml` / `.spec.toml` contracts capped at 50 lines.
- Gates: `line-limit`, `touched-files`, `anti-slop`, `locked-tests`, `invariants`.
- Typer + Rich CLI (`init`, `use`, `show`, `check`, `assumptions`) and a FastMCP
  server (`get_active_spec`, `log_assumption`, `verify_implementation`).

[0.3.0]: https://github.com/JCMazza/specguard/releases/tag/v0.3.0
[0.2.0]: https://github.com/JCMazza/specguard/compare/5d880bc...8325c02
[0.1.0]: https://github.com/JCMazza/specguard/tree/5d880bc
