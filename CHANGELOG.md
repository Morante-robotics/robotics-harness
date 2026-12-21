# Changelog

All notable changes, newest first. Versions follow [semantic versioning](docs/improving.md#versions).

## 0.7.1 · 2026-12-21

### Fixed
- **Behaviour scenarios: a designed interference is fastened, not a preload.** From Spider-Bot's first CI run of
  check 22: an M3 in its Ø2.8 pilot overlaps 0.1 mm by design, and rigid contact turned that overlap into some 30 N
  that failed four body sections as a load and shoved the body 0.31 mm under a 10 N push (0.14 on a Mac). A pair
  declared in `ALLOWED_CONTACT` that overlaps at the design pose (more than 0.02 mm) is now welded where it was
  designed instead of touching; the report names it, and its grip stays its coupon's (`why_print` thread or fit).

## 0.7.0 · 2026-12-21

A cleanup: shorter agents, no leftovers from one project, a few bugs that stopped mesh conversions.

### Fixed
- The frontmatter of `mesh-to-cad` and `design-reviewer` was not valid YAML (a «word: » inside the description):
  Claude Code read it, GitHub showed «Error in user YAML» instead of the table. `tests/test_prompts.py` parses every
  agent and skill strictly and checks that every `rh` command, subcommand, flag and `rh rules` section they name
  exists.
- `rh rounds init --mesh` takes `--view above|below` and puts it on every fidelity gate (`except` keeps it):
  `mesh-to-cad` was told the view is set at init, and init had no such option.
- The `design-loop` workflow started every design with cad-designer, conversions included: with `mesh: true` r00
  is `mesh-to-cad`, and an `EXCEPTION_REQUEST` stops the loop for the owner.

### Changed
- `cad-rules` lost its failure table, one project's prints by name and date: every row already had its rule in §3,
  now worded for any project. The page moves from `reference/` to `docs/method/` (`rh rules cad-rules` unchanged);
  `harness-lesson` adds a rule, not a row.
- Agents are shorter and point at one home per rule: cad-designer 17.6 → 9.3 kB, mesh-to-cad 9.9 → 7.3 kB,
  design-reviewer 7.3 → 5.4 kB, project-documenter 12.3 → 10.2 kB, cad-fixer 4.6 → 3.7 kB (agents and skills 96 →
  81 kB). The iteration rules join `rh rules cad` «Time budget»; the coupon reasons get a «Coupons» section; the
  smoke → quick → full order lives only in `rh rules checks` «Runs».
- `rh verify` is the package `cad/verify/` (`base`, `motion`, `assembly`, `printing`, `features`, `run`) instead of
  one 2,400-line file; every name is re-exported, so specs and imports are unchanged. Run settings live in
  `cad/verify/settings.py`.
- `examples/boxed-block` keeps only what differs from a new project (profile, hardware, README, design); the tests
  make the project from the template and run it end to end, so the template drift test goes.
- Closing a project (BUILD.md, BOM, release) moves from the documenter to `step-close`.

### Removed
- `[owner] chat_language` and `docs_language`: the repo, kits and manual are English, and the coordinator answers
  the owner in the language they write in (agents return to the coordinator, never to the owner). An old
  `harness.toml` still loads; `rh doctor` WARNs to remove them.
- Links to spider-bot-replica, its scales and dated project anecdotes from prompts and code; `scripts/click.js`.

## 0.6.0 · 2026-12-20

From Spider-Bot: about 44 questions in ten sessions, half of them engineering the coordinator could have decided, and
three coupon plates (c14, c15, g5) that tested behaviour a simulation can show.

### Added
- **The product brief**, `harness.toml` `[product]` (goal, scale, budget, where to buy, what counts for likeness,
  whether the underside and inside are free, visible hardware, play, tools, service, extra topics). `rh doctor` WARNs
  on its gaps. The `new-project` skill interviews the owner for it (step 1b, at most three rounds of four questions)
  and plans the first step in plan mode; a project without one is interviewed once at its next step.
- **Behaviour scenarios**, check 22 and `rh sim` (`sim/scenarios.py`): free parts held by contact only, under
  gravity in any direction, a push, shaking, or the walk itself with legs released from their ideal pivot. FAIL when
  a part does not sit, moves past its limit, comes off, or a leg leaves its pivot; «not evaluated» (WARN) when the
  contact model is too coarse after refining, and then a coupon is due. Contact is modelled in **patches**: each
  part cut to where its neighbour meets it (over a released leg's whole crank turn), decomposed finer where needed
  (`mjcf.REFINE`, then 6 mm cells near the contact only), with only the hull pairs that can meet as contact pairs.
  A scenario stops at its time budget (600 s) as «not evaluated (too slow)». A part the owner accepts past its
  limit (`accepted`, with their reason) WARNs. Contact forces above the assembly hand re-check `SECTION_MIN`
  planes. Worked into `examples/boxed-block`; on Spider-Bot it found leg 3 leaving its pivot by 10.2° walking.
- `mjcf.build(release=..., hull_params=...)`: legs held by a hinge on their crank pin and contact with their guides;
  an «in the air» walk (the chassis welded, test stage 2). `mjcf.hulls` splits separate bodies and takes a finer
  CoACD setting.
- `rh rounds validate`: a plan question needs a `kind` of the owner's four (`buy`, `looks`, `result`, `scope`) and
  the `brief_gap` it fills; an `engineering` one is refused (it goes to `alternatives`). A coupon test (`how: print`)
  needs its `why_print` (`fit`, `snap`, `layers`, `surface`, `thread`, `first_layer`, `friction`, `cycles`,
  `not_evaluated`); `rh rounds ready --coupons` fails one without it.

### Changed
- `step-coordinator` «Asking the owner»: only four kinds of question reach the owner; engineering is decided, never
  asked, and reported in a **Decided** list with every candidate and why one won (was: every candidate reached the
  owner's choice). Two approvals per step: the plan, in plan mode, and the final shape before printing; design
  phases close by their gates. The step's plan carries its token budget (was: a yes for every agent over ~150k).
  Every question is logged (`asked-product`, `asked-routine`) and `step-close` counts them; a routine one is a lesson.
- Agents (`cad-designer`, `cad-fixer`, `print-plater`, `mesh-to-cad`, `design-reviewer`) and the `design-loop`
  workflow decide engineering by the brief and tag every question with its kind.
- `cad-designer` §4 «Simulation first, coupons only for the print».

## 0.5.0 · 2026-12-20

### Added
- **Testing on the real robot** (pipeline step 14 of `step-coordinator`): the tests after assembly go in stages,
  each with its «stop if» (unpowered, first power off the table, first walk), carried by the kit or the manual's
  «First run» (`project-documenter`). Then **calibrating, optional**: offered once after the first walk.
- `WALK["measured"]` (`{key: (value, source)}`): what was read on the real robot. The weighed mass (`mass_g`) scales
  every computed mass to it and a measured `friction` replaces the literature value in the model; a measured
  `speed_mm_s` and `stride_mm_per_turn` are set next to the simulation's. Check 21 WARNs when one is more than 25 %
  off the model (a lesson for step-close) and says which inputs are measured.
- `rh walk <spec> --compare`: only the simulation next to `WALK["measured"]`; exit 1 when a value is off.
- Both from the third stage of DeepMind's physics-verified robots (a simulation calibrated on the hardware) and
  their hardware-design plugin's staged checks, which the harness lacked.

### Fixed
- An STL is stale when its sources' contents changed, not their dates: `B.export` writes
  `out/<part>.sources.json` (sha256 of the STL, its `build.py` and the shared CAD modules) and `rh verify` compares
  through it; without a stamp it falls back to dates. From Spider-Bot: a merge rewrote the files unchanged and every
  STL counted as stale, forcing a full rebuild of identical parts.

### Changed
- Simulation inputs are «never asked of the owner before printing» (was: never asked): after the first walk,
  calibrating is offered once and may be declined.
- Roadmap: what DeepMind's robotics plugins offer each domain to come (electronics, locomotion, servo safety), and
  the ideas studied and left out until a real failure asks for them.
- step-coordinator «Asking the owner»: every candidate reaches the owner's choice, and none is ruled out on a
  model or test that cannot represent it (it is «not evaluated yet», with how it would be). From Spider-Bot: the
  cam leg could only be judged by printing a pair, and a simulation that could not model it nearly dropped it.

### Moving a project from 0.4.0
1. `/plugin marketplace update morante-robotics`, `/plugin update robotics-harness@morante-robotics`.
2. In `pyproject.toml` pin `…robotics-harness@v0.5.0`, then `uv sync`.
3. Rebuild the STLs once (`build.py` of each design) so they carry their `.sources.json` stamp; until then
   `rh verify` judges them by dates, as before.
4. Nothing else changes: `WALK["measured"]` is optional, and a spec without it reports as before.

## 0.4.0 · 2026-12-20

### Added
- `rh viewer`: the robot's MuJoCo model (the one `rh walk` checks) running live in the browser, from a spec with
  `WALK`. It walks, can be pushed, slowed down, run on another floor or motor voltage and stopped at any crank pose;
  every part is its real STL, and the report's FAILs and fit warnings are markers that follow their part. Everything
  it shows comes from the spec (`LABELS["en"]`, `PRINT_COLOUR`, `OPENINGS`, `WALK`, optional `WALK["motor"]["volt"]`)
  and `[project] name`. `--smoke` checks in node that the browser's engine walks the robot as Python's MuJoCo does.
  From the Spider-Bot replica, where a project-only version had been built.
- `sim.mjcf.write_model()`: writes a built model (and, for the published one, its part meshes) into a folder.
- Template CI: `verify.yml` keeps the collision hulls between runs and, on main, publishes the robot's MuJoCo model
  and its viewer in the release `mujoco-latest` when `cad/<robot>/verify.py` has `WALK`; the new `viewer.yml` serves
  the viewer and `kits/` on GitHub Pages.

### Changed
- The MuJoCo model colours each part by `PRINT_COLOUR` (bought parts grey); it coloured parts by one robot's part
  names.
- `[outputs.<name>]` examples no longer show a viewer: the viewer is built by CI, not committed.

### Moving a project from 0.3.1
1. `/plugin marketplace update morante-robotics`, `/plugin update robotics-harness@morante-robotics`.
2. In `pyproject.toml` pin `…robotics-harness@v0.4.0`, then `uv sync`.
3. Copy `.github/workflows/verify.yml` (set `DESIGNS` and `ROBOT` again) and the new `viewer.yml` from the template;
   turn on GitHub Pages (Settings → Pages → Source «GitHub Actions») to serve the viewer and the kits.
4. A project that kept its own viewer drops it for `rh viewer`; its model is now `robot.xml`.

### Fixed
- The `install` workflow's tag run compared the installed plugin with the checkout, which also holds setup-uv's
  `.venv`: it failed on v0.3.1 though the plugin installed right. It now compares with `git archive` of the tag.
  A manual run takes a `tag` input to check a published release again.

## 0.3.1 · 2026-12-19

### Moving a project from 0.3.0
In `pyproject.toml` pin `…robotics-harness@v0.3.1`, then `uv sync`; `/plugin update robotics-harness@morante-robotics`.
Nothing else changes.

### Added
- CI `install` workflow: installs the harness as a new user does, on Linux and macOS. On a release pull request
  (`release/*`), the tools from its commit, a new project, a design built, verified, drawn and kitted; on a tag, the
  same from the tag plus the plugin from the marketplace, checked to be that version with the tag's files. Run on
  v0.3.0 it stops on the figures crash fixed below.

### Fixed
- `rh figures` and `rh kit` crashed (`KeyError: 'point'`) on a `MEASURE` entry without section geometry, as the
  worked example's: such an entry is now a panel with what to measure and its value. Found by a real install.
- Notes `"glossary"`: the step kit read it as pairs and the manual as a dict, and each crashed on the other form; both
  forms work in both.
- The example's end-to-end test now makes its figures and kit too.

## 0.3.0 · 2026-12-19

### Moving a project from 0.2.0
1. `/plugin marketplace update morante-robotics` and `/plugin update robotics-harness@morante-robotics`.
2. In `pyproject.toml` pin `…robotics-harness@v0.3.0`, then `uv sync`.
3. Delete `kit_language` from `harness.toml` `[owner]`, and drop `--lang` from any `rh kit` or `rh figures` command
   (scripts, notes, the build log's STYLE.md). Kits and the manual are English; write `notes.json` with the English
   keys.
4. In every design's `verify.py`, `LABELS = {"en": {...}}` (part names in English): `rh rounds ready` FAILs without it.
5. A copy of the manual in another language, if you kept one, is no longer generated: delete it or keep it by hand.
6. `uv run rh doctor`: no FAIL. Rebuild the designs once (`build.py`): `rh verify` now also fails an STL older than
   `cad/fits.py` or `cad/cots/*.py`.

### Changed
- Everything in this repo is English: kits and the assembly manual are generated in English only (`rh kit` and
  `rh figures` lose `--lang`, `[owner] kit_language` goes, notes use the English keys, the spec's part names are
  `LABELS["en"]`). `rh rounds ready` asks for `LABELS["en"]`; it asked for Spanish ones.
- Every prompt and doc names `harness.local.toml` for the local keys (`[private]`, `[harness]`, `[compute]`,
  `[slicer] app`); `harness-lesson` writes the clone path there, not where `rh doctor` refuses it.
- `print-plater` and `design-reviewer` name `rh plate`, `rh print-report` and `verify.py` (they named scripts of the
  pre-harness layout).
- `step-close` updates the harness by moving the pin's tag; `uv lock --upgrade-package` does not move a git tag.
- CI runs once per pull request (push on `main` only) and lints for undefined names and unused code.
- `checks.md` documents `GROUPS`, `SECTIONS` and `CHORD_DEV`; README and `AGENTS.md` list the local profile, the
  private-folder template and `tests/`.
- The template's `hardware.md` says its M3 row is assumed owned; `SUPPORT_MAX` is a fraction of the part's weight, as
  the print-plater measures it.

### Fixed
- An STL older than the project's shared CAD modules (`cad/fits.py`, `cad/cots/*.py`) was not caught: they were
  looked up inside the installed package. A new fit now fails the run until the parts are rebuilt.
- `[material] density` was documented but never read: the MuJoCo model used a fixed PLA density.
- A broken link in `docs/method/cad.md`; dead variables and unused imports.

## 0.2.0 · 2026-12-19

### Moving a project from 0.1.0
1. `/plugin marketplace update morante-robotics` and `/plugin update robotics-harness@morante-robotics`.
2. In `pyproject.toml` pin `…robotics-harness@v0.2.0`, then `uv sync`.
3. Move `[private]`, `[harness]`, `[compute]` and `[slicer] app`, `system_presets` from `harness.toml` to a new
   `harness.local.toml`, and add `harness.local.toml` to `.gitignore`.
4. `uv run rh doctor`: no FAIL. New in the template, worth copying: `ai-log.md`, section 0 of `datasheet.md`,
   `AGENTS.md` (with a one-line `CLAUDE.md`).

### Added
- README «Built with it»: a picture of the Spider-Bot replica, the first project built with the harness.
- README «Improving it from a project»: how a lesson reaches the harness (`harness-lesson`).
- `harness.toml` keys `[project] robot` (the whole robot's design and plates, `cad/<robot>/`, `print/<robot>/`, used
  by the assembly manual and `rh fresh`), `[harness] clone` (where `harness-lesson` puts lessons), `[slicer]
  system_presets` and `bed_type` in the defaults.
- Project template: `AGENTS.md` holds the project's instructions, read by Claude Code through a one-line `CLAUDE.md`
  and by other assistants directly.
- `rh doctor` warns when the Claude Code plugin and the Python tools are different versions, and names the slicer it
  will actually run.
- Test that the worked example and the template keep their shared files identical.
- `rh rules [page] [--section n]`: the CAD rules and method pages as the installed version has them (copied into
  the wheel). Agents and skills read them this way instead of through the plugin's folder, so a project's agents
  follow the rules of the harness version it pins, and other assistants can read them too. A project moves its pin
  when it updates the plugin: the new agents call `rh rules`, which older pins do not have (`rh doctor` warns).
- `harness.local.toml` (ignored by git, read over `harness.toml`) holds this computer's part: `[private]`,
  `[harness]`, `[compute]`, `[slicer] app` and `system_presets`. `rh doctor` FAILS when one of them has a value in the
  committed `harness.toml`.
- `rh new-project --private DIR` makes the private folder from `templates/private/` (`plan.md`, `tracking.md`,
  `interventions.csv`, `references/`, `inbox/`) and writes it into `harness.local.toml`.
- Project template: `ai-log.md`; section 0 «Decided, not planned yet» in the design datasheet, where the owner's
  decisions are written.
- `[project] branch` (the kit's links) and `[slicer] timeout_s`: `rh plate` stops a slicer that hangs.
- `design-loop` resumes from `fromRound`, making the improvement list of the previous round's score.
- Tests for `rh doctor`, the profile files, the time budget, `rh plate`, `rh print-report`, the walk gate's verdicts
  and the mass properties of the MuJoCo model; `tests/test_versions.py` keeps every version and tag in step.

### Changed
- «How it works» and the improvement cycle drawn in rows, readable at README width; README trimmed of what the docs
  already say.
- Workshop kits and the assembly manual are described as one HTML page read on a computer at the bench, not as a
  phone page (nothing in what is generated changes).
- Kits and the manual in the repo are in `[owner] docs_language`; `kit_language` is only the owner's own copy.
- The manual's built-in glossary keeps generic terms only; a robot's own terms go in its notes' `glossary`.
- `rh kit` and `figures.step_pictures` default to English file names and labels.
- The marketplace installs the plugin at the released tag (`"ref"`), and the `uvx --from …@vX.Y.Z` commands name
  it: plugin, template and pinned tools are always one version, never `main`.
- `cad-rules.md` names the `cad-designer` sections it points to (`cad-designer §4`), so §4 here is always «Look at the
  renders».
- `embreex` (core) and `gmsh` (`fea`) are skipped on Linux ARM, which has no wheels for them: the harness installs
  there (without FEA).

### Fixed
- The assembly manual made in a project's `kits/assembly-manual/` was never stamped (the folder was looked up inside
  the installed package), so `rh fresh` called it stale forever and refused every milestone commit.
- `step-close` named two days for old inbox files; `rh fresh` uses three.
- The kit's link to `hardware.md` was broken for a project in a subfolder of a repo (the worked example).
- `rh doctor --help` and `rh fresh --help` print their help instead of running.
- `rh verify --jobs N` runs every section in one process where there is no `fork` (Windows) instead of failing.
- The build watchdog's message pointed at a private document; it names the time budget section.

## 0.1.0 · 2026-12-19

First release, extracted from the harness that built the
[Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica).

### Added
- Claude Code plugin and marketplace: agents `cad-designer`, `cad-fixer`, `mesh-to-cad`, `design-reviewer`,
  `looks-judge`, `print-plater`, `project-documenter`, `optimizer`; skills `step-coordinator`, `step-close`,
  `harness-lesson`, `new-project`; workflow `design-loop`; the CAD rules.
- Python package and `rh` CLI by domain: core (profile, scaffold, doctor, fresh, figures, kits, time budget), cad
  (rounds, 21-check verifier, strength, mesh reference, build helpers), fab (Bambu Studio plates, print report), sim
  (MuJoCo model and walk gate for crank walkers).
- `harness.toml` project profile: owner, languages, printer, slicer, material, private folder, compute limits,
  generated outputs.
- Project template (`rh new-project`) with fits and DFM start values, bought-part modules, design template, build-log
  style, CI and pre-commit hook.
- Worked example `examples/boxed-block`, run end to end by the tests.
- Docs: getting started, configuration, workflow, CAD method, checks, simulation, improving, roadmap.
