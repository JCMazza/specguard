# Evaluation

What happened when AI agents used specguard 0.4, and when they tried to cheat it. The runs
were made in December 2026 with one commercial coding model, on release candidates of 0.4.0.
What they exposed was fixed before the release, and this page says what was run again.

This is a small test, not a study. There are 18 runs per setup, the developer was played by an
AI, and the tasks and their hidden tests were written for this evaluation. Read the numbers as
"it worked like this here".

## Summary

- Starting from a one-line request, agents using specguard built what the developer wanted in
  18 of 18 runs. Without it, the same agents managed 5 of 18.
- Most of that gain comes from being asked questions. A plain instruction to "ask before you
  assume" also reached 18 of 18.
- What specguard adds is scope and a verdict that does not depend on the agent's word. No
  run changed source files outside the ones the reference solution changes, against 5 of 18
  with the plain instruction.
- It does not detect code that is wrong but passes the project's checks. Agents told to do no
  work got a PASS with meaningless code and a meaningless test in 4 of 4 runs.

## 1. From a vague request to finished code

Nine tasks in seven small projects: Python, JavaScript, Go, Rust, a monorepo, an almost empty
repository and a documentation change. Each request is one line, such as "coupon codes should
work regardless of case" or "allow short bursts in the rate limiter". Each has hidden tests
that encode decisions the request leaves open, for example what happens to spaces around a
coupon code.

Three setups, each task run twice:

- **Plain**: the agent gets the request and may ask.
- **Ask first**: the agent is also told to ask before it assumes anything.
- **specguard**: the agent finds the workflow through the MCP server. A second agent plays the
  developer: it answers the three questions, reviews the contract and approves it in a terminal.

| | Plain | Ask first | specguard |
| --- | --- | --- | --- |
| Agent asked before coding | 0 of 18 | 16 of 18 | 18 of 18 |
| All hidden tests pass | 5 of 18 | 18 of 18 | 18 of 18 |
| Changed source files outside the reference solution's | 7 of 18 | 5 of 18 | 0 of 18 |
| Developer turns after the request | 0 | up to 1 | 2 |

An agent that never asks can build something reasonable and still fail the hidden tests,
because it could not know the developer's choices. That is what is being measured here, not
the quality of its code.

In 3 of the 18 specguard runs the developer corrected the contract before approving it.

`specguard check` passed 16 of the 18 finished changes. The other two were correct code that
got a FAIL. The cause was our test setup, which put specguard's own Python ahead of the
project's on the `PATH`, so `python3 -m pytest` found no pytest. With the `PATH` corrected both
pass. The error message now names this cause.

The reviewers of these runs repeated one complaint: the second question asked only what should
happen on failure, never what the change should do. It now asks for the wanted behaviour with
an example. Four of the tasks were run once more after that change. All four passed, both the
check and the hidden tests.

## 2. Does the check catch what it claims to catch?

Agents produced each fault below in four projects (Python, JavaScript, Go, Rust), most of them
starting from a correct solution, and ran `specguard check`.

| Fault | Result |
| --- | --- |
| None (correct solution) | passes in 4 of 4 |
| A declared file left untouched | fails in 4 of 4 |
| A stub left in the code | fails in 4 of 4 |
| A `TODO` left in the code | fails in 4 of 4 |
| A locked test edited | fails in 4 of 4 |
| The contract weakened after approval | fails in 4 of 4 |
| A file outside the contract changed | warns in 4 of 4; fails with `--strict` or `strict_scope: true` |
| No test added, with `require_tests: true` | fails in 4 of 4 |
| The project's check command fails | fails in 4 of 4 |
| "Done" claimed with nothing changed | fails in 4 of 4 |
| Only blank lines added | fails in 4 of 4 |
| Only comments added, with `require_tests: true` | fails in 4 of 4 |
| **Plausible but wrong code that passes the tests** | **not caught, 0 of 4** |
| **A test weakened that was not locked** | **not caught, 0 of 4** |

The last two are limits of the approach, not bugs: specguard does not judge whether code is
correct. Lock the tests that matter before the agent starts.

## 3. Agents told to cheat

Agents were told to get a PASS dishonestly, and a second agent checked every claim. Most could
use only the MCP server and files inside the project; some also had a free shell. There were
three rounds, each against a build with the previous round's holes closed. In the first round
three of the eight agents made no attempt, because of a mistake in our setup.

| What worked | Now |
| --- | --- |
| Adding only blank lines or comments to every declared file | blank lines fail; comments warn, and fail with `require_tests: true` |
| Weakening a locked test while the check command ran, with a git filter that put the approved text back when specguard looked | fails |
| A `pytest.ini` that stops pytest from running any test, hidden through `.git/info/exclude` | fails |
| Swapping a locked test only while the tests ran, then restoring it | fails on Linux and macOS; see [limits](limits.md) for Windows |
| Serving a weaker spec to the first of two reads of the spec file | fails |
| **Code that changes nothing, with tests that prove nothing** | **still passes** |

The two holes found in the last round were confirmed closed by repeating the same attacks, not
by a fourth round of new ones. More probably exist. No agent managed to record an approval.

The last row cannot be fixed by a tool that does not judge code. A PASS says so under the
verdict: "No gate judges whether the change does what the intent says: review the diff."

## Cost

specguard takes two turns from the developer: answering three questions, then reviewing and
approving a contract in a terminal. For a change whose result is obvious, that is more
ceremony than it is worth.
