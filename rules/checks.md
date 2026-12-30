# The checks of `rh verify`

`rh verify <design>/verify.py` runs every check a design's spec asks for and writes one report: a verdict line
(`PASS`, `FAIL`, or `PARTIAL` for a partial run), every FAIL, a count per check and the closest gaps; the full report
goes to `--out` (or `.verify-last.txt` next to the spec). Exit code 0 only on PASS.

The spec is a Python file next to the design (`cad/_template/verify.py` is the template; the field-by-field
reference is `uv run rh verify --help`, the module's docstring). Only `PARTS` and `poses()` are required; every other
field turns its check on.

| # | Check | Asks | Spec fields |
|---|---|---|---|
| 1 | integrity | every printed part one closed solid, fits the bed, no wall under `MIN_WALL` | `PARTS`, `BED`, `MIN_WALL` |
| 2 | motion | no overlap and no gap under `MIN_GAP` between any two parts at any motion step | `MOTION`, `poses()`, `ALLOWED_CONTACT`, `PAIR_GAP` |
| 3 | gears | meshing pairs keep their backlash inside `GEAR_GAP` at every step | `GEARS`, `GEAR_MOTION`, `GEAR_GAP` |
| 4 | retention | every loose part pushed 26 ways and tilted: something stops it within its play | `RETAIN` (`play`, `tilt`, `spin`, `slide`, `by`, `with`) |
| 5 | assembly | each part goes in along its direction or path past the parts before it; bench steps and sub-assemblies | `ASSEMBLY` |
| 6 | print | overhangs in print orientation; support nobody can reach; thin upright pegs | `PRINT_ORIENT` |
| 7 | keep-out | zones carried by a part (a gear's faces plus its axial room) stay empty | `KEEP_OUT` |
| 8 | access | the finger or tool for each fastener reaches it when it goes in | `ACCESS`, `tool()` |
| 9 | joints | every joint keeps at least its measured fit; `assumed` fits WARN | `JOINTS` (with `fits.py`) |
| 9b | sections | no plane through a declared neck thinner than its minimum | `SECTION_MIN` |
| 10 | marks | every gear and phased part has its alignment mark | `MARKS`, `MARK_GEOM`, `GEAR_GEOM` |
| 11 | seats | each part sits fully home on its seat | `SEATS` |
| 12 | keep-in | parts stay inside a reference envelope (a shell's inside), with bounded exceptions | `KEEP_IN` |
| 13 | minimums | gear module, walls and marks at least what the nozzle prints | `MINIMUMS` |
| 14 | closed | windows that must be shut are shut | `CLOSED` |
| 15 | features | designed features survived the fuse | `FEATURES` |
| 16 | seat fit | fixed parts touch, they do not interpenetrate (printed, they rock) | `SEAT` |
| 17 | openings | every through-opening of a shell has a function; LEDs are seen | `OPENINGS`, `LED_VISIBLE` |
| 18 | nozzle | no region thinner than the nozzle's line | `NOZZLE` |
| 19 | bed chamfer | gears and journals have their bed edges chamfered against the first layer's flare | `BED_CHAMFER`, `GEARS`, `PRINT_ORIENT` |
| 20 | strength | snaps, gear teeth, hand loads on sections, FEA of junctions (`rh strength`) | `STRENGTH`, `SECTION_MIN` |
| 21 | walk | the robot walks on a table in MuJoCo (`rh walk`); once measured, the model against the real robot | `WALK` (`measured`) |
| 22 | scenarios | parts held by contact only sit, stay put pushed, turned over or shaken, and released legs stay on their pivot (`rh sim`); too coarse a contact is «not evaluated» | `SIM` |
| 23 | operate | what a person works once everything is closed (switch, button, charging port) is reached from outside | `OPERATE`, `tool()` |

Fields that steer a run rather than turn a check on: `GROUPS` (`{name: [parts]}`, one interface's parts, for
`--only <name>`), `SECTIONS` (cut planes `(point, normal)` for the `section-N.png` pictures), `CHORD_DEV` (the STL's
chord deviation, at most 0.05 mm: wall samples thinner than `MIN_WALL` by no more than it are a WARN, the facets'
error, not a FAIL).

## Two classes of tolerance

- **Fits**: pairs where a part moves, gears, `JOINTS`, `PAIR_GAP` pairs, retention, seats and assembly paths are
  checked to their fit (`cad/fits.py`, 0.05–0.1 mm: a print showed 0.1 makes a part jam or go loose).
- **The rest** is checked to `COARSE` (0.4 mm, the nozzle's line): a gap between two fixed parts with no fit declared
  that is under `MIN_GAP` but not an overlap is a WARN, not a FAIL. An overlap between fixed parts is still a FAIL.

## Runs

| Run | When | What it skips |
|---|---|---|
| `--smoke [--only parts]` | after every small fix: seconds | motion sweep, assembly, access, print (always `PARTIAL`) |
| `--quick [--only parts]` | a moving part changed | wall thickness, FEA, walk, scenarios; retention at the first step only (`PARTIAL`) |
| full (`--out … --render …`) | once, at the end; in CI on every push | nothing |

The order while working: `--smoke --only <parts>` after each edit (≤ 10 s); `VERIFY_STEP=30 … --quick --only
<parts>` once when a moving part changed (≈ 30 s); before the full run, one `--smoke` with no `--only` (≈ 30 s: it
catches parts outside the `--only` that a shared number moved). The full run happens **once**; a FAIL there is fixed
with quick checks of the touched parts and the full run repeats once more at most. Report its time. Only the full run proves retention
over the turn, and it samples 3 poses: a play that peaks between them needs a probe at every pose. A FAIL is fixed in
the design, never by loosening the spec; a check that does not apply is explained in the spec and the output.

`--render DIR` writes `assembly.png`, `assembly-steps.png` (one panel per step, the tool in red) and `section-N.png`:
look at them ([cad-rules](cad-rules.md) §4). Results are cached in `.cad_verify_cache.pkl` next to the spec.

## Gotchas

- With more than one job, retention and print run in a forked second process. A spec must not start a mesh-boolean
  engine at import (e.g. `trimesh.boolean.union`): its threads hang the fork. Build hardware as one solid
  (`trimesh.creation.revolve`, `rod()`), or run with `--jobs 1`.
- An STL out of date with its `build.py` or a shared module fails the run before any check: rebuild first. Contents
  decide through the export's stamp (`out/<part>.sources.json`); an STL exported without one, by dates.
- `RETAIN` `play` must exceed the joint's free gap along a diagonal (a 0.5 mm window lets a block move 0.71 mm
  diagonally): set it to what the part may rattle, not to the fit.
