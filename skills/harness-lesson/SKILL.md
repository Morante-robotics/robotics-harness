---
name: harness-lesson
description: Turns a lesson learned in a robotics project (a print that failed, a correction the owner had to make, an optimizer proposal) into a change of robotics-harness itself - a check, a rule, an agent or skill line - with a test that reproduces it, on a branch of the harness repo, ready for the owner's go-ahead. Use from step-close (step 4) for every lesson tagged «harness», or when the owner says «this should be in the harness».
---

# Send a lesson upstream

A lesson belongs in the harness when **any** project would want it: a failure mode a check can catch, a rule a
designer must follow, a step the coordinator forgot. A number measured on this project's printer, a fit, a part of
this robot stays in the project (`cad/fits.py`, the spec). When in doubt it stays: the harness grows from lessons
seen twice.

## Where the harness is

The harness repo is a local clone named in the project's `harness.local.toml` `[harness] clone` (never in
`harness.toml`: it is a local path). When it is empty, ask the
owner once where their clone is (or where to make one: `gh repo clone Morante-robotics/robotics-harness`) and write
the path there. Its `AGENTS.md` and `CONTRIBUTING.md` are the
rules for changing it: read them first.

## Steps

1. **One branch per step close**: `git -C <harness> switch -c lessons/<project>-<step>` from an up-to-date `main`.
   All the lessons of the step go on it, one commit each.
2. **Pick the home** of each lesson, the lowest that catches it (`CONTRIBUTING.md` «Where a change goes»):
   - a failure a program can see → a check in `src/robotics_harness/cad/verify/` (the module of its kind; or `rounds.py validate`,
     `strength.py`, `sim/`), with a test in `tests/` that builds the failing case synthetically (no project files),
     fails before the change and passes after;
   - a judgement a designer must make → the rule in its section of `docs/method/cad-rules.md`
     (`rh rules cad-rules`), worded for any project, with a one-line why where it helps;
   - a step of the method → the skill or agent file that owns it (one rule, one home: never the same rule twice);
   - a default that differs per person or printer → a key in `harness.toml` (`core/config.py` DEFAULTS and
     `docs/configuration.md`), never a constant.
3. **Anonymize**: the «why» says what happened in plain words («a cap with 0.3 mm a side did not go in»), the project
   by its public name at most; no owner's name, no local paths, no private files, no prices or shops.
4. **Check**: `uv run pytest -q`, `claude plugin validate .`, and the example: `cd examples/boxed-block && uv run
   --project ../.. rh verify cad/boxed-block/verify.py` still PASS.
5. **CHANGELOG**: a line under «Unreleased» per lesson (Added / Changed / Fixed), naming the project it came from.
6. **Report** to the coordinator: the branch, one line per lesson (where it went, the test), and the command to open
   the pull request. Push and open the PR only on the owner's go-ahead; merge and release (`CONTRIBUTING.md`
   «Release») on their go-ahead too.
