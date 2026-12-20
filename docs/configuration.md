# Configuration: `harness.toml`

Every project has two profile files at its root:

- `harness.toml`, committed: the project, the person who decides, the printer. Nothing secret, no local paths.
- `harness.local.toml`, ignored by git and read over it: this computer's part, the sections `[private]`,
  `[harness]`, `[compute]` and `[slicer]` `app` and `system_presets`. `rh doctor` FAILS when one of them has a value
  in `harness.toml`.

The owner's personal preferences beyond them go in their own `CLAUDE.local.md` (not committed). `rh new-project`
writes both (`--private DIR` also makes the private folder); `rh doctor` checks them. Missing keys take the defaults
below (`src/robotics_harness/core/config.py`).

The project root is the nearest folder holding `harness.toml`, searched from the current folder upwards (else the git
root, else the current folder): run `rh` from anywhere inside the project.

## `[project]`

| Key | Default | Used by |
|---|---|---|
| `name` | `""` | kits and manual titles, docs |
| `repo` | `""` | the workshop kit's link to `hardware.md`: `<repo>/blob/<branch>/hardware.md`, or for a project in a subfolder of a repo its `…/tree/<branch>/<folder>` URL |
| `branch` | `"main"` | the repo's default branch, for that link |
| `robot` | `"robot"` | the whole robot's design folder `cad/<robot>/` and its plates `print/<robot>/`: the assembly manual is made from them (`rh kit --manual`, `rh fresh`) |

## `[owner]`

| Key | Default | Used by |
|---|---|---|
| `name` | `"the owner"` | how agents, plans (`asked`, exceptions) and documents name the person who decides |
| `chat_language` | `"en"` | the language the main session and the agents' returns use with the owner |
| `docs_language` | `"en"` | the public repo's build log and READMEs. Kits and the assembly manual are always in English |
| `when_torn` | «the fewest changes, prints and tests that still do the job» | the coordinator's default between options that both pass |

## `[printer]` and `[material]`

| Key | Default | Used by |
|---|---|---|
| `printer.model` | `"generic FDM printer"` | docs, the plater |
| `printer.bed` | `[220, 220, 250]` | the plater, the designer (parts must fit lying their best way) |
| `printer.nozzle`, `printer.layer` | `0.4`, `0.2` | the designer's printability rules |
| `material.name` | `"PLA"` | strength reports |
| `material.strength_mpa` | `39.0` | check 20: the strength in the layers (across them: half, until a coupon) |
| `material.density` | `1.24` | g/cm³, solid: masses in the MuJoCo model (`rh mjcf`, `rh walk`) for a part not on a sliced plate yet |

## `[slicer]`

| Key | Default | Used by |
|---|---|---|
| `app` (local) | `""`: Bambu Studio's macOS install | `rh plate`, `rh doctor`; on Linux set it to the executable |
| `system_presets` (local) | `""`: Bambu Studio's macOS preset folder | `rh plate` (merges each preset's inheritance chain) |
| `printer_profile`, `process_profile`, `filament_profile` | `""`: Bambu Lab X1 Carbon, 0.20 mm Standard, Bambu PLA Basic | `rh plate` |
| `bed_type` | `""`: Textured PEI Plate | `rh plate --standard` |
| `timeout_s` | `1800` | `rh plate`: a slice that takes longer is stopped and reported, never waited out |

`rh plate` drives Bambu Studio's command line only. Another slicer (OrcaSlicer, PrusaSlicer) is a harness change (a
lesson, see [improving.md](improving.md)).

## `[private]` (local)

A folder **outside** the repo, made by `rh new-project --private DIR` from `templates/private/`: `plan.md` (phases and
their «done when»), `tracking.md` (phase states, purchases, a metrics row per closed step), `interventions.csv`,
`references/` (the looks judge's reference images) and `inbox/` (photos and videos from the bench); the optimizer's
reports land there too. Nothing in it is published.

| Key | Default | Used by |
|---|---|---|
| `dir` | `""` | every agent that reads or writes private files; `rh doctor` FAILS if it is inside the repo |
| `refs` | `<dir>/references` | `{refs}` in `spec.json` (the looks judge's reference photos); `$CAD_REFS` wins for one run |
| `inbox` | `<dir>/inbox` | the documenter; `rh fresh check` names inbox files older than three days; `$HARNESS_INBOX` wins |

Relative paths are from the project root; `~` is expanded.

## `[harness]` (local)

| Key | Default | Used by |
|---|---|---|
| `clone` | `""` | the `harness-lesson` skill: the local clone of robotics-harness where lessons become branches (asked once, then written here) |

## `[compute]` (local)

| Key | Default | Used by |
|---|---|---|
| `threads` | `4` | the coordinator's planning |
| `heavy_jobs` | `1` | builds and full checks at once |
| `budget_s` | `60` | the build watchdog: a stage over it exits 3 naming the stage (`$CAD_BUDGET` wins; 0 = off) |

## `[outputs.<name>]`

Generated documents kept current at milestones besides the assembly manual (a bill of materials, a poster). `rh
fresh check` hashes their inputs and names the stale ones; the pre-commit hook and CI refuse a milestone commit (a
plate, a kit, the build log) while one is stale.

```toml
[outputs.bom]
stamp = "docs/bom-sources.json"            # written by the make command when it finishes
make = "uv run python docs/src/bom.py"
inputs = ["hardware.md", "docs/src/*"]     # the project's CAD files are always added
```

The MuJoCo model and the live viewer are not outputs: CI builds them on every push to main and publishes them
(`rh mjcf --publish`, `rh viewer`, the template's `verify.yml` and `viewer.yml`); nothing to commit.
