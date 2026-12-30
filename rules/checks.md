# The checks of `rh verify`

`rh verify <design>/verify.py` runs every check a design's spec asks for and writes one report: a verdict line
(`PASS`, `FAIL`, or `PARTIAL` for a partial run), every FAIL, a count per check and the closest gaps; the full report
goes to `--out` (or `.verify-last.txt` next to the spec). Exit code 0 only on PASS.

The spec is a Python file next to the design (`cad/_template/verify.py` is the template). Only `PARTS` and `poses()` are
required; every other field turns its check on. The checks come in eight families, one question each; read the family
you need (`uv run rh rules checks --section held`). Their one list is
[`cad/checks.py`](../src/robotics_harness/cad/checks.py): the names below are those of the report and of `plan.json`.

## The spec's parts and motion

```python
PARTS = {"frame": {"stl": "frame.stl", "fixed": True},
         "shaft": {"stl": "shaft.stl"},                   # "phased": True: its angle matters, it needs a mark
         "pin":   {"mesh": rod(3.0, 12, [0, 0, 0], [1, 0, 0]), "hardware": True},
         "jig":   {"stl": "jig.stl", "bench": True}}      # used on the bench, not in the machine: only assembly,
                                                          # integrity, print and pictures see it
MOTION = [0, 30, 60, ...]                                 # values passed to poses(); default [0]
def poses(t): return {"shaft": 4x4 matrix, ...}           # parts left out stay where their STL puts them
SECTIONS = [([0, 0, 0], [1, 0, 0])]                       # cut planes (point, normal) for the section-N.png pictures
GROUPS = {"i7": ["shaft", "frame"]}                       # one interface's parts, for --only i7
CHORD_DEV = 0.05                                          # the STL's chord deviation (at most 0.05 mm)
```

## Prints: does each part come off the printer as drawn?

| Check | Asks | Spec fields |
|---|---|---|
| integrity | every printed part one closed solid that fits the bed, no wall under MIN_WALL | `PARTS`, `BED`, `MIN_WALL` |
| print | overhangs in print orientation, support nobody can reach, thin upright pegs | `PRINT_ORIENT` |
| minimums | gear module, walls and marks at least what the nozzle prints well | `MINIMUMS`, `GEAR_GEOM`, `MARK_GEOM` |
| nozzle | no region thinner than the nozzle's line | `NOZZLE` |
| bed | bed-side edges of gears and journals chamfered against the first layer's flare | `BED_CHAMFER`, `GEARS`, `PRINT_ORIENT` |

```python
MIN_WALL, BED = 0.8, (256, 256, 256)
PRINT_ORIENT = {"shaft": 4x4}                 # how each part lies on the bed (default: as in its STL)
MINIMUMS = {"parts": ["shaft", "idler"], "module": 1.0, "wall": 2.0, "mark": 3.0, "wall_frac": 0.01,
            "except": [{"part": "idler", "box": ((x0, y0, z0), (x1, y1, z1)), "why": "snap finger: flexes"}]}
GEAR_GEOM = [{"part": "shaft", "origin": [0, 0, 0], "axis": [1, 0, 0], "width": 3.0, "teeth": 12}]
                                              # origin: on the gear's axis at its mid-face, the part's STL frame
MARK_GEOM = {"shaft": "out/shaft-marks.stl", "idler": None}   # the engraving's cutter (mesh or STL path), or None:
                                              # no mark feature (MARKS says why, e.g. «any tooth»)
NOZZLE = {"min": 0.4, "area": 5.0}            # no connected region over `area` mm² thinner than `min`; the
                                              # MINIMUMS["except"] boxes are skipped
BED_CHAMFER = {"parts": ["shaft"], "size": 0.4}   # default: every printed part in GEARS (cad/dfm.bed_chamfer)
```

`print` also reports overhangs whose support would stand on the part itself (a pocket, under a bridge: nobody reaches
it, or with «On build plate only» it prints over air) and pegs printed upright thinner than Ø4, which break along the
layers: one WARN line per part, and each one is answered in the design review with what loads it in the hand, not with
where it ends up (a cap's thin uprights were explained as «held by the part they slide into»; the next day an ear of
that cap split between layers at the bench). A wall reading under the minimum by no more than `CHORD_DEV` is the facets' error, not counted. A part in
`MINIMUMS` has its walls measured there, not again by `integrity`; a gear's teeth never count as walls.

