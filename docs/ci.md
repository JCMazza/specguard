# CI and review

## Running the check in CI

A CI job starts without state, so it activates the spec, approves it for itself and
checks. For a workflow that runs on `pull_request`:

```yaml
- uses: actions/checkout@v4
  with:
    # The branch itself: a merge with main would count main's commits as this spec's work.
    ref: ${{ github.event.pull_request.head.sha }}
    fetch-depth: 0   # the spec pins a base commit; a shallow clone does not have it
- run: pipx install "git+https://github.com/JCMazza/specguard.git@v0.4.0"
- run: specguard use specs/<id>.spec.yaml
- run: specguard approve --yes
  env:
    SPECGUARD_ALLOW_HEADLESS_APPROVAL: "1"
- run: specguard check --strict
```

The job approves whatever the branch contains, so `spec-integrity` and `locked-tests` pass
by construction and prove nothing there. What CI adds is the other six gates on a clean
machine: spec size, scope, diff budget, tests, placeholders and the spec's commands.
`--strict` makes a warning fail the job, and the verdict line names the gates that warned.

The gates look at the files after the spec's commands have run. Ignore what those commands
write (`__pycache__/`, `.pytest_cache/`, `.coverage`) in `.gitignore`; otherwise each such
file is an undeclared change, and `--strict` fails the job over it.

With `--json` the report is one JSON object. Its `passed` follows `--strict` and agrees with
the exit code; see [the reference](reference.md#output).

## What to look at in a pull request

- **The spec diff.** A spec that was added shows the contract. A spec that was edited
  after the work started shows how the contract moved: more files in `touches`, a
  different command, a loosened policy.
- **The assumption log**, `.specguard/assumptions.jsonl`: one JSON line per guess.
- **The verdict and its warnings.** A PASS with warnings names changes outside the scope,
  files changed only in comments, or the absence of new tests. Decide whether each matters.
- **Locked files.** A diff in a file the spec locks means that someone approved again
  after changing it, or that the check was not run.
- **The tests themselves.** No gate judges whether they assert anything.
