# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/).

## [0.4.0] - 2026-12-28

The first tagged release. Approvals leave the repository, `specguard approve` becomes the
only way to give one, and the gates measure what they name. Read "Upgrading from 0.3"
first if you have specs from 0.3.

### Upgrading from 0.3
- **Approve again.** Approvals and the active-spec pointer moved from `.specguard/` to a
  per-user state directory. In each checkout run `specguard use specs/<id>.spec.yaml` and
  then `specguard approve`. Delete `.specguard/approved` and `.specguard/active` in a
  commit of their own: 0.4 ignores both, and any file under `.specguard/` other than the
  assumption log now counts as a change.
- **`init` and `use` no longer approve.** Run `specguard approve` after either. It needs an
  interactive terminal; a CI job sets `SPECGUARD_ALLOW_HEADLESS_APPROVAL=1`.
- **`init` requires `--intent`**, and refuses to start while files have uncommitted
  changes. Commit between tasks, or pass `--allow-dirty`.
- **`base_ref` is required and must be a full commit id.** A hand-written spec that says
  `HEAD`, names a branch or leaves the field out no longer loads. Paste the output of
  `git rev-parse HEAD`.
- **Shell syntax in a command is refused**: `&&`, `||`, `;`, `|`, `&`, command
  substitution (a backtick or `$(`), redirections and a leading `NAME=value`. These never
  worked; they were passed to the program as text. Use `sh -c "..."` or
  `env NAME=value ...`, and quote an argument that contains one of the characters.
- **`touches` takes project-relative file paths only.** Absolute paths, directories, paths
  that leave the project and paths under `.specguard/` are refused.
- **A spec file must be named like one.** `use` refuses a name that does not end in
  `.spec.yaml`, `.spec.yml` or `.spec.toml`.
- **YAML specs are plain data.** Tags that change a value, `<<` merge keys and unquoted
  dates are refused. A command must be a single line, so a `|` or `>` block needs `|-` or
  `>-`.
- **A spec is limited to 4,000 characters** as well as 50 lines.
- **Locked tests need an approval.** The gate compares files with a snapshot taken by
  `approve`, so a spec that is not approved fails it, and a locked file you add or edit
  yourself fails until you approve again. Patterns are case-sensitive on every OS.
- **MCP `init_spec`** takes `spec_id`, `touches`, `intent` and `check_cmd`, all required,
  and an optional `title`. The `base` parameter is gone. `init_spec` and `get_active_spec`
  return a spec status in place of the bare spec, and `log_assumption` returns the entry
  together with a count.
- **Exit codes.** Answering no to `approve` exits 3, not 1. Failures of the filesystem or
  of decoding exit 2 with one `error:` line, where they used to be tracebacks with exit 1.
- **Verdict text.** The line of `check` that starts with `VERDICT:` now reads
  `PASS - all 8 gates passed`, `PASS with N warning(s) - no gate failed; review them` or
  `FAIL - N gate(s) failed`. After a PASS one more line follows.
- **Test-runner configuration must be declared.** An undeclared change to a file such as
  `conftest.py`, `pyproject.toml`, `package.json` or `Cargo.toml` fails `touched-files`,
  whatever the policy says. A change that adds a dependency lists the manifest in
  `touches`.

### Added
- `specguard done` closes the active spec.
- `specguard check --strict` fails the run on a warning. The report says so in `strict`,
  and its `passed` agrees with the exit code. The verdict line and `failed_by` name the
  gates.
- `check` says under a PASS that no gate judges whether the change does what the intent
  says. The sentence is `not_judged` in the JSON and MCP results.
- `policy.strict_scope`: a change outside `touches` fails `touched-files`.
- The review panel of `init`, `use`, `show` and `approve` shows the whole contract: the
  argument list of each command, every policy value with a note where it switches a gate
  off, the files an approval locks, and what changed in them since your last approval.
- Logged assumptions appear on every scorecard, below every review panel, in
  `check --json` and in the MCP results.
- `check --json` and `verify_implementation` report `warnings`, `strict`, `assumptions` and
  `assumption_log_error`.
- `SPECGUARD_STATE_DIR` chooses the state directory. The CLI reads `SPECGUARD_ROOT`, as
  the MCP server already did.
- `specguard --version`, `-h` as a short form of `--help`, and help text on every option.
- Descriptions on every MCP tool parameter, and a `next_step` in the spec status that
  tells the agent what to do. In a package of a larger repository it names the directory
  to approve in.
- `frame` offers the test file that belongs to the best match, lists documentation pages
  for an idea about documentation, and counts the matches it does not show
  (`unlisted_matches`).
- `*_locked_test.go` is a default locked pattern, because `go test` ignores
  `*.locked.test.*`.
- `anti-slop` finds bare `return` and `return None` stubs, markers in docstrings, the
  `@todo` tag, and placeholder idioms of Rust, Go, JavaScript and TypeScript.
- `docs/` pages: a walkthrough, the reference, agents, security, CI, limits, `frame` and
  development. A test keeps their commands, options, tools and tables in step with the code.
