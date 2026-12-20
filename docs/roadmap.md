# Roadmap

What the harness covers today, by domain, and what comes next. ✅ used by a project and solid · 🟡 used by one
project, narrow · ⬜ not started.

| Domain | State | What exists | Next |
|---|---|---|---|
| CAD in code (build123d) | ✅ | design template, rounds with a blind judge, mesh-to-CAD conversion, build helpers, time budget | a second project's designs |
| Verification | ✅ | `rh verify`: 21 checks (fits, motion, retention, assembly, access, printability…) | checks from new lessons |
| Strength | ✅ | snaps calibrated on coupons, Lewis gear teeth, hand loads, linear FEA | material other than PLA calibrated |
| Printing | 🟡 | Bambu Studio plates, support report, plate rules | OrcaSlicer / PrusaSlicer; other materials |
| Documentation | ✅ | workshop kits and assembly manual (English), build-log style, figures house style | a kit in another language, when a project needs one |
| Simulation | 🟡 | MuJoCo model, walk gate and live browser viewer for crank walkers | a crank-walker example and its tests in this repo; servo-driven legs |
| Locomotion | ⬜ | — | gaits for servo legs, stability margins, a gate per gait |
| Electronics | ⬜ | bought parts in `cad/cots/`, wiring figure per project | wiring diagram from a spec, power budget, BOM from `cots` |
| ROS 2 | ⬜ | — | URDF/SDF export from the verify spec, `ros2_control`, Gazebo |
| Physical AI | ⬜ | — | sim-to-real from the MuJoCo model, policy training and evaluation gates |

Each domain enters when a project needs it ([improving.md](improving.md) «A new domain»).

## Next releases

- Projects built before the harness move to it at their next step close (their own copies of agents and tools retire).
- A minimal crank-walker example so the walk gate's tests run here.
- `rh plate` behind a slicer interface (Bambu Studio today).
