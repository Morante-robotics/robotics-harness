# Configuration: `harness.toml`

Every project has a `harness.toml` at its root: what the agents and tools need to know about the project, the person
who decides, the printer and the computer. It is committed with the project (nothing in it is secret); the owner's
personal preferences beyond it go in their own `CLAUDE.local.md` (not committed). `rh new-project` writes a filled-in
copy; `rh doctor` checks it. Missing keys take the defaults below (`src/robotics_harness/core/config.py`).

The project root is the nearest folder holding `harness.toml`, searched from the current folder upwards (else the git
root, else the current folder): run `rh` from anywhere inside the project.

## `[project]`

| Key | Default | Used by |
|---|---|---|
| `name` | `""` | kits and manual titles, docs |
| `repo` | `""` | the workshop kit's link to `hardware.md` (`<repo>/blob/main/hardware.md`) |
| `robot` | `"robot"` | the whole robot's design folder `cad/<robot>/` and its plates `print/<robot>/`: the assembly manual is made from them (`rh kit --manual`, `rh fresh`) |

## `[owner]`

| Key | Default | Used by |
|---|---|---|
| `name` | `"the owner"` | how agents, plans (`asked`, exceptions) and documents name the person who decides |
| `chat_language` | `"en"` | the language the main session and the agents' returns use with the owner |
| `docs_language` | `"en"` | the public repo: build log, READMEs, the kits and the assembly manual in `kits/` (`rh kit --lang`; `en` and `es` are built in) |
| `kit_language` | `"en"` | the owner's own copy of a kit or the manual, in the private folder, made only when it differs from `docs_language` |
| `when_torn` | «the fewest changes, prints and tests that still do the job» | the coordinator's default between options that both pass |

## `[printer]` and `[material]`

| Key | Default | Used by |
|---|---|---|
| `printer.model` | `"generic FDM printer"` | docs, the plater |
| `printer.bed` | `[220, 220, 250]` | the plater, the designer (parts must fit lying their best way) |
| `printer.nozzle`, `printer.layer` | `0.4`, `0.2` | the designer's printability rules |
| `material.name` | `"PLA"` | strength reports |
| `material.strength_mpa` | `39.0` | check 20: the strength in the layers (across them: half, until a coupon) |
| `material.density` | `1.24` | masses where no slicer figure exists |

## `[slicer]`

| Key | Default | Used by |
|---|---|---|
| `app` | `""`: Bambu Studio's macOS install | `rh plate`, `rh doctor`; on Linux set it to the executable |
| `system_presets` | `""`: Bambu Studio's macOS preset folder | `rh plate` (merges each preset's inheritance chain) |
| `printer_profile`, `process_profile`, `filament_profile` | `""`: Bambu Lab X1 Carbon, 0.20 mm Standard, Bambu PLA Basic | `rh plate` |
| `bed_type` | `""`: Textured PEI Plate | `rh plate --standard` |

`rh plate` drives Bambu Studio's command line only. Another slicer (OrcaSlicer, PrusaSlicer) is a harness change (a
lesson, see [improving.md](improving.md)).

## `[private]`

A folder **outside** the repo for what must not be published: the plan and tracking sheet, the intervention log
(`interventions.csv`), reference images for the looks judge, the inbox of photos and videos from the bench, the
optimizer's reports.

| Key | Default | Used by |
|---|---|---|
| `dir` | `""` | every agent that reads or writes private files; `rh doctor` FAILS if it is inside the repo |
| `refs` | `<dir>/references` | `{refs}` in `spec.json` (the looks judge's reference photos); `$CAD_REFS` wins for one run |
| `inbox` | `<dir>/inbox` | the documenter; `rh fresh check` names inbox files older than three days; `$HARNESS_INBOX` wins |

Relative paths are from the project root; `~` is expanded.

## `[harness]`

| Key | Default | Used by |
|---|---|---|
| `clone` | `""` | the `harness-lesson` skill: the local clone of robotics-harness where lessons become branches (asked once, then written here) |

## `[compute]`

| Key | Default | Used by |
|---|---|---|
| `threads` | `4` | the coordinator's planning |
| `heavy_jobs` | `1` | builds and full checks at once |
| `budget_s` | `60` | the build watchdog: a stage over it exits 3 naming the stage (`$CAD_BUDGET` wins; 0 = off) |

## `[outputs.<name>]`

Generated documents kept current at milestones besides the assembly manual (a 3D viewer, a published model). `rh
fresh check` hashes their inputs and names the stale ones; the pre-commit hook and CI refuse a milestone commit (a
plate, a kit, the build log) while one is stale.

```toml
[outputs.viewer]
stamp = "viewer/sources.json"              # written by the make command when it finishes
make = "uv run python viewer/src/export.py"
inputs = ["cad/robot/verify-result.txt", "viewer/src/*"]   # the project's CAD files are always added
```
