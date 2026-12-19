# Using the harness in a project, and improving it

The harness grows from real builds: every project that uses it finds something it should have caught. This page is
the working method for both at once, so a project is never disrupted by the harness changing under it, and no lesson
stays buried in one project's history.

## Two copies, two speeds

| | In a project (stable) | Working on the harness (development) |
|---|---|---|
| Plugin | `/plugin install robotics-harness@morante-robotics` from GitHub | `claude --plugin-dir <clone>` for one session (replaces the installed one) |
| Python tools | `pyproject.toml` pins `robotics-harness[all] @ git+…@vX.Y.Z` | `uv run --with-editable <clone> rh …` in the project |
| Changes | none during a build step | on a branch `lessons/<project>-<step>` of the clone |

`<clone>` is your local clone of this repo (`harness.local.toml` `[harness] clone`). A project always runs one
released version. A harness branch is tried against the project with the development
column, then released, and the project moves to it at the start of its next step.

## The cycle

```mermaid
flowchart LR
  S["Build step<br/>pinned vX.Y"] --> C{"step-close<br/>project or harness?"}
  C -->|project| P["fits.py, spec,<br/>project checks"]
  C -->|harness| H["harness-lesson<br/>branch + test"]
  H --> R["Your go-ahead<br/>release vX.Y+1"]
  R --> U["Next step<br/>updates the pin"]
  P --> U
  U --> S
```

1. **During a step** the harness does not change. Lessons are written where they already go: the intervention log
   (`[private] dir`/`interventions.csv`, one row each time the owner corrects or redirects the work, kind `routine`
   or `product`), the build log, the failures a print shows.
2. **At step close** (`step-close` skill, step 4) each `routine` row and print failure is tagged:
   - *project*: a measured fit, a spec entry, a number of this robot → stays in the project;
   - *harness*: a check, a rule, an agent or skill line any project would want → the `harness-lesson` skill.
3. **`harness-lesson`** puts every harness lesson of the step on one branch of the clone, one commit each, each with
   the test that reproduces it (built synthetically, never from project files), anonymized, with a CHANGELOG line
   naming the project it came from ([CONTRIBUTING.md](../CONTRIBUTING.md) «Where a change goes»).
4. **Release** on the owner's go-ahead: pull request, CI green, merge, version bump, tag
   ([CONTRIBUTING.md](../CONTRIBUTING.md) «Release»). At most one release per closed step.
5. **The next step starts** by updating: `/plugin marketplace update morante-robotics`, `/plugin update
   robotics-harness@morante-robotics`, the pin in `pyproject.toml` to the new tag, `uv sync`, `uv run rh doctor`. A
   new check may FAIL a design that passed before: that is the lesson working; the CHANGELOG says which.

## Versions

Semantic versioning, the same number in `pyproject.toml`, `.claude-plugin/plugin.json` and
`src/robotics_harness/__init__.py`:

| Bump | When |
|---|---|
| patch `0.1.x` | a rule's wording, a bug fix, docs |
| minor `0.x.0` | a new check, agent, skill, command or `harness.toml` key (old projects keep working, but may now FAIL a check) |
| major `x.0.0` | a spec field, `harness.toml` key or command changes meaning or goes away (a migration note in the CHANGELOG); before 1.0 this bumps the minor |

## A new domain

Today the harness is deepest in CAD, verification and printing; simulation covers one mechanism
([roadmap](roadmap.md)). When a project needs a domain the harness lacks (locomotion, ROS 2, electronics, physical
AI), that project builds it **inside the harness**, not beside it: a package folder `src/robotics_harness/<domain>/`,
its `rh` commands, its agent or skill if the work needs judgement, `docs/method/<domain>.md`, an example and tests.
It enters the roadmap as 🟡 (one project used it) and becomes ✅ when a second project has used it unchanged.

## Measuring that it works

The tracking sheet's metrics row per step (step-close) counts `routine` and `product` interventions, prints until it
works, agent hours and harness lessons sent. Routine interventions per step should fall from one project to the
next; a routine correction that repeats across projects is a lesson that was not sent.
