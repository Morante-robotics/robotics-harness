# CAD: how a design is made and checked

How a design goes from a request to a part that is safe to print, and what each check asks. The project's own
`cad/README.md` has its conventions and folder layout; this page is for whoever designs or reviews a part (people
and the agents that model them). The checks one by one: [checks.md](checks.md).

## Working a design

- **Looks first.** The reference model is the spec; the mechanism fits inside the final-looking parts. **N1 form**
  (coarse STL, `min_gap` over the poses) before **N2 print** (`fits.py`, screws, retention, full `rh verify`);
  decide at the lowest level that answers; nothing goes to N2 before the owner approves its shape.
- **Top-down, in three phases**: (1) size from the printable minimums ([Calibration plate](#calibration-plate));
  (2) motion: the whole mechanism moves with no collision, by large layout moves; (3) simplify, then local problems.
  Every brief names its phase; the coordinator closes each phase by its gates and reports it.
- **Whole robot first.** Every design is checked inside the whole robot; nothing is printed or bought until the
  whole robot passes. Layout before scale; a larger scale is offered, never taken alone, and a new scale resets the
  fit tweaks.
- **Buy before designing around it**: a bought part enters a plan only with a live shop listing or `owned:`
  (`rh rounds validate` refuses it otherwise); its body and keep-out come from `cad/cots/`. One order once the robot
  is final, measured on arrival.
- **A local problem is solved whole**: one probe maps every neighbour at every pose; the fix clears all at once. A
  fix that failed twice: the next agent only measures and returns ranked options.
- «It fits» only with every part, screw, wire and assembly path counted in code; otherwise «it fits without X, Y».
- Gates and score are code, never estimated. The judge gets only the `JUDGE INSTRUCTION:` line, verbatim. Mesh
  exceptions are the owner's (`rh rounds except --reason`).
- Any print proposal tests the plan's next «done when». Probes and scratch scripts go in the scratchpad, never in
  the repo.

## Rounds

A design is worked in rounds, a method adapted from
[3dcodeverse's harness](https://github.com/gaoypeng/3dcodeverse/tree/main/harness) (Apache-2.0):
`rh rounds` ([`cad/rounds.py`](../src/robotics_harness/cad/rounds.py)) runs it, from the project root.

1. **Request** (`init`) and **plan** (`plan.json`, then `validate` until `PASS`). The validator catches, in
   code, what a review round used to: a part never assembled, a joint held by «gravity», a fit that is not in
   `fits.py`, a placeholder, a must-have with no acceptance item. A plan that changes after it validated is a
   re-plan: the rounds start over.
2. **Round 0**: the code is written from the plan, `check` runs every gate (`rh verify` at N2, the level's own
   check at N0 and N1) until no `FAIL`, then `round WS 0` snapshots the source, renders the views and writes the
   judge's brief.
3. **Blind judge**: a fresh agent that never sees the code reads only the brief and the pictures (the design next to
   the reference, the toy), scores the rubric's criteria ([`rubrics/looks.json`](../src/robotics_harness/cad/rubrics/looks.json))
   and answers each acceptance item. `score WS 0` turns that into a number with explicit caps (a gate `FAIL` caps it
   at 0.60, an unverified must item at 0.60–1.00) and one improvement list, gate failures first.
4. **Refine rounds**: exactly as many as were asked for in `spec.json`. Each one makes the last score's
   improvement list and nothing else, then packs and scores again. Rounds stop when they are done, when the score
   passes with nothing left to improve, or when it fell two rounds running; the deliverable is the best round
   (`best` restores its source).

```bash
uv run rh rounds validate cad/<design>
uv run rh rounds check cad/<design>
uv run rh rounds round cad/<design> 0      # prints the JUDGE INSTRUCTION
uv run rh rounds score cad/<design> 0
uv run rh rounds status cad/<design>
uv run rh rounds ready cad/<design> --kit <manual or step kit>.html   # N2: the ready-to-print checklist
```

Reference images are private (a product photo): `spec.json` names them as `{refs}/<file>`, and `{refs}` is
`harness.local.toml` `[private] refs` (or `$CAD_REFS` for one run), outside the repo.

## Shared numbers, light geometry

Designs that use another design's parameters import its `build.py` as a module (one source per number), never
copy a value: with the repo root on `sys.path`, `from cad import design` and `C = design("crankshafts")`
(the project's `cad/__init__.py`, [template](../src/robotics_harness/templates/project/cad/__init__.py)); a design loads its own `build.py` the same way. What several designs share is in one
module of the project's `cad/` (e.g. `cad/common.py`); the harness's build123d helpers are
`robotics_harness.cad.build`. The interfaces between designs live in the whole robot's design folder (e.g. `cad/robot/`): every other
file takes these numbers from there, never a copy.

Geometry stays light: no cut or check runs against a reference mesh (a downloaded body can be 100k triangles); checks
read the parametric parts' coarse STL, cached, or boxes. That STL is the model's own export, so `rh verify` (and
everything that loads parts through it) fails before any check when an STL is out of date with its `build.py` or the
shared modules (`fits.py`, a motion module): rebuild first. `B.export` stamps each STL with the sha256 of those files
(`out/<part>.sources.json`), so contents decide, not dates: a checkout or a merge that rewrites a file unchanged does
not force a rebuild. An STL without its stamp falls back to dates. An approved motion (scale, crank, path) lives in one module
(e.g. `cad/motion.py`); every design imports it, never a copy. Caching: one cache per slow input that does not depend
on the moving parts (see [Fast builds](#fast-builds)). A spec may name each interface's parts in `GROUPS`, so
`--only <group>` checks one interface instead of the whole robot.

## Fidelity to a reference mesh

p95 ≤ 3 % and max ≤ 6 % of the reference's largest extent, never below 1.0 / 2.0 mm (max checked on the 99.9th percentile: one stray sample does not decide), both ways, at the reference's scale: `rh mesh` ([`mesh_ref.py`](../src/robotics_harness/cad/mesh_ref.py)) `limits()`: a replica looks «more or less» like its reference; the judge and the owner decide the look. Other limits for one part only as an approved exception (`rh rounds except`, «From a mesh»).

## Calibration plate

Printed before the first part with a fit, not as a project's first step: until then sizes use the start values. Every
feature type the robot will use, each as a small coupon with steps of its clearance or size, on one plate.

| Coupon | Steps | Fills |
|---|---|---|
| Printed pin in a printed hole | 0.15 / 0.25 / 0.35 mm a side | `fits.TURN` |
| Steel pin or M3 screw in a printed hole | Ø3.1 / 3.3 / 3.5 | `fits.STEEL`, `cots/m3.py` `HOLE_D` |
| Self-tapping M3 pilot | Ø2.4 / 2.6 / 2.8 | `cots/m3.py` `PILOT_D` |
| Block in a window | 0.3 / 0.4 / 0.5 mm a side | `fits.WINDOW` |
| Two fixed parts side by side | 0.05 / 0.10 / 0.15 | `fits.NEIGHBOUR` |
| Snap (finger or slit tube) | interference 0.05 / 0.10 / 0.15 | `fits.SNAP_CAL` (check «strength») |
| Gear pair, module 1, in a pocket | tip room 0.25 / 0.40 / 0.50 | `fits.GEAR_TIP`, `fits.GEAR_BACKLASH`, `dfm.MODULE_MIN` |
| Loaded wall | 1.2 / 1.6 / 2.0 mm | `fits.WALL_MIN` |
| Engraved marks and digits | 0.4 / 0.6 mm deep, 2 / 3 mm high | `dfm.MARK_MIN` |

The calibration plate measures what only a print can tell (fits, snaps, layers, marks). Everything else a coupon
could test (whether a part sits, stays put, is guided) is a behaviour scenario in MuJoCo instead (`rh sim`,
[simulation.md](simulation.md) «Behaviour scenarios»); the reasons a coupon may still be printed are in
[Coupons](#coupons), and `rh rounds validate` refuses a coupon test without one.

Each reading goes to `measurements.csv`; each fit in `cad/fits.py` changes from `assumed` (the template's start
values, from an earlier project) to `measured` with its source. A fit still `assumed` makes `rh verify` WARN «prove
it on a coupon first».

## Coupons

Before a part over ~30 g or ~2 h, every new or changed fit, seat, joint and fragile feature is proven before the big
part is printed. **What it does is proven in simulation**: held under a push, a tilt, upside down or walking; guided;
stays seated; does not collide; the motor's torque suffices. That is a behaviour scenario in the spec's
`SIM["scenarios"]` ([simulation.md](simulation.md) «Behaviour scenarios»), checked by `rh sim`, and an acceptance item
with `how: "verify"` and check `scenarios`.

**A coupon only for what depends on the print itself**, an acceptance item with `how: "print"` and one `why_print`:

| `why_print` | What only a print shows |
|---|---|
| `fit` | the real clearance of a printed pair |
| `snap` | a snap's catch, hold and feel |
| `layers` | strength across the layers |
| `surface` | a catch face, overhang or bridge as it prints |
| `thread` | a self-tapping thread in plastic |
| `first_layer` | the bed flare on a moving part |
| `friction` | printed surfaces sliding |
| `cycles` | fatigue, on and off many times |
| `not_evaluated` | a scenario `rh sim` reports «not evaluated»: its contact model is too coarse |

A coupon (≤ ~10 g) is cut from the real geometry by the same `build.py`, with its pass test («the cap drops in and
lifts out by hand»). It is skipped only when the brief says so or every print-dependent item is unchanged from a
print that worked. Coupons are listed in the plan while designing and cut and handed over as one batch, from that
geometry, only once the whole robot passes.

## Bought parts: `cad/cots`

One module per item of the project's `hardware.md`, the one home of a bought part's sizes. Each has its dimension
constants (with their source: hardware.md, the datasheet, a coupon), `ITEM` (its hardware.md row), `SOURCE` (that
row's «Buy at» URLs, or `owned: <where>`), `MEASURED_ON_ARRIVAL` and `MEASURED`, and `body()` (at a local origin its
docstring gives), `cutout(fit=...)` (its pocket or hole, with the `fits.py` fit the designs use) and `keepout()`
(wires, lever travel, the hex key along a screw's axis). A design imports the constants (`from cad.cots import m3`;
`m3.HOLE_D`), never types them; the constants need no build123d. A new bought part goes into hardware.md first,
then here; `cots.problems()` (run by the project's `tests/test_cots.py`) fails a module with a missing field or a
source not in hardware.md. The template ships `m3.py`: clearance and self-tapping pilot from prints, not from the
tables for drilled metal.

## DFM: `cad/dfm.py`

What the project's printer prints, by feature type: the minimums (gear module, loaded wall, journal Ø with `TURN`,
M3 with `STEEL`, mark size; the measured ones imported from `fits.py`), `SUPPORT_MAX` (0.30 of a part's weight, the plater's ceiling) and
`ORIENT_RULE`, and the bed chamfer: `dfm.bed_chamfer(part, bed_normal, size=dfm.BED_CHAMFER)` chamfers 0.4 mm every
edge of the face printed on the bed (`dfm.bed_normal(PRINT_ORIENT[part])` gives that face's normal), against the
first layer's flare that jams gears and journals. Check 19 «bed chamfer» fails every `GEARS` part (or the spec's
`BED_CHAMFER = {"parts": [...], "size": 0.4}`) whose bed outline is not inset by it.

## Strength: `rh strength`

What breaks, checked before printing (check «strength»; `rh strength <spec> --fea` alone). Fast formulas first:
each snap's bending strain against the coupon that calibrates its kind (`SNAP_CAL` in the project's `cad/fits.py`; a
kind with no coupon is held to the 2 % rule and warned), Lewis bending of every gear tooth at the motor's stall, and
a hand (`strength.HAND`, 10 N at 5 mm) on every `SECTION_MIN` plane. Then linear FEA (scikit-fem + gmsh, P1
tetrahedra) for the junctions no formula fits, cut from the part's STEP. Every stress is compared with the material
along its direction in the print (`harness.toml` `[material] strength_mpa` in the layers, half across them, assumed
until a coupon): `PRINT_ORIENT`, or the spec's `STRENGTH["orient"]` where the plater lays a part differently. FAIL
under a safety factor of 1, WARN under 2. Each formula fails a real failure in `tests/test_strength.py`. A spec
declares it in `STRENGTH = {"snaps", "gears", "hand", "orient", "fea"}`.

## Simulation: `rh walk`

Whether the whole robot walks, checked before printing (check «walk», full check only; `rh walk <spec>` alone):
MuJoCo walks the model of `rh mjcf` for a few seconds on a table. Today it covers one mechanism class, the **crank
walker** (one motor, a gear train, cranks, legs on crank pins); the spec declares it in `WALK`. `rh viewer` runs
the same model live in the browser, the check's warnings marked on their parts. More in
[simulation.md](simulation.md).

## From a mesh

A part that exists only as a mesh is converted once, by the `mesh-to-cad` agent, into a design folder like any
other: the reference mesh is measured, never read by `build.py`.

1. The request, with the owner (what to keep, what to leave out, how much detail):
   `uv run rh rounds init cad/<design> --level N1 --purpose "..." --mesh <part>=<ref.stl> [--mesh ...] [--edit]
   [--view above|below] --rounds 1`. It writes the gates every conversion runs and the reference picture:
   - `source`: `build.py` reads no mesh (`rh mesh source`);
   - `build`: `build.py --sweep` rebuilds at another scale and with every wall and section scale at 0.8× and 1.2×,
     each one a valid closed solid;
   - `edit` (`--edit`, organic parts): `build.py --edit` moves the spine (a target curve, length +10 %, bow +3 mm);
   - `fidelity-<part>`: `rh mesh compare` against its reference at the default limits (relative to its size), with a
     heat map in `images/fidelity-<part>.png`. With `--view above` (or `below`), for a reference whose inside is not kept,
     only what a viewer outside sees counts, on both meshes.
2. The structure: primitives by their named dimensions; organic skins as a loft of ≤ 8 control sections along a
   spine of ≤ 5 points (≤ ~60 numbers per skin); shell walls as an offset, separate from the outer form; every
   detail placed in its host's frame, so it follows an edit; left and right as one model and a mirror.
3. Rounds as for any design: r00, the blind judge on `rh mesh views` (the design and the reference in the same four
   views and framing), the refine rounds the owner asked for, then their «it looks like it».
4. **Exceptions, per part, only with the owner's approval.** When a part cannot meet a rule within the agent's
   budget, the agent stops and asks for one (`EXCEPTION_REQUEST`: the rule, by how much, the heat map, its
   proposal). Three kinds exist: the part's own fidelity limits, the design's own judge threshold, a detail of the
   reference left out. Never more parameters or more time. Each is recorded with the owner's reason by
   `uv run rh rounds except cad/<design> <part> --reason "..." [--p95 MM] [--max MM] [--judge 0.69] [--drop "..."]`
   in `spec.json` `exceptions` (the only change to `spec.json` after `init`); `validate` refuses own limits or a
   lower threshold without one, and the judge's brief lists the details left out so it does not count them.

A worked example: [spider-bot-replica `cad/legs/`](https://github.com/Morante-robotics/spider-bot-replica/tree/main/cad/legs),
a downloaded leg as a 5-point spine and 6 sections (50 numbers for the blade's skin, ≈ 270 as a table of sections).

```bash
uv run rh mesh info <ref.stl>                         # size, triangles, watertight
uv run rh mesh sections <ref.stl> --axis z --n 12     # the sections to model from
uv run rh mesh compare cad/<design>/out/<part>.stl <ref.stl> --png heat.png   # limits from its size
uv run rh mesh views out.png --ref <ref.stl> --parts cad/<design>/out/<part>.stl
```

## Assembly steps

An `ASSEMBLY` step in `verify.py` is `(part, side)` (the part comes in straight, from that side) or `(part, path)`:
a list of moves in mm, in the order the part moves going in, e.g. `("body", [[0, 0, -30], [0, 4, 0]])` = lowered
30 mm, then slid 4 mm along +Y into place. The check starts at the place minus all the moves and sweeps each move
against the parts already in; it reports «goes in: down 30 mm, then +Y 4 mm» or «blocked on move 2 at 1.75 mm».
Against parts clear at the place it advances by the measured gap (a straight move cannot reach anything farther), so
a long path costs a handful of gap queries. An optional `{"at": k}` in the step's options sets the pose the machine
stands at for that step (turned by hand before it).

## Fast builds

A build takes what it takes; a fast one is iterated more. These are the ways builds were made fast. An optional limit,
`harness.local.toml` `[compute] budget_s` (default 0: off; env `CAD_BUDGET` wins), makes `build.py`'s watchdog
(`robotics_harness.core.timebudget`) stop a stage past it, name it and exit with code 3. `build.py` gets it through `robotics_harness.cad.build.part_args` (as `cad/_template/build.py`
does); `timebudget.reset(<part>)` gives each part its own budget, and `with timebudget.stage("<name>"):` around each
slow step makes the exit name the stage to fix. What keeps it fast:
- **Light while iterating.** Mesh builds take a lite mode (decimated shell, coarse sweeps) for trying a fix;
  `build.export(..., fine=False)` (the default) while iterating, `fine=True` only for the STL that is printed. The
  full-resolution build and the full check run once, at the end, and only their numbers are reported.
- **Compare options on simple shapes.** Candidate shapes (legs, shells) are first low-poly stand-ins (a few hundred
  triangles at their outer size) swept in seconds; the detailed mesh and the fine sweep only for the finalists.
- **Never against a reference mesh.** Cuts, `KEEP_IN` and probes use the parametric parts' coarse STL (cached) or
  boxes; a part that exists only as a mesh is converted first ([From a mesh](#from-a-mesh)).
- **Clearances are designed, not computed.** A cut that clears a moving part is one few-sided prism whose outline is
  measured from the motion (the wall samples the part comes within its clearance of, over its poses and assembly
  path, seen along the wall's normal: open to the top or the rim, or a shallow closed pocket), all cut in one
  boolean.
  Never hulls of sampled points, never offset copies of parts in OpenCascade (each one multiplied the faces: a base
  went from 1669 s to 22 s and a body from ≈ 3500 s to 32 s when they stopped).
- **One fuse, one cut** per part, never a boolean per feature with volume checks round each.
- **The proof is on meshes**: manifold3d `min_gap` of every moving part at every pose and along its path, in a few
  seconds, inside the build.
- **One cache per slow input that does not depend on the moving parts** (a skin, a part's fixed features), keyed by
  the text of the files it comes from. No chains of stage caches.
- Stage times are logged in `out/build-times.csv`.
