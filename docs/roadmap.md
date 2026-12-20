# Roadmap

What the harness covers today, by domain, and what comes next. ✅ used by a project and solid · 🟡 used by one
project, narrow · ⬜ not started.

| Domain | State | What exists | Next |
|---|---|---|---|
| CAD in code (build123d) | ✅ | design template, rounds with a blind judge, mesh-to-CAD conversion, build helpers, time budget | a second project's designs |
| Verification | ✅ | `rh verify`: 22 checks (fits, motion, retention, assembly, access, printability, walk, behaviour scenarios…) | checks from new lessons |
| Strength | ✅ | snaps calibrated on coupons, Lewis gear teeth, hand loads, linear FEA | material other than PLA calibrated |
| Printing | 🟡 | Bambu Studio plates, support report, plate rules | OrcaSlicer / PrusaSlicer; other materials |
| Documentation | ✅ | workshop kits and assembly manual (English), build-log style, figures house style | a kit in another language, when a project needs one |
| Simulation | 🟡 | MuJoCo model, walk gate, live browser viewer and optional calibration on the real robot, for crank walkers; behaviour scenarios for any parts held by contact (check 22), instead of coupons for what is not print-dependent | a crank-walker example and its tests in this repo; servo-driven legs; snaps that flex in the scenarios (today rigid, their hold from `SNAP_CAL`) |
| Locomotion | ⬜ | — | gaits for servo legs, stability margins, a gate per gait |
| Electronics | ⬜ | bought parts in `cad/cots/`, wiring figure per project | wiring diagram from a spec, power budget, BOM from `cots` |
| ROS 2 | ⬜ | — | URDF/SDF export from the verify spec, `ros2_control`, Gazebo |
| Physical AI | ⬜ | — | sim-to-real from the MuJoCo model, policy training and evaluation gates |

Each domain enters when a project needs it ([improving.md](improving.md) «A new domain»).

## Ideas from DeepMind's robotics plugins

[google-deepmind/robotics-antigravity-plugin](https://github.com/google-deepmind/robotics-antigravity-plugin)
(Apache-2.0) was studied against the harness (2026-12). Its staged hardware checks and the calibrated simulation of
their physics-verified robots became the harness's test stages and optional calibration (`step-coordinator` step
14, `WALK["measured"]`). The rest waits for the project that needs it; each line names where it comes from.

| Domain | When it enters, take from them |
|---|---|
| Electronics | an electrical contract per bought part in `cad/cots/` (voltage per variant, stall current × motors against the board's limit, logic level, back-feed protection) and a power budget; «do not power» stops: a photo of every actuator's label, V+–GND continuity, servos centred before their horns are screwed, first power in the air with five minutes of temperature (`hardware-skill-codesign` §6) |
| Servo safety | speed caps, park before torque off, thermal holds (`physical_robot_safety` rule) |
| Locomotion | a servo-leg MJCF with a range-of-motion sweep at every joint limit; the simulation's joint loads into `rh strength` (contact loads of the behaviour scenarios already reach `SECTION_MIN`); gaits compared on the same scenarios (paired random seeds); light system identification of the servos (`sysid-excitation`) |
| Physical AI | RL in MuJoCo Playground / reaf-sim, with their task checks (`mujoco-playground-rl`) |

Studied and left out until a real failure asks for them:
- the walk under spread inputs (glass and carpet friction, +15 % mass, a low battery, a 3 mm step), after
  `sim2real-gauntlet`'s tiers. Mind their trap: change friction on the floor **and** the robot's geoms (as
  `rh viewer` does), or set the floor's `priority="1"`, or MuJoCo keeps the larger and glass is never tried;
- a drop-in alternative for every bought part (their «≥ 2 alternatives with the same footprint»);
- a blind witness of a failed test's video (their `iteration` skill: a fresh agent sees only the frames);
- fragile features (clips, snaps, pins) as small separate prints, to reprint 15 g instead of a body.

Not for this harness: the manipulation tooling (controller gauntlet, (geometry, skill) co-evolution, asset bundles,
`mujoco-audit`'s object scenarios), MuJoCo Studio's sidecar, Blender authoring and the arm bring-ups.

## Next releases

- Projects built before the harness move to it at their next step close (their own copies of agents and tools retire).
- A minimal crank-walker example so the walk gate's tests run here.
- `rh plate` behind a slicer interface (Bambu Studio today).
