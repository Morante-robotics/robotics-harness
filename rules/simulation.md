# Simulation

**Maturity: 🟡 one mechanism class, any part held by contact.** The harness simulates what its first project needed:
the crank walker's walk (check «walk») and behaviour scenarios for any parts (check «scenarios»); each new kind of robot adds its
model and its gate here. **Simulation before coupons**: what a scenario can show is not printed to find out.

## What exists: the crank walker

A crank walker is one motor driving a gear train, cranks on that train, and legs whose pin rides on a crank while
the leg slides through a pivot on the body. `rh mjcf` builds its MuJoCo model from the verify spec's `WALK` block;
`rh walk` (check «walk» of `rh verify`, full runs only) lets it walk a few seconds on a table.

| WALK key | What |
|---|---|
| `cranks` | `{part: {"centre": (y, z), "axis": [-1, 0, 0]}}`: a hinge each |
| `gears` | `{part: {"centre", "ratio", "with"}}`: hinges tied to the first crank by the real tooth ratio (one degree of freedom) |
| `legs` | `{part: {"pivot", "pin", "crank", "pose0"}}`: gimbal at the pivot, slide along the leg, pin held on the crank pin |
| `motor` | `{"part", "stall", "free_rpm", "rotor", "gearbox"}`: a geared DC motor as its torque-speed line; `"volt"` (optional) its supply voltage, for the viewer's slider |
| `mass` | bought parts' grams with their source |
| `sliced` | the sliced plates: printed parts weigh what the slicer lays down |
| `measured` | optional, after the robot is built: `{key: (value, source)}` read on it ([Calibrating](#calibrating-optional)) |
| `forward`, `scale`, `friction`, `train_efficiency`, `reference_stride`, `name` | the walk's direction, scale, table friction, the printed train's efficiency, a reference stride to compare with, the model's name |

It FAILS when the robot does not walk forward, tips over, asks the motor for more than its stall torque, or two parts
touch at a crank angle between the sweep's poses; it WARNS under a torque margin of 1.5, for feet that slip and for
parts touching the table besides the feet. Inputs are computed (the slicer's grams, datasheets, literature friction)
and marked «estimated» until the real robot is weighed and its motor measured. Frame: mm, Z up, forward along `-Y`
(set `WALK["forward"]` otherwise).

Worked example: [spider-bot-replica](https://github.com/Morante-robotics/spider-bot-replica) (`cad/robot/verify.py`
`WALK`, `sim/`), the project this gate was built for. The harness has no crank-walker example of its own yet: the
walk gate's tests live in that repo.

## Behaviour scenarios: `rh sim` (check «scenarios»)

The walk holds its mechanism with ideal joints: it answers whether the robot walks, not whether each part stays where
the design puts it. A **behaviour scenario** takes that assumption away: its free parts are bodies held only by their
contacts with the parts around them, and it loads them as use does. It answers the questions coupons were printed for
(does it sit, does it stay put when pushed, turned over or shaken, does it come off, does the leg spin), so a coupon
is left for what depends on the print itself ([cad.md «Coupons»](cad.md#coupons): `why_print`).

```python
SIM = {"scenarios": [
    {"name": "upside down and shaken", "why": "the cap holds the block in",
     "free": ["block"], "ground": ["frame", "cap", "screw"],   # ground: default every part near a free one
     "gravity": [0, 0, 1],                                     # its direction in the robot frame: upside down
     "push": [{"part": "block", "N": [2, 0, 0], "at": [0, 0, 5]}],
     "shake": {"axis": [1, 0, 0], "hz": 10, "mm": 2.0},        # the ground shaken (a walk, a bag, a table knock)
     "seconds": 0.8, "limit": {"move_mm": 1.2, "turn_deg": 10}},
    {"name": "legs guided", "why": "the guide holds each leg's line through its pivot",
     "walk": {"release": ["leg-0", "leg-1"], "guides": {"leg-0": ["post-0"], "leg-1": ["post-1"]},  # or one list
              "pin_mm": 3, "in_air": False,                    # in the air: test stage 2, «off the table»
              "pin_tilt": {"leg-0": {"axis": [1, 0, 0], "deg": 11}}},  # a leg that tilts on its pin: see below
     "seconds": 3.0, "limit": {"turn_deg": 10}}],
 "refine": 3}
```

| Kind | What it does | FAIL when |
|---|---|---|
| hold (`free`) | gravity alone for 0.3 s (where the part comes to rest is its seat), then the push (ramped in) and the shaking | a free part settles away from its designed place past the limit («it does not sit»), moves or turns past it under the load, or ends over 5 mm away («comes off») |
| walk (`walk`) | the WALK model with these legs released from their ideal gimbal: each keeps only a hinge on its crank pin and contact with its guides; the motor runs | a leg's line leaves its pivot by more than `turn_deg`, tilts on its pin past `pin_tilt`, or the crank stops (the guide jams it) |

**A leg that tilts on its pin.** A released leg turns about its crank pin like a hinge. When its line leaves the
crank's plane during the turn, the print lets it tilt in a wider or conical bore, and a hinge jams a walk that turns in
the hand. `pin_tilt` gives that leg a ball: `deg` is the free tilt **measured on the parts** (turn the pin in its bore
until it touches), from the bore's `axis` (robot frame, at the leg's `pose0`). Tilting past it FAILS. Prove such a
scenario with a trap: the guide clearly too fat must stop the crank.

**How close the contact is.** MuJoCo collides convex hulls. A scenario does not decompose whole parts: it cuts each
part down to the **patch** where its neighbour meets it (the neighbour's box, padded by the allowed movement; for a
released leg, its guide seen from the leg over a whole crank turn, from the walk's own kinematics), decomposes only
that patch (`mjcf.hulls`: one hull, or CoACD) and lets each patch touch only the patch it faces. Every patch is then
measured: points on its hulls, and how far they stand out of the real surface. Over `tol_mm` (default half of
`move_mm`, else 0.2 mm) the patch is decomposed finer (`mjcf.REFINE`, then cut into 6 mm cells decomposed one by
one: up to `refine` levels, 3 by default, cached in `out/mjcf/hulls`); still over it, the scenario is **not evaluated** (WARN) and its question goes to a coupon
(`why_print: not_evaluated`). It never passes or fails a design on a model that cannot represent it.

**Designed interference.** A pair the spec declares in `ALLOWED_CONTACT` that overlaps at the design pose (a
self-tapping thread in its pilot, a press fit) is fastened where it was designed, a stiff weld, instead of touching:
rigid contact would turn its overlap into a preload that is no load and shove the part about. The report names each
fastened pair; how well the thread or the fit grips is its coupon's question (`why_print` thread or fit).

**Accepted by the owner.** A part past its limit that the owner decides to live with (to judge it on the real robot,
say) goes in the scenario's `"accepted": {part: "who, when, why"}`: its line WARNs with that reason instead of
failing, so it does not block the print and stays in every report. The reason is required.

**Masses** come from `SIM["mass"]` (`{part: (grams, source)}`), else the walk's (the sliced plates, datasheets), else
the part's volume in the project's material (steel for a bought part). **Strength under use**: the largest contact
force at each pair is kept in `out/scenarios.json`; where it presses a part harder than check «strength»'s assembly hand, the
part's `SECTION_MIN` planes are checked again at that force.

Worked example: `examples/boxed-block` (the block upside down and shaken). Tests: `tests/test_scenarios.py` (a block
in a cup and on a bare plate, upside down with and without its lid, a pin in a ring too coarse to judge and then
refined, a released leg with and without its guide).

## Tests in stages on the real robot

After assembly (pipeline step 14) the kit, or the manual's «First run», carries the tests in stages, each with what
to look at and its «stop if»; a stop goes back with photos and measurements. Stages that do not apply are skipped
(no power in the robot: no stage 2; a coupon has its own test steps).

1. **Unpowered**: every part goes in as the kit says; the mechanism turns by hand through a whole cycle (a gear
   train only before its geared motor goes in). Stop if anything binds or must be forced.
2. **First power, off the table** (legs or wheels in the air): it turns the walking way, nothing scrapes, the motor
   and the battery are not warm after a minute. Stop if it turns backwards, stalls, smells or heats.
3. **First walk** on the table, filmed. Stop if it tips, a part comes off or it does not go forward.
4. **Calibrating, optional**, after the first walk: offered once, in one line, with its cost (weigh the robot, time
   50 cm, count crank turns in the video: about 10 min). A no is written in the entry and not asked again in the
   step; the simulation stays «estimated». A yes: below.

## Calibrating (optional)

DeepMind's robots calibrate the simulation on the hardware. Here it is optional and comes once, after the first walk
(`step-coordinator`, pipeline step 14): before printing every input is computed and nothing is asked of the owner;
after it, about ten minutes of measuring is offered, and may be declined (the simulation then stays «estimated»).

| `WALK["measured"]` key | Read how | What it does |
|---|---|---|
| `mass_g` | the assembled robot on a kitchen scale | every computed mass is scaled so the robot weighs this; the computed total is kept for the comparison |
| `friction` | optional: the tilt at which a foot starts to slide (tan of the angle) | replaces the literature value in the model |
| `speed_mm_s` | the time to walk 50 cm on the table the model assumes | compared with the simulated speed |
| `stride_mm_per_turn` | crank turns counted in the video over a measured distance | compared with the simulated stride |

```python
WALK["measured"] = {"mass_g": (312, "kitchen scale, 2026-12-22"),
                    "speed_mm_s": (8.5, "50 cm in 59 s on the desk, video 2026-12-22")}
```

Each reading also gets its row in `measurements.csv`. `rh walk <spec> --compare` prints the model next to the robot
and exits 1 when a value is more than 25 % off (`walk.TOL`); check «walk» WARNs the same. A gap is a lesson for
step-close: which estimate was wrong (the slicer's grams, the motor's datasheet, the friction, the train's
efficiency), and whether it is this robot's number or a rule any project wants.

## Seeing it: `rh viewer`

`rh viewer cad/robot/verify.py` writes a web page that runs the same MuJoCo model in the browser (MuJoCo's official
WebAssembly build, the Python pin's version): the robot walks, can be pushed with the mouse or a finger, slowed down,
run on another floor (wood, the model's friction; glass and carpet, estimated) or motor voltage, and stopped at any of
the 24 crank poses. Every part is its real STL; the FAIL rows of the design's `rh verify` report, and its fit
warnings (checks «motion» and «joints»), are numbered markers that follow their part as it walks.

Nothing in the page belongs to one robot: the parts' names are `LABELS["en"]`, their colours `PRINT_COLOUR`, the
shells «See inside» hides are the printed parts of `OPENINGS["parts"]`, the moving parts are `WALK`'s, the voltage is
`WALK["motor"]["volt"]` (else a percentage of the rated one), the title `[project] name`. The page needs http
(`python3 -m http.server --directory <out>`); the template's CI builds it on every push to main and `viewer.yml`
serves it on GitHub Pages with the kits. `rh viewer --smoke` checks in node that the browser's engine walks the robot
as Python's MuJoCo does, and that the crank table's poses hold the model's constraints.

## How a new mechanism joins

The simulation domain grows with the projects. For a new mechanism (servo legs, wheels, an arm):

1. **Model**: a module `src/robotics_harness/sim/<mechanism>.py` that builds the MJCF (or URDF/SDF for ROS) from a
   spec block (`SERVO_LEGS`, `WHEELS`…), from the same STLs and sliced masses the CAD checks use. Never a second
   copy of the geometry.
2. **Gate**: a check function `check(spec, meshes, rep)` that answers one product question («does it walk», «does
   the arm reach», «does it stay up»), FAIL / WARN thresholds stated, inputs marked computed or measured; wire it
   into `cad/verify.py` as the next check number, full runs only.
3. **Command**: `rh <name>` in `cli.py` to run it alone.
4. **Example and tests**: a small example under `examples/` and tests that fail on a real failure.
5. **Docs**: a section here and a row in [checks.md](checks.md).

Locomotion, ROS 2 and physical AI follow the same pattern as their own domains (`src/robotics_harness/<domain>/`,
`rules/<domain>.md`).
