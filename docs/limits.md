# Known limits

What specguard does not do, or does only up to a point. The
[README](../README.md#what-a-pass-does-not-tell-you) has the short version.

## What the verdict cannot tell you

- **Whether the code is right.** The gates check scope, size, placeholders, locked files
  and exit codes. A wrong implementation whose tests pass gets a PASS.
- **Whether the intent was met.** `intent` and `title` are prose for people. No gate reads
  them, and a passing `check` prints a line that says so.
- **Whether the tests test anything.** `tests-added` counts lines of code in files that
  are tests by their path. An agent can write a test that asserts nothing, and
  `assert True` satisfies the gate.
- **Whether an edit matters.** `touched-files` sees through blank lines and comments. An
  agent can still write a meaningless statement, such as `UNUSED = 0`, in every declared
  file and pass it.
- **Whether a command proves the change.** A command that already exited 0 before the
  work started proves only that nothing it covers broke. Prefer one that fails until the
  work is done, such as a test file that does not exist yet or a locked acceptance test.
- **Whether the agent logged its guesses.** The assumption log is voluntary. An empty log
  means nothing was logged, not that nothing was assumed.

## Who can get around it

specguard is not a sandbox; the [security model](security.md) explains what it relies on.

- A process that runs as you with an unrestricted shell can run `specguard approve` on a
  pseudo-terminal, set `SPECGUARD_ALLOW_HEADLESS_APPROVAL=1`, or write the approval
  record in the state directory.
- A process that can write `.git/` can change what git reports. The [tricks specguard
  knows](security.md#out-of-scope-an-unrestricted-shell) are reported or have no effect.
  Forged file times and sizes in the index are not detected, so an undeclared edit that
  keeps a file's length can be hidden. In a partial clone, git may fetch a missing object
  with a command that `.git/config` names (`core.sshCommand`, `remote.<name>.uploadpack`).
- Test code runs with your privileges during the check, so it can interfere with the run
  itself, for example by patching the test runner in memory. A locked test that it swaps
  and puts back is reported through the file's change time. That does not work when the
  directory around the file is renamed instead, or on Windows, which keeps no change time,
  when the modification time is restored too.
- The [list of files that configure a test run](reference.md#the-gates-in-detail) is
  finite. A shell script or a plugin that your command calls is not on it. An undeclared
  change there is a warning; `strict_scope` makes it a failure.
- A spec's commands run with your privileges and your environment. Approving a spec means
  agreeing to run them. Read them in the panel, where each is shown as the argument list
  that will run.
- CI that approves with the headless override approves whatever the branch contains.
  There, `spec-integrity` and `locked-tests` pass by construction.

## Files the gates do not see

- **Files ignored by the project's `.gitignore` or by your own global excludes.** They are
  not listed as changes, not counted and never locked, yet a test command still reads
  them. That includes output a tool trusts, such as `__pycache__/` and build directories.
- **Files in a folder that was hidden when you approved.** A folder that
  `.git/info/exclude` names as a whole, such as `node_modules/`, is listed in the review
  panel and recorded by its name. What is added to it or edited in it later is not
  reported.
- **Files that an edit to a `.gitignore` hides.** The edit itself is reported, and so is a
  hidden file that configures the test run. Other files it hides are not named. When it
  ignores a whole `.cargo/` directory, a configuration file inside goes unnamed too.
- **Files above the project root.** When specguard runs in a subdirectory of a repository,
  only changes under that directory are seen, and `touched-files` says so on every run. A
  `conftest.py` or a build file one level up can change what the commands do.
- **Files outside `touches`**, for `anti-slop`. A placeholder in an undeclared file is
  not found; the scope warning is the only sign that the file changed.
- **Files in an untracked directory with its own `.git`.** git reports the directory as
  one entry. `touched-files` warns about it, and `diff-budget` fails if the spec sets a
  limit.

## Scope and paths

- The spec's commands run before the changes are listed. Files they create that are not
  gitignored, such as `__pycache__/` or `.coverage`, are reported as undeclared from the
  first check on, and fail it under `strict_scope`.
- A git filter defined only in the repository's own configuration
  (`git lfs install --local`, git-crypt, `nbstripout --install`) makes `init` and `check`
  fail when a file it covers may have changed. Define it with `git config --global`.
- Paths are compared exactly as git reports them. Letter case and Unicode form are not
  folded, even on filesystems that open a file under either spelling.
- A rename is a deletion plus an addition. To move a file, declare the new path; the old
  one shows up as a change outside the scope unless it is declared too.
- A backslash in `touches` is always a separator, so a file whose name contains one
  cannot be declared.
- A declared file that is binary, not UTF-8 or larger than 2 MB fails `anti-slop`. Leave
  such a file out of `touches` and accept the scope warning.

## The base commit

- A spec is pinned to one commit. After `git merge` or a rebase onto newer upstream
  work, the commits that came in differ from that base and count as this spec's change.
  Finish a spec before integrating, or start a new one afterwards.
- `init --base <branch>` pins the tip of the branch as it is at that moment, not the
  point where your branch forked. To measure from the fork point, pass
  `--base "$(git merge-base main HEAD)"`.
- A shallow clone that lacks the pinned commit cannot be checked: `check` exits 2. Fetch
  the full history.
- There is no command to move the base. Edit `base_ref` by hand and approve again.

## Locked tests

- Locks belong to the active spec. Once a spec is closed, its locked files are protected
  only if the next spec's `locked_patterns` match them.
- A locked test can be defeated from another file. The usual ones, such as `conftest.py`,
  fail `touched-files` when they change undeclared. For a plugin or a script of your own,
  lock that file too, or use `strict_scope`.
- A symbolic link that points out of the project is pinned by its target path, not by the
  content there. specguard does not read outside the project root.
- `check --mode authoring` skips the comparison.
- gitignored files are never locked.

## Placeholder detection

- Stub bodies are detected in Python only. In other languages an empty function, a
  `return nil` or a default value passes.
- Marker words are matched in upper case. `// todo: later` passes.
- The idioms are a short fixed list. Java's `UnsupportedOperationException`, C#'s
  `NotImplementedException`, Swift's `fatalError("not implemented")` and TypeScript's
  generated `throw new Error("Method not implemented.")` are not on it.
- The scan is by line, not by syntax, outside Python and Markdown. A marker word inside a
  string literal is a finding.
- specguard parses Python with the interpreter it runs on. Code that uses newer syntax is
  reported as not parseable and fails the gate for that file.

## Commands

- No shell: `$VAR`, `~` and globs are not expanded, and operators are refused. Use
  `sh -c "..."` when you need them. On Windows there is no `sh` unless you installed one.
- A redirection is recognised only at the start of a word. `pytest -q>out` passes the
  check and reaches pytest as the argument `-q>out`.
- On Windows a `.bat` or `.cmd` program (`npm` is one) is run by `cmd.exe`, because that is
  how Windows starts batch files. `cmd.exe` interprets `&`, `|`, `<`, `>`, `^` and
  `%NAME%` in the arguments again.
- The last megabyte of each output stream is kept, but the temporary file behind it is not
  capped: a command that prints without end fills the disk until its timeout.
- A command has 300 seconds. There is no option to change that.
- After a command ends, specguard kills what it started. Two kinds of process can outlive
  that: a program that keeps starting its own successor (specguard gives up after eight
  looks at the process table and logs a warning), and a process started with a cleaned
  environment by a parent that exited within a quarter of a second.
- An MCP client that closes the connection without sending the server a signal leaves a
  running command alone. It runs until it ends or times out, and then the server exits.
- SIGKILL, or ending specguard from outside on Windows, leaves its command running.
- Commands are not isolated from each other or from your machine: they can write files,
  use the network and read your credentials.

## `frame`

- It matches words by spelling: no synonyms, no meaning. See
  [How `frame` ranks files](framing.md).
- Only English stopwords are known, and only Latin-script words become keywords.
- Declarations are read with regular expressions, one per language family. Methods in
  Java, C#, C and C++ are not read, and neither are names built at run time.

## Platforms

- CI runs the test suite on Ubuntu (Python 3.12, 3.13, 3.14), Windows (3.12, 3.14) and
  macOS (3.14).
- The terminal check on `approve` asks the operating system whether standard input is an
  interactive console. Terminal emulators and remote shells that do not present one are
  treated as headless.
- specguard needs git on `PATH` and a repository with at least one commit. `frame` works
  without a repository, but no spec can be created or checked there.
- One project root is one project. specguard does not look in parent directories for a
  spec, and two checkouts of a repository have separate approvals.
