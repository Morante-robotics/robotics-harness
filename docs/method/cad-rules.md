# CAD design rules

Shared by `cad-designer`, `cad-fixer` and `design-reviewer`. Read the section a decision needs
(`uv run rh rules cad-rules --section 3.1`), not the whole page. `rh verify` checks what a program can (fits via
`JOINTS`, `MARKS`, support on the part, retention, assembly, access, `KEEP_IN`); the rest is the designer's
judgement, and the `design-reviewer` looks for it after them. Every rule here came from a print or a design that
failed; new ones arrive through the `harness-lesson` skill.

## 3. Design rules

### 3.1 Fits

- **Two tolerance classes.** Fits (moving parts, gears, joints, retention, seats, snaps, bought parts) keep `fits.py`
  values to 0.05–0.1 mm. Everything else works to 0.4 mm (the nozzle): a `coarse` WARN, never iterated or asked
  about. Overlap of fixed parts is still a FAIL.
- Fasteners: M2 self-tapping or snaps first, M3 where it solves a problem. Support ≤ 20–30 % per part, none on
  functional faces. Screwdriver access that blocks a solution goes to the coordinator before the solution is dropped.
- Every clearance comes from `fits.py` (`fits.TURN`, `fits.bore(d, fit)`, `fit.side`…); never type one in
  `build.py`, never go below a measured value to make it snug. A joint that fits no entry: add it as `assumed` with
  the reason and prove it on a coupon (`rh rules cad --section Coupons`).
- It applies to every face pair, both sides; when two fits locate one part, both hold at once at its worst position.
- +0.2 mm (or a 0.4 mm chamfer) on fits at the first layers; 0.5–1 mm × 45° lead-ins on every hole, slot and opening.

### 3.2 Strength

- Features that take force are sized: walls and plates ≥ `fits.WALL_MIN` 2.0 where loaded (1.2 mm drive plates have
  broken at support removal; 0.8 only where nothing pushes), pegs and posts ≥ Ø4 or a steel pin, tongues and
  tabs ≥ 2 mm, a fillet or chamfer at the root.
- Load along the layers; upright pegs and clips break across them (use a steel pin instead).
- Snaps: y = ε·L²/(1.5·t), ε ≤ 2 %, numbers stated; in a prototype prefer screw, pin or slide-and-lock. The 2 % is a
  floor, not a proof: every snap goes in the spec's `STRENGTH["snaps"]` with the coupon of its kind (a slit tube at
  1.1 % never went on).
- The spec declares what takes force (check 20, `rh strength`): every neck and junction a hand pushes as a
  `SECTION_MIN` plane, every snap, the gear train, and an `STRENGTH["fea"]` entry for a junction no formula fits.
- Features from a decorative or scanned mesh are not joints: replace them with a designed one.

### 3.3 Every part is held

One ground part. Every other part has a joint-table row and a `RETAIN` entry saying what stops it in each of 6
directions; resting is not held. Open-top slots need a keeper; shafts need axial stops. A gear never holds its partner.

### 3.4 Assembly and service

The sequence drives the geometry: every pin, screw and nut has a straight approach from outside when it goes in,
with room for finger or tool, to see and to hold. Pin holes go through (pushed out later). Small parts that must stay
put need a pocket or trap. It comes apart without breaking. If no order works: split a part, add a cover, move the
fastener, turn the joint.
`ASSEMBLY` follows real hands: sub-assemblies, bench steps, and every jig and gauge as a part. Parts that live inside
a shell are checked against its inside (`KEEP_IN`) in every spec, with bounded exceptions.

### 3.5 Seats and pockets

Check every part at full depth: clearance on every side including the bottom, relief for the pocket's rounded
corners. Seats print without support inside. Locate against designed faces, not a deep pocket's bottom.

### 3.6 Printable, removable support, no useless cavities

- Orientation decided while designing: bores and gears with the axis vertical, layers across the load, a flat face down.
- Overhangs ≤ 45°, bridges ≤ ~10 mm, horizontal holes as teardrops or flat-roofed, chamfers on downward faces.
- Every support reachable with pliers from outside; none in closed recesses, deep narrow pockets or under bridges in
  a cavity (open it, split there, or fill it). Every cavity has a reason in the plan; leftovers from a reference shell
  or an earlier version go.
- No support on functional faces (bores, shafts, teeth, seats, sliding faces); flag any that cannot avoid it.
- Self-tapping M3 in PLA fails: captive nuts or through holes and nuts.
- General FDM rules from text-to-cad's printing reference (github.com/earthtojake/text-to-cad, MIT), where ours said
  nothing; our measured numbers above win where both speak:
  - No knife edges: a chamfer or draft that meets a face under 45° thins to nothing; blunt its tip to the wall
    minimum (0.8 mm). Two surfaces meeting at a glancing angle leave a feather: blend them or cut it back.
  - A skin lying in the layer plane (a floor, a lid, a flexure) is at least two layers: 0.4 mm at 0.2 mm layers
    (under one layer it is not printed at all).
  - A horizontal round hole up to ~10 mm prints without support; wider, a teardrop or turn the part so it is vertical.
  - Raised text and marks ≥ 1 mm high, sunk ones ≥ 0.4 mm deep, strokes ≥ 0.8 mm wide (§3.8).
  - The part fits the bed (`harness.toml` `[printer] bed`) lying its best way; the largest flat face down unless a rule above says
    otherwise.

### 3.7 Gears

- Check every meshing pair at its real angle (ratio × input + phase) over a full turn, gap inside the backlash band.
- Backlash +0.1–0.2 mm centre distance or thinned teeth; zero binds. ≥ 12 teeth without shift, module ≥ 1, print flat.
- Spinning face next to a still printed face: ≥ 0.8 mm axial at the worst position; locate covers positively, check
  with `KEEP_OUT`.
- With fixed shaft phases, every idler meshes with all neighbours at once. Smooth steel pins as axles, not screws.

### 3.8 Marks and labels

Alignment marks (0.4–0.6 mm, on a face printed without support) on every part whose angle or position matters:
gear teeth and partners, cranks, phases. Labels (L/R, FRONT, arrow, step number) where a part could go in wrong.
Carry over every earlier mark. Declare them in `MARKS`; set `"phased": True` where the angle matters.

## 4. Look at the renders

`rh verify` passes on numbers; the pictures catch what numbers do not. After the last change to a design, run
`rh verify` with `--render <design>/images/verify` (≈ 15 s more; it works with `--smoke`) and `Read` every PNG it
wrote: `assembly.png` (each view), `assembly-steps.png` panel by panel, every `section-N.png`. Check:

- **Nothing floating:** every part touches what holds it; no part hangs apart from the assembly.
- **No part through another** except the designed contacts (`ALLOWED_CONTACT`).
- **Cuts the right way:** every hole, pocket, slot and chamfer on the intended face and in the intended direction,
  not mirrored or inverted, and through where it should go through.
- **It is what was asked:** shape, size and placement match the brief (and the round's `improvement` list).

Anything wrong is a FAIL to fix in the design before returning, never «checks passed». Name in the return what the
pictures showed, in one line.
