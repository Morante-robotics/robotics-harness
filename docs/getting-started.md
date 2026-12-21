# Getting started

From nothing to a checked design, in about fifteen minutes plus the downloads.

## 1. What you need

- [Claude Code](https://code.claude.com) (the agents and skills run there).
- [uv](https://docs.astral.sh/uv/) (Python 3.12 and every library, isolated per project).
- A slicer for plates: Bambu Studio today (`[slicer]` in `harness.toml`, its install in `harness.local.toml`).
- macOS or Linux. The checks run anywhere uv runs; a few documentation helpers (window screenshots) are macOS only.

## 2. Install the plugin

In Claude Code:

```
/plugin marketplace add Morante-robotics/robotics-harness
/plugin install robotics-harness@morante-robotics
```

That gives every session the agents (`robotics-harness:cad-designer`…), the skills (`/robotics-harness:step-coordinator`…)
and the `design-loop` workflow.

## 3. Start a project

Ask Claude «start a new robot project with robotics-harness» (the `new-project` skill asks what it needs), or by hand:

```bash
uvx --from git+https://github.com/Morante-robotics/robotics-harness@v0.6.0 rh new-project my-robot \
    --private ~/robots/my-robot-private      # the private folder, outside the repo
cd my-robot
git init && git config core.hooksPath .githooks
uv sync                     # installs the harness version pinned in pyproject.toml; commit the uv.lock it writes
```

Then fill `harness.toml` ([configuration.md](configuration.md)): your name, the printer and slicer
presets; and `harness.local.toml` (ignored by git): this computer's slicer install and paths. Check it all:

```bash
uv run rh doctor
```

## 4. Try the worked example

`examples/boxed-block` in this repo is a project with one design (a block held in a frame by a ledge and a screwed
cap); it keeps only the files a new project does not have. From a clone of the harness:

```bash
uv sync --all-extras                                          # at the harness's root
uv run rh new-project boxed-block --dir /tmp/rh-demo          # a new project from the template
cp -R examples/boxed-block/. /tmp/rh-demo/boxed-block/        # the example's own files over it
cd /tmp/rh-demo/boxed-block
(cd cad/boxed-block && uv run --project <harness clone> python build.py)
uv run --project <harness clone> rh verify cad/boxed-block/verify.py --render cad/boxed-block/images/verify   # PASS
uv run --project <harness clone> rh rounds validate cad/boxed-block     # the plan
uv run --project <harness clone> rh rounds check cad/boxed-block        # the gates
```

## 5. Your first build step

In your project, open Claude Code and say what you want to build. The session loads the `step-coordinator` skill,
interviews you once for the product brief (`harness.toml` `[product]`), plans the step in plan mode for your approval,
and from then on asks only what the brief leaves open (buying, visible looks, results only you have, scope). The first
step of a new project is always the **calibration
plate** ([method/cad.md](method/cad.md#calibration-plate)): it measures what your printer does before any size is
chosen.

The whole method: [workflow.md](workflow.md).