- An end-to-end test suite that runs the installed `specguard` and `specguard-mcp` through
  a whole task and checks that each gate fails when it should.

### Changed
- `locked-tests` compares the bytes of the files with the approved snapshot, not the git
  diff. A locked test written after `init` works: approve, and it is locked.
- `touched-files` fails a declared file that changed only in whitespace and warns about
  one that changed only in comments or spacing, unless comments are all the file has.
  Paths are compared exactly as git reports them.
- `tests-added` counts a test file only when it gained lines of code. Blank lines,
  comments, snapshots, configuration and documentation files no longer count, and test
  files that changed without growing are listed. A spec over documentation alone passes,
  unless `require_tests` is set.
- `anti-slop` skips a declared file that does not exist and fails one that is empty.
  `@abstractmethod` excuses a stub only in a class with a base or a metaclass.
- `init` without `--check-cmd` uses the test command that fits the declared files and says
  so, or asks for the option. It assumed `pytest -q` for every project.
- `frame` matches words by inflection instead of by a shared prefix and ranks a module
  above its own tests. Question 2 asks for the wanted behaviour, not for a failure mode.
  Question 3 suggests `npm test`, `go test ./...` or `cargo test` where the best match is
  in that language.
- A failed command is reported with up to 15 lines of its output, chosen to include the
  line that names the failure. A passing `invariants` gate lists each command it ran, and
  a command that was not run is listed as such.
- `spec-integrity` tells a spec that was never approved from one that was edited and from
  one whose approval was withdrawn. `invariants` and `locked-tests` leave an unapproved
  spec to it; `locked-tests` still says whether locked files differ from your last
  approval.
- `touched-files` lists every kind of problem together, each file with its reason.
- The `anti-slop` PASS message names what was looked for in the kinds of file it read.
- With no terminal in reach, output is laid out 200 columns wide, so that paths are not
  folded; output piped to `less` or `tee` at a terminal uses that terminal's width. `--json`
  is plain ASCII and never coloured. A gate lists at most 50 findings.
- `specguard-mcp` reports its own version, prints no banner and does not look for updates.
  A refusal reaches the agent as one line.
- Requires FastMCP 4.1 or newer, below 5. The other dependency floors are the release lines
  the lock file pins. Python 3.14 is tested in CI.
- A version tag builds the package, smoke-tests the wheel and creates a GitHub Release. The
  run can be repeated, and it refuses a tag that the project version, this file and the
  README do not name.

### Fixed
- Deleting a locked test that was committed after `init` passed the gate.
- A spec whose `base_ref` was a branch or `HEAD` lost sight of work as soon as it was
  committed.
- Work left uncommitted by an earlier task was credited to the next spec, and an earlier
  spec file was reported as the next one's scope creep.
- A spec could satisfy `touched-files` by declaring its own file.
- A malformed spec is always one `error:` line that names the line of the file.
- One assumption with an unusual line separator, or one corrupt line, no longer stops
  `check` and `show`. A corrupt log is refused before anything is added to it.
- Keywords: contractions leave no fragments, accented letters are folded, and the forms of
  one word count once. Declarations are found in more languages and behind modifiers.
- `frame` proposes a spec id that is still free.
- Redirected output on Windows no longer fails on a character the code page lacks.
- Spec files are recognised in any letter case on every OS, and only under `specs/` or
  beside the active spec. Elsewhere a file named like a spec counts as a change.
- A base commit the repository does not have is marked in the review panel, and `check`
  names the remedy for a shallow clone. Before, the advice was to make a first commit.
- Outside a git repository, and in a sub-directory of one, the error names the real cause.
- A listing from git is read whole. Only its last megabyte was kept, so in a repository with
  about 20,000 files changes could go unseen.
- Background processes are killed when the command that started them ends, times out or is
  interrupted, also when it exits at once. A signal that ends specguard (Ctrl+C, SIGTERM,
  SIGHUP) no longer leaves the command running. `docs/limits.md` names the exceptions.
- `diff-budget` counts files that git reports without line counts, such as text under a
  `-diff` attribute. With a limit set it fails on an untracked directory that has its own
  `.git`.
- A deleted file hidden by `skip-worktree` or `assume-unchanged` is a change, and a file
  taken out of the index is reported once.
- A program with a directory part is started from the project root on every OS. On Windows
  it was sought from the directory specguard was started in.
- A project reached through a symbolic link accepts paths spelled through that link, and a
  NUL character in a path is an error message, not a crash.

### Security
- A cloned repository can no longer arrive approved: nothing in a repository carries an
  approval, and a state directory inside the project or given as a relative path is
  refused.
- A spec proposed over MCP starts unapproved even when it recreates, byte for byte, a file
  that was approved before. What that approval had locked is still compared, so a changed
  locked file is named.
- MCP clients cannot choose the base commit, and no tool result contains the approval
  fingerprint.
- git settings inside the repository can no longer point the gates at another tree
  (`core.worktree`), swap the base commit (replace refs) or hide an edit
  (`core.fsmonitor`). Variables that a git hook exports are not passed on.
- The assumption log is never read or written through a symbolic link. Before, a linked
  log could append text to a git hook or a source file.
