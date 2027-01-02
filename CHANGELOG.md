# Changelog

Newest first, one line per change ([semantic versioning](CONTRIBUTING.md#release)). Each release's full notes,
with the steps to move a project to it, are on its [GitHub release](https://github.com/Morante-robotics/robotics-harness/releases).

## Unreleased

### Changed
- A project no longer starts with the calibration plate: its first step is what study, calculation and simulation can settle
  before anything is bought or printed, and the plate waits for the first printed fit (Air Reach Bracer, which starts with
  sensors; asked for by its owner).

## 0.12.0 · 2026-12-30

The harness consolidated: one list of checks, warnings that can be read, no simulation run twice, every library at its newest.

### Added
- CI: the `retry` workflow runs again an `install` job GitHub cancelled in the queue, for want of a macOS runner.
- `rh fresh check` WARNs, without failing, when a build-log entry is over 900 words: Spider-Bot's final-assembly log had
  grown to 6,500 words, a quarter of them about versions of the harness.
- `rh rules style` «Length»: an entry is about the robot (tool versions get none), how long each text is, and what to drop
  when an entry closes; `step-close` prunes the entry it closes.
- CI: the `versions` workflow. A release pull request is red while a library or an action has a newer version that fits; its
  button puts them up on a branch, with the tests and a pull request. Dependabot does it for the repo's own actions.
- Tests cap the number of checks and the size of each `rules/` page, as they did the prompts': raising a cap needs its reason here.

### Changed
- One list of checks, `cad/checks.py`: the report, the runs, the names a plan may use and `rules/checks.md` come from it or
  are tested against it (it was kept by hand in six places that no longer agreed).
- The checks have names and eight families, no numbers (1 integrity, 2 motion, 3 gears, 4 retention, 5 assembly, 6 print,
  7 keep-out, 8 access, 9 joints, 9b sections, 10 marks, 11 seats, 12 keep-in, 13 minimums, 14 closed, 15 features, 16 seat,
  17 openings, 18 nozzle, 19 bed, 20 strength, 21 walk, 22 scenarios, 23 operate). Spec fields and verdicts are the same.
- Every spec field is documented once, by family, in `rh rules checks`; `rh verify --help` fits a screen.
- Behaviour scenarios (`SIM`) are simulated again only when something they depend on changed: any mesh, the design's or the
  simulator's code, the spec, a sliced plate the masses come from, a library's version. The report says «reused» and the
  date. `rh sim` and `--no-cache` always simulate, «not evaluated» is never kept, and `rh rounds ready` FAILs on a reused result: before a print, `--no-cache`.
- Newest versions: numpy 2.6, trimesh 5.2.6, scikit-fem 13.1, manifold3d 4.0 and every GitHub action, in the project's
  template too. Every library installs on Intel and Apple Macs and on Linux (`required-environments`), so MuJoCo stays at
  3.10 and CoACD at 1.0.7, the last ones for Intel Macs; build123d waits at 0.13 for the next bd-warehouse.
- Fewer warnings, none turned from a FAIL: `integrity` leaves gear teeth and the walls «minimums» measures to their own
  check (where «minimums» is told not to look, `MIN_WALL` still counts, in one line for all parts); a part's thin uprights
  take one line, up to six named; support on the parts themselves, one line for all.
- A lesson first widens the check that should have seen it, and reaches the harness when seen twice or when it spoiled a
  print; at most one release per closed step (`CONTRIBUTING.md`, harness-lesson, step-close).
- Step kits (coupons, tests) live in the private folder until their entry is written; the repo keeps the assembly manual only.
- `rh walk` says that it does not model the batteries.
- step-close asks for the metrics that get filled; the design-loop workflow no longer repeats its agents' rules.
- step-coordinator: a test uses what the workshop has and takes apart nothing that does not come apart.

### Fixed
- Thin uprights were not checked on a part with no overhang, and only the first three were named.
- On macOS the second process of `rh verify` could crash in the system's maths library and the report said FAIL: its checks
  now run in the first one.
- `rh verify` and `rh sim` could end with no report: a cut leaves needle-thin triangles, on which CoACD aborts, and crumbs
  with no volume (both seen on Spider-Bot's leg with manifold3d 4.0). They are merged away, moving nothing over 0.001 mm.
- `usage_report.py` finds the sessions opened from a parent folder: it goes by the folder each message ran in.
- `gears` has its own section in the report: a plan's must checked by it stayed pending, its lines sat in «motion».

### Moving a project from 0.11.x
In `pyproject.toml` pin `…robotics-harness@v0.12.0`, `uv lock --upgrade` (the newest libraries), `uv sync`, `/plugin update robotics-harness@morante-robotics`.
`verify.py` needs no change. Copy the cache step of the template's `.github/workflows/verify.yml` into the project's, or its
CI simulates every scenario each time. Step kits in `kits/` whose entry is written can go; the manual stays.

## 0.11.0 · 2026-12-30

A lesson from Spider-Bot's first closed robot: its switch went in well, and nobody could work it.

### Added
- Check 23 `operate` of `rh verify`: what a person works once the machine is closed (switch, button, charging port),
  declared in the spec's `OPERATE`, is reached by a finger from outside past every part. Spider-Bot's switch passed
  check 8, which asks it only while assembling; its lever sat in a slot no finger entered, and the hole was scraped by
  hand. A part named as one (switch, button, knob, usb, jack) with no entry WARNs. Runs in `--smoke` too.
- `cad-rules` 3.4: room for a finger from outside at both ends of the travel.

### Moving a project from 0.10.x
In `pyproject.toml` pin `…robotics-harness@v0.11.0`, `uv sync`, `/plugin update robotics-harness@morante-robotics`.
Declare in `OPERATE` what a person works (`rh verify --help` has the form), or `"tool": None` with why nobody does.

## 0.10.0 · 2026-12-29

Lessons from Spider-Bot's new drive train: a leg simulation that blamed the robot, and an assembly manual hard to follow.

### Added
- `pin_tilt` in a `walk` scenario: a released leg's free tilt on its crank pin, measured on the parts. A hinge had
  stopped a crank whose legs moved freely in the hand. Tilting past it FAILS.
- `rh sim` says «not evaluated: the solver lost a contact» when a leg goes over 1 mm into a guide it clears as
  designed, instead of «jams». A guide drawn too fat still FAILS.
- `rh kit --manual`: a MISSING line for a robot plate with parts switched off («Printable»); more notes keys for a
  plainer page (`names`, `titles`, `parts`, `before`, `see_through`…: `rh kit --help`).
- `rh rounds validate`: a plan can name every check `rh verify` reports (features, closed, seat, openings, nozzle, bed).

### Changed
- The assembly manual and the robot's plates are always the final version, from zero: no section, step or plate for
  someone half way; what the owner can skip is said in the chat (project-documenter, print-plater, step-coordinator).
- Step pictures: nearer parts hide farther ones pixel by pixel, the arrow is the whole way in, the end is marked green.

### Fixed
- Simulations no longer use MuJoCo's native convex collision: some contacts got their normal the wrong way round and
  drew a leg into its post at rest.
- Explicit contact pairs take the robot's friction and stiffness; MuJoCo's own let legs through posts far too fat.

### Moving a project from 0.9.x
In `pyproject.toml` pin `…robotics-harness@v0.10.0`, `uv sync`, `/plugin update robotics-harness@morante-robotics`.
Run the full `rh verify` again on a design with behaviour scenarios: contacts changed, so a verdict may too. Make the
assembly manual again (`rh kit … --manual`): its pictures changed, and a plate with parts switched off is MISSING.

## 0.9.0 · 2026-12-21

Lessons from Spider-Bot's housekeeping: two document checks that WARN, one design review per design.

### Added
- `rh fresh check` WARNs, without failing, when a datasheet's §0 «Decided, not planned yet» holds more than 12
  entries: Spider-Bot's had grown into ~60 lines of session notes that buried the one open decision.
- `rh doctor` WARNs when a project's `build-log/STYLE.md` is a near copy of `rh rules style` (≥ 90 % alike): Spider-Bot's
  was three lines apart, still won over the pinned version and named a `harness.toml` key that does not exist.

### Changed
- The design-review template keeps one review, the current one: Spider-Bot's had stacked three pre-print passes.

### Moving a project from 0.8.x
In `pyproject.toml` pin `…robotics-harness@v0.9.0`, `uv sync`, `/plugin update robotics-harness@morante-robotics`.
`uv run rh doctor` WARNs on a `build-log/STYLE.md` copied from the harness: delete it, or keep only what differs.
`uv run rh fresh check` WARNs on a datasheet §0 grown past 12 entries: move what a plan carries or is done out of it.
Existing designs keep their `design-review.md`; the line «one review, the current one» reaches `cad/_template` only in
new projects (copy it by hand if you want it).

## 0.8.0 · 2026-12-21

A reduction: no docs for people beyond the README, a shorter coordinator, one home for every rule.

### Changed
- `docs/` is gone. The pages agents read move to `rules/` (`rh rules` unchanged); `workflow.md`,
  `agents-and-skills.md`, `getting-started.md`, `improving.md` and `roadmap.md` are deleted, their rules kept in the
  one skill, agent or `CONTRIBUTING.md` that owns each; the roadmap becomes GitHub issues.
- `step-coordinator` 16.3 → 10.5 kB: «How a design is worked» moves to `rh rules cad --section "Working a design"`,
  the tests on the real robot to `rh rules simulation --section "Tests in stages"`.
- The build-log style is `rh rules style` (`rules/style.md`), at the version a project pins; new projects no longer
  get a copy, and a project's own `build-log/STYLE.md` still wins.
- `harness-lesson` points at `CONTRIBUTING.md` «Where a change goes» instead of copying it; `CONTRIBUTING.md` holds
  the two-copies method, versions and new domains.
- Shorter descriptions for `looks-judge`, `mesh-to-cad`, `project-documenter`, `harness-lesson`, `step-close`.
- The README is shorter and no longer counts the checks in prose (it said 21 and 22).
- This CHANGELOG keeps one line per version before 0.8.0; the full notes stay on the GitHub releases.
- The build time limit is off by default (`[compute] budget_s = 0`) and no longer «a bug»: Spider-Bot turned it off
  («builds take what they take»). Its speed lessons stay, as `rh rules cad --section "Fast builds"`.
- The optimizer runs only when the owner asks; `step-close` no longer launches it (one audit on Spider-Bot, every
  proposal declined).
- `cad-rules`: fasteners come from `hardware.md`, the brief and the calibration plate (it said «M2 self-tapping first»
  and «self-tapping M3 in PLA fails»; Spider-Bot self-taps every M3 into Ø2.8 pilots); `KEEP_IN` where a shell holds
  parts, not in every spec; what the checks already test (fits the bed, gears over a turn, snap strain, support
  share) is no longer repeated. `cad-designer` sizes loaded walls by `fits.WALL_MIN` (it said 1.2 mm, which broke).

### Added
- `tests/test_prompts.py` caps every prompt's size and checks every relative link in the repo's Markdown.

### Removed
- The template's `sim/README.md`; the example's unreferenced `section-0.png`.

### Moving a project from 0.7.x
In `pyproject.toml` pin `…robotics-harness@v0.8.0`, `uv sync`, `/plugin update robotics-harness@morante-robotics`.
A project may delete its `build-log/STYLE.md` to follow `rh rules style`, or keep it as its own style. A project
that wants the build limit sets `[compute] budget_s` in `harness.local.toml`.

## Earlier releases

- **0.7.1** · 2026-12-21 · a designed interference in the behaviour scenarios is welded, not a preload.
- **0.7.0** · 2026-12-21 · shorter agents, `rh verify` split into a package, strict frontmatter and command tests,
  mesh conversion fixes, `[owner]` language keys removed.
- **0.6.0** · 2026-12-20 · the product brief (`[product]`), only four kinds of question reach the owner, behaviour
  scenarios (check 22, `rh sim`), `why_print` for coupons.
- **0.5.0** · 2026-12-20 · tests in stages on the real robot, optional calibration (`WALK["measured"]`,
  `rh walk --compare`), STL staleness by content hash.
- **0.4.0** · 2026-12-20 · `rh viewer` (the MuJoCo model live in the browser), template CI publishing it on Pages.
- **0.3.1** · 2026-12-19 · the `install` workflow; `rh figures` and `rh kit` crash fixes.
- **0.3.0** · 2026-12-19 · English everywhere (kits, manual, `LABELS["en"]`); STLs stale against shared CAD modules.
- **0.2.0** · 2026-12-19 · `harness.local.toml`, `rh rules`, the private folder, `AGENTS.md` in the template,
  versions pinned to the release tag.
- **0.1.0** · 2026-12-19 · first release, extracted from the harness that built the
  [Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica).
