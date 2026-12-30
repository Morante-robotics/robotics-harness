---
name: new-project
description: Starts a new robotics project on robotics-harness - the repo from the template, the owner's profile (harness.toml), the private folder, the plugin and the environment checked, and the first step (what study and simulation can settle) planned. Use when the owner starts a new robot, capstone or prototype, or wants an existing repo to use the harness.
---

# Start a project

1. **Interview, before anything is made.** The owner settles here what only they can; every later engineering
   question is the coordinator's (`step-coordinator` «Asking the owner»). With AskUserQuestion, at most three rounds
   of up to four questions, in plain words, each with its default as the first
   option:
   - **1a The project**: the robot's name (kebab-case), the printer and slicer, the material, where the private folder lives (outside any git repo), the public
     GitHub repo if any.
   - **1b The product brief** (`harness.toml` `[product]`, `uv run rh rules configuration`): what it does and looks
     like (a reference model or photos?) and its scale; the budget and where parts are bought; what counts for
     looking like the reference (`likeness`) and whether the underside and the inside are free (`hidden_faces_free`);
     which screws may show; how much play a moving part may have; the tools for assembly; what is opened again
     (batteries?); anything else they want to be asked about (`ask_about`). The brief is what the coordinator decides
     by; what it leaves open is the only thing asked later.
   Write the answers down the same turn (`harness.toml` once scaffolded; until then the plan). A topic the owner
   skips keeps its default.
2. **Scaffold**: `uvx --from git+https://github.com/Morante-robotics/robotics-harness@v0.12.0 rh new-project <name> --dir
   <parent> --private <private folder>` (or `uv run rh new-project` from a clone): the repo, its `harness.local.toml`
   and the private folder (`plan.md`, `tracking.md`, `interventions.csv`, `references/`, `inbox/`). Then in the new
   folder: `git init`, `git config core.hooksPath .githooks`.
3. **Profile**: `uv sync` (installs the pinned harness), then fill `harness.toml` (the project: owner,
   printer, slicer presets, the `[product]` brief) and `harness.local.toml` (this computer: slicer install, harness clone) from the answers
   (`uv run rh rules configuration` is the reference), and the phases of `plan.md` with the owner. The template's
   `hardware.md` marks M3 screws as owned: confirm it, or put their shop link there and in `cad/cots/m3.py`.
4. **Environment**: `uv run rh doctor`: no FAIL; every WARN explained to the owner. Commit `uv.lock` with the
   scaffold (its CI runs `uv sync --locked`).
5. **Write down** in `README.md` what the robot is and its goal picture, and in `cad/README.md` the robot's axes and
   origin once decided.
6. **First step: what the computer can settle.** List what the project does not know yet; all that study, calculation
   or simulation can answer comes before anything is bought, printed or wired. The coordinator works it out alone and
   asks the owner only what is theirs; what only a real test can tell is listed for later. The calibration plate waits
   for the first printed fit (`uv run rh rules cad --section "Calibration plate"`). Plan the step with the `step-coordinator` skill, **in plan mode** (EnterPlanMode, then ExitPlanMode with the plan): its
   approval is the owner's go-ahead for the whole step.
7. **Commit** the scaffold on the owner's go-ahead; create the GitHub repo only if they ask.