## Moves: does everything turn without touching what it should not?

| Check | Asks | Spec fields |
|---|---|---|
| motion | no overlap and no gap under MIN_GAP between any two parts at any motion step | `MOTION`, `poses()`, `ALLOWED_CONTACT`, `PAIR_GAP`, `MIN_GAP`, `COARSE` |
| gears | meshing pairs keep their backlash inside GEAR_GAP at every step | `GEARS`, `GEAR_MOTION`, `GEAR_GAP` |
| keep-out | zones carried by a part (a gear's faces plus its axial room) stay empty | `KEEP_OUT` |

```python
MIN_GAP, GEAR_GAP, COARSE = 0.2, (0.08, 0.5), 0.4
ALLOWED_CONTACT = {("pin", "frame"): "press fit"}     # pairs allowed to touch or overlap, with the reason
PAIR_GAP = {("pin", "shaft"): 0.1}            # smallest gap for a pair where MIN_GAP does not fit (a pin in its bore)
GEARS = [("shaft", "idler")]                  # meshing pairs: too small a gap binds, too large skips
GEAR_MOTION = [(a, 0) for a in range(0, 31)]  # optional: meshing pairs over these steps only (one tooth pitch, finer)
KEEP_OUT = {"gear-faces": {"part": "shaft", "mesh": m, "except": ["frame"], "why": "0.8 mm axial"}}
                                              # m in the part's own frame, moves with it; "except": parts allowed in
```

## Held: does every part stay where it belongs?

| Check | Asks | Spec fields |
|---|---|---|
| retention | every loose part pushed 26 ways and tilted: something stops it within its play | `RETAIN` |
| seats | each part sits fully home on its seat | `SEATS` |
| seat | fixed parts touch, they do not interpenetrate (printed, they rock) | `SEAT` |

```python
RETAIN = {"shaft": {"spin": [1, 0, 0], "slide": None, "play": 1.0, "tilt": 10},   # its free axes; what it may rattle
          "body": {"by": ["base"],            # only these parts count as holding it
                   "with": {"screw": "its thread in the part's pilot"}}}   # a fastener that moves with the part: a
                                              # thread is not a shape a mesh can hold; its head holds the pair
SEATS = {"gear": {"on": "frame", "dir": [0, 0, -1], "why": "big gear in its pocket"}}   # tol: 0.2 mm (one layer)
SEAT = [{"pair": ("body", "base"), "allow": [((x0, y0, z0), (x1, y1, z1))], "max": 0.05}]
                                              # allow: designed interference (snap hooks)
```

A part's gear partners do not count as holding it: they would turn and let it out.

## Goes together: can hands build it, line it up and work it?

| Check | Asks | Spec fields |
|---|---|---|
| assembly | each part goes in along its direction or path past the parts before it | `ASSEMBLY` |
| access | the finger or tool for each fastener reaches it when it goes in | `ACCESS`, `tool()` |
| operate | what a person works once all is closed is reached from outside | `OPERATE`, `tool()` |
| marks | every gear and phased part has its alignment mark | `MARKS` |

```python
ASSEMBLY = [("frame", None),                  # order, and the direction each part comes in from
            ("shaft", [0, 0, 1]),
            ("body", [[0, 0, -30], [0, 4, 0]]),   # a PATH: lowered 30 mm, then slid 4 mm along +Y into place
            (("motor", "pinion"), [0, 0, 1]),     # several parts moved as one body
            (("pinion",), [0, 0, 1], {"bench": ["motor", "jig"], "except": {"shaft": "press fit"}, "note": "..."}),
                                              # done on the bench, against its parts only; places nothing in the machine
            ("lid", [0, 0, 1], {"path": [{"move": [0, 0, 0.7]},
                                         {"rot": [-1, 0, 0], "deg": 6, "about": [0, 36.6, 21]},
                                         {"move": [0, 0, 20]}]})]
                                              # with ROTATIONS: the moves from the SEATED pose outward, in order; an
                                              # axis is given in the seated pose and travels with the part
ACCESS = [{"at": "pin", "tool": tool("finger", [0, 0, 6], [1, 0, 0]), "why": "push the pin in by hand"}]
                                              # at: the ASSEMBLY entry it serves (a part, or a step's tuple); the tool
                                              # from the fastener's outer end outwards; "except": what it may touch
OPERATE = [{"at": "switch", "tool": tool("finger", [0, 60, 5], [0, 1, 0]), "why": "thumb on the lever"}]
                                              # the tool from the part outwards, or a list (nail and fingertip); one
                                              # entry per end of a lever's travel; "except": what is opened first (a
                                              # lid); "tool": None and "why": nobody works it (a limit switch)
MARKS = {"shaft": "dot on the tooth that meets the idler's dot", "idler": "dot between two teeth"}
```

Hardware left out of `ASSEMBLY` is a FAIL: a pin nobody can push in is not a design. A part named as one a person works
(switch, button, knob, usb, jack) with no `OPERATE` entry WARNs. More on paths: [cad.md](cad.md#assembly-steps).

## Fits: does every joint keep its measured clearance?

| Check | Asks | Spec fields |
|---|---|---|
| joints | every joint keeps at least its measured fit at every step | `JOINTS` |

```python
JOINTS = {("cap", "frame"): {"fit": fits.WINDOW, "where": (center, size), "why": "cap in its opening"},
          ("pin", "shaft"): {"fit": fits.STEEL}}
```

`fit`: a `fits.Fit` (or anything with `.side`); an `assumed` one WARNs, a negative one is an interference (the parts must
overlap there). `where`: an optional box in the ground frame where the gap is measured, when the pair also touches
elsewhere (a cap resting on its frame); `"moves": True` boxes the region with the first part instead.

## Right shape: is the shape the one that was designed?

| Check | Asks | Spec fields |
|---|---|---|
| keep-in | parts stay inside a reference envelope, with bounded exceptions | `KEEP_IN` |
| features | designed features survived the fuse | `FEATURES` |
| closed | windows that must be shut are shut | `CLOSED` |
| openings | every through-opening of a shell has a function; LEDs are seen | `OPENINGS`, `LED_VISIBLE` |

```python
KEEP_IN = {"shell": {"mesh": shell, "inset": 2.0, "z": (None, 72.5), "parts": ["module"],
                     "allow": {"keel": {"box": ((x0, y0, z0), (x1, y1, z1)), "min_z": 42.7, "why": "..."},
                               "end": {"box": ..., "inset": 0.0, "why": "inside the shell, not its inner face"}},
                     "bodies": {"nut-1": mesh}, "why": "inside the shell's inner surface"}}
                                              # mesh: closed, ground frame; parts at MOTION[0], left out: every part that
                                              # does not move; allow: boxes, first match wins, bounded by min_z, max_z
                                              # or inset (WARN with none); bodies: extra meshes held to the same
FEATURES = {"body": [{"name": "snap rib 1", "box": [(x0, y0, z0), (x1, y1, z1)]}]}   # STL frame: >= 95 % material
CLOSED = [{"part": "body", "dir": [0, 1, 0], "window": (x0, x1, z0, z1), "max_depth": 4.2, "max_step": 2.0,
           "why": "mouth closed"}]            # window: the two axes across `dir`, in order; max_step: for a skin that
                                              # curves away deeper than a hole's edge
OPENINGS = {"parts": ["body", "base"], "known": [{"name": "leg window 0", "centre": (x, y, z), "radius": 12.0,
                                                  "function": "..."}]}
LED_VISIBLE = [{"part": "leds", "before": ["body"], "from": [x, y, z], "dir": [0, 1, 0], "why": "..."}]
```

## Strong: does it survive hands and the motor?

| Check | Asks | Spec fields |
|---|---|---|
| sections | no plane through a declared neck thinner than its minimum | `SECTION_MIN` |
| strength | snaps, gear teeth, hand loads on sections and FEA of junctions hold | `STRENGTH`, `SECTION_MIN` |

```python
SECTION_MIN = [{"part": "leg", "origin": [x, y, z], "axis": [ux, uy, uz], "s0": 3.0, "s1": 9.0, "min": 15.0,
                "why": "neck: no plane through it thinner than this (mm2)"}]    # planes normal to axis through
                                              # origin + s * axis, s0..s1, in the part's own STL frame
STRENGTH = {"snaps": [...], "gears": {...}, "hand": True, "orient": {...}, "fea": [...]}
```

What it computes: [cad.md](cad.md#strength-rh-strength); `rh strength <spec>` runs it alone.

## Works: does it do its job in simulation?

| Check | Asks | Spec fields |
|---|---|---|
| walk | the robot walks on a table in MuJoCo | `WALK` |
| scenarios | parts held by contact only sit, and stay put under the loads of use | `SIM` |

Both, their fields and their limits: [simulation.md](simulation.md); alone, `rh walk` and `rh sim`. Too coarse a contact
is «not evaluated» (WARN), a coupon's question.

## Two classes of tolerance

- **Fits**: pairs where a part moves, gears, `JOINTS`, `PAIR_GAP` pairs, retention, seats and assembly paths are
  checked to their fit (`cad/fits.py`, 0.05–0.1 mm: a print showed 0.1 makes a part jam or go loose).
- **The rest** is checked to `COARSE` (0.4 mm, the nozzle's line): a gap between two fixed parts with no fit declared
  that is under `MIN_GAP` but not an overlap, or an envelope missed by that much, is a WARN, not a FAIL. An overlap
  between fixed parts is still a FAIL.

## Runs

| Run | When | What it skips |
|---|---|---|
| `--smoke [--only parts]` | after every small fix: seconds | motion sweep, assembly, access, print (always `PARTIAL`) |
| `--quick [--only parts]` | a moving part changed | wall thickness, FEA, walk, scenarios; retention at the first step only (`PARTIAL`) |
| full (`--out … --render …`) | once, at the end; in CI on every push | nothing |

The order while working: `--smoke --only <parts>` after each edit (≤ 10 s); `VERIFY_STEP=30 … --quick --only
<parts>` once when a moving part changed (≈ 30 s); before the full run, one `--smoke` with no `--only` (≈ 30 s: it
catches parts outside the `--only` that a shared number moved). The full run happens **once**; a FAIL there is fixed
with quick checks of the touched parts and the full run repeats once more at most. Report its time. Only the full run
proves retention over the turn, and it samples 3 poses: a play that peaks between them needs a probe at every pose. A
FAIL is fixed in the design, never by loosening the spec; a check that does not apply is explained in the spec and the
output.

`--render DIR` writes `assembly.png`, `assembly-steps.png` (one panel per step, the tool in red) and `section-N.png`:
look at them ([cad-rules](cad-rules.md) §4). Results are cached in `.cad_verify_cache.pkl` next to the spec, by the
contents of the parts: after a change to one part, only what involves it costs time again. A behaviour scenario is reused
only when nothing it could depend on changed (every part, the project's CAD code, `SIM`, `WALK`, the simulator); the report
says «reused» and when it ran. `--no-cache` ignores the cache: the run before a print uses it (`rh rounds ready` asks).
`--per-pose` checks every pair at every step instead of a moving part's swept envelope (slower, same verdict).

## Gotchas

- With more than one job, retention and print run in a forked second process. A spec must not start a mesh-boolean
  engine at import (e.g. `trimesh.boolean.union`): its threads hang the fork. Build hardware as one solid
  (`trimesh.creation.revolve`, `rod()`), or run with `--jobs 1`.
- An STL out of date with its `build.py` or a shared module fails the run before any check: rebuild first. Contents
  decide through the export's stamp (`out/<part>.sources.json`); an STL exported without one, by dates.
- `RETAIN` `play` must exceed the joint's free gap along a diagonal (a 0.5 mm window lets a block move 0.71 mm
  diagonally): set it to what the part may rattle, not to the fit.