- Paths that lead outside the project are refused from their text, before the filesystem is
  asked. On Windows, looking up a UNC path contacts the host it names.
- Locked files are compared before and after the check commands, and every other gate
  judges the files as those commands left them. Before, a test could overwrite a locked
  file and still pass. One that is put back before the command ends is reported too.
- The spec has to be the approved one both when its commands are read and when the files
  are judged.
- Filters, external diff programs and hooks from the repository's own git configuration
  are not run, and stat shortcuts set there are ignored. A filter defined only there makes
  the check fail; define it with `git config --global`.
- Untracked files hidden by `.git/info/exclude`, by a `core.excludesFile` set in the
  repository or by a `.gitignore` that hides itself are reported. Those that were there
  when you approved are named in the review panel and count again only when edited.
- Invisible and direction-changing Unicode characters are spelled out in the review panel
  and left out of tables, errors and logs.

## [0.3.0] - 2026-10-29

Not tagged or published as a release.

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

### Security
- Human approval of contracts. `init`, `use` and the new `specguard approve` (CLI, human)
  record the SHA-256 of the spec text in `.specguard/approved`. The new `spec-integrity`
  gate fails in implementation mode when the spec is not the approved text, whether it
  was proposed by an agent or edited after approval. Invariant commands of an
  unapproved spec are never executed. MCP `init_spec` only proposes, so an MCP client
  can no longer run arbitrary commands.
- MCP `verify_implementation` no longer accepts a `mode`, so agents cannot switch off
  the locked-test gate.
- Duplicate YAML keys are rejected, so a second block can't silently override the
  contract a reviewer read.
- Commands run with stdin closed. Under `specguard-mcp`, stdin is the JSON-RPC stream.
- Executables resolve only from absolute `PATH` entries. On Windows,
  `shutil.which` searched the working directory, so a planted `git.bat` could run.
- Edits hidden from `git diff` via `--skip-worktree` / `--assume-unchanged` are detected
  by content hash, so locked tests can't be weakened invisibly.
- Untrusted text is stripped of terminal control characters before display.
- GitHub Actions are pinned to commit SHAs.

### Fixed
- A rejected spec (invalid or over 50 lines) no longer replaces the active one. The
  pointer is written atomically as a canonical root-relative path.
- `init` round-trips every valid slug (`on`, `null` and `1234` used to load as
  bool/null/int) and any Unicode, including emoji and YAML-unsafe characters.
- Monorepo subdirectory roots: changed paths are root-relative.
- `anti-slop` fails on declared files it cannot read instead of passing silently, and
  tolerates UTF-8 byte-order marks.
- `tests-added` no longer counts `__init__.py`, `conftest.py`, non-code fixtures or blank
  files.
- `frame` is linear on hostile input (a 500 KB file took 22.7 s; now 0.017 s), caps
  keywords at 12, and no longer drops files that sort after the first 5,000. Instead it
  reads at most 5,000 code files, strongest path matches first.
- Commands write output to temporary files and are waited on directly. A grandchild
  holding a stream can no longer turn a successful exit into a timeout. On timeout and
  after exit, the child processes seen while the command ran are killed. Captured output
  is capped at the last 1 MB.
- `anti-slop`: abstract, `@overload` and `Protocol` / `Protocol[T]` methods may raise
  `NotImplementedError`; stubs nested inside interfaces are still flagged; `.pyi` files
  are only scanned for markers; Markdown fences close only on a matching fence, and an
  unclosed fence no longer hides the rest of the file.
- Invariant commands split identically on every OS, keeping backslashes, so Windows
  paths work.
- A corrupt `assumptions.jsonl` line is a clean error naming the line.
- `__version__` no longer crashes when running from an uninstalled source tree.

### Performance
- Keyword matching uses a prefix index (O(tokens + keywords) per file), top-k uses a
  heap, sources are size-checked before reading, and directory containment is resolved
  once per directory. `frame` over a real 10,986-file tree went from 4.77 s to 2.48 s.

### Changed
- A version tag builds, verifies and attaches the sdist and wheel to a GitHub Release.
  Publishing to PyPI only happens when the repository variable `PUBLISH_TO_PYPI` is
  `true`.
- README rewritten: install, workflow, agent setup, spec/policy/gate/CLI reference.
- `specguard assumptions --all` lists every spec's assumptions.
- Internal cleanups: one verdict helper for all rules, one git invocation module, one
  slug pattern, a read-only `SourceReaderPort`, and `RepoScannerPort.list_files`.
- The `CLAUDE.md` laws a parser can check are enforced by tested AST detectors: layer
  direction, a pure domain, `Any` in any form, placeholders, dict returns, long `if/elif`
  chains and runtime patching in tests.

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

[0.4.0]: https://github.com/JCMazza/specguard/releases/tag/v0.4.0
[0.3.0]: https://github.com/JCMazza/specguard/compare/8325c02...9c6c0be
[0.2.0]: https://github.com/JCMazza/specguard/compare/5d880bc...8325c02
[0.1.0]: https://github.com/JCMazza/specguard/tree/5d880bc
