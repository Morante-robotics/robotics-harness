---
name: new-project
description: Starts a new robotics project on robotics-harness - the repo from the template, the owner's profile (harness.toml), the private folder, the plugin and the environment checked, and the first build step (the calibration plate) planned. Use when the owner starts a new robot, capstone or prototype, or wants an existing repo to use the harness.
---

# Start a project

1. **Ask once, all together** (in the owner's language if known): the robot's name (kebab-case), what it should do
   and look like (a reference model or photos?), the printer and slicer, the material, the language for chat and for
   the public repo (kits are in English), where the private folder lives (outside any git repo), the public GitHub
   repo if any. Offer defaults for everything.
2. **Scaffold**: `uvx --from git+https://github.com/Morante-robotics/robotics-harness@v0.2.0 rh new-project <name> --dir
   <parent> --private <private folder>` (or `uv run rh new-project` from a clone): the repo, its `harness.local.toml`
   and the private folder (`plan.md`, `tracking.md`, `interventions.csv`, `references/`, `inbox/`). Then in the new
   folder: `git init`, `git config core.hooksPath .githooks`.
3. **Profile**: `uv sync` (installs the pinned harness), then fill `harness.toml` (the project: owner, languages,
   printer, slicer presets) and `harness.local.toml` (this computer: slicer install, harness clone) from the answers
   (`uv run rh rules configuration` is the reference), and the phases of `plan.md` with the owner. The template's
   `hardware.md` marks M3 screws as owned: confirm it, or put their shop link there and in `cad/cots/m3.py`.
4. **Environment**: `uv run rh doctor`: no FAIL; every WARN explained to the owner. Commit `uv.lock` with the
   scaffold (its CI runs `uv sync --locked`).
5. **Write down** in `README.md` what the robot is and its goal picture, and in `cad/README.md` the robot's axes and
   origin once decided.
6. **First step: the calibration plate.** Every feature type the robot will use (holes for pins and screws, a
   window, a snap, a gear pair, a printed journal, marks, a wall) as coupons on one plate, so `cad/fits.py` and
   `cad/dfm.py` hold measured values before any size is chosen (`uv run rh rules cad`). Plan it
   with the `step-coordinator` skill.
7. **Commit** the scaffold on the owner's go-ahead; create the GitHub repo only if they ask.
