# Simulation

**Maturity: 🟡 one mechanism class.** The harness simulates what its first project needed; each new kind of robot
adds its model and its gate here.

## What exists: the crank walker

A crank walker is one motor driving a gear train, cranks on that train, and legs whose pin rides on a crank while
the leg slides through a pivot on the body. `rh mjcf` builds its MuJoCo model from the verify spec's `WALK` block;
`rh walk` (check 21 of `rh verify`, full runs only) lets it walk a few seconds on a table.

| WALK key | What |
|---|---|
| `cranks` | `{part: {"centre": (y, z), "axis": [-1, 0, 0]}}`: a hinge each |
| `gears` | `{part: {"centre", "ratio", "with"}}`: hinges tied to the first crank by the real tooth ratio (one degree of freedom) |
| `legs` | `{part: {"pivot", "pin", "crank", "pose0"}}`: gimbal at the pivot, slide along the leg, pin held on the crank pin |
| `motor` | `{"part", "stall", "free_rpm", "rotor", "gearbox"}`: a geared DC motor as its torque-speed line; `"volt"` (optional) its supply voltage, for the viewer's slider |
| `mass` | bought parts' grams with their source |
| `sliced` | the sliced plates: printed parts weigh what the slicer lays down |
| `forward`, `scale`, `friction`, `train_efficiency`, `reference_stride`, `name` | the walk's direction, scale, table friction, the printed train's efficiency, a reference stride to compare with, the model's name |

It FAILS when the robot does not walk forward, tips over, asks the motor for more than its stall torque, or two parts
touch at a crank angle between the sweep's poses; it WARNS under a torque margin of 1.5, for feet that slip and for
parts touching the table besides the feet. Inputs are computed (the slicer's grams, datasheets, literature friction)
and marked «estimated» until the real robot is weighed and its motor measured. Frame: mm, Z up, forward along `-Y`
(set `WALK["forward"]` otherwise).

Worked example: [spider-bot-replica](https://github.com/Morante-robotics/spider-bot-replica) (`cad/robot/verify.py`
`WALK`, `sim/`), the project this gate was built for. The harness has no crank-walker example of its own yet: the
walk gate's tests live in that repo (see [roadmap](../roadmap.md)).

## Seeing it: `rh viewer`

`rh viewer cad/robot/verify.py` writes a web page that runs the same MuJoCo model in the browser (MuJoCo's official
WebAssembly build, the Python pin's version): the robot walks, can be pushed with the mouse or a finger, slowed down,
run on another floor (wood, the model's friction; glass and carpet, estimated) or motor voltage, and stopped at any of
the 24 crank poses. Every part is its real STL; the FAIL rows of the design's `rh verify` report, and its fit
warnings (checks 2 and 9), are numbered markers that follow their part as it walks.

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
5. **Docs**: a section here, a row in [checks.md](checks.md) and the roadmap.

Locomotion, ROS 2 and physical AI follow the same pattern as their own domains (`src/robotics_harness/<domain>/`,
`docs/method/<domain>.md`): see the [roadmap](../roadmap.md).
