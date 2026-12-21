---
name: harness-lesson
description: Turns a lesson from a robotics project (a failed print, an owner's correction, an optimizer proposal) into a change of robotics-harness itself, with a test that reproduces it, on a branch of the harness repo. Use from step-close for lessons tagged «harness», or when the owner says «this should be in the harness».
---

# Send a lesson upstream

A lesson belongs in the harness when **any** project would want it (a failure a check can catch, a rule a designer
must follow, a step the coordinator forgot); anything of this robot stays in the project (`CONTRIBUTING.md`).

## Where the harness is

The harness repo is a local clone named in the project's `harness.local.toml` `[harness] clone` (never in
`harness.toml`: it is a local path). When it is empty, ask the
owner once where their clone is (or where to make one: `gh repo clone Morante-robotics/robotics-harness`) and write
the path there. Its `AGENTS.md` and `CONTRIBUTING.md` are the
rules for changing it: read them first.

## Steps

1. **One branch per step close**: `git -C <harness> switch -c lessons/<project>-<step>` from an up-to-date `main`.
   All the lessons of the step go on it, one commit each.
2. **Pick the home** of each lesson, the lowest that catches it, and **anonymize** it: `CONTRIBUTING.md` «Where a
   change goes» (a check with its synthetic failing and passing test, a `cad-rules` line, the one skill or agent that
   owns the step, or a `harness.toml` key; one rule, one home).
3. **Check**: `uv run pytest -q` (it makes the worked example and runs every gate on it) and
   `claude plugin validate .`.
4. **CHANGELOG**: a line under «Unreleased» per lesson (Added / Changed / Fixed), naming the project it came from.
5. **Report** to the coordinator: the branch, one line per lesson (where it went, the test), and the command to open
   the pull request. Push and open the PR only on the owner's go-ahead; merge and release (`CONTRIBUTING.md`
   «Release») on their go-ahead too.
