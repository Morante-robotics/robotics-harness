"""Generic checks for a 3D-printed mechanism before it is printed.

A design is described by a *spec*: a Python file next to the design that tells this tool which parts exist, where each
one is at every step of the motion, and what is allowed. The tool then runs eight checks and writes one report:

  1. integrity    every printed part is one closed, consistently oriented solid with positive volume, fits the bed,
                  and has no walls thinner than MIN_WALL (sampled by casting rays inwards)
  2. motion       every pair of parts, at every motion step: no overlap (unless the pair is declared), and no gap
                  smaller than MIN_GAP. Meshing gears are checked too, never skipped: their gap is the backlash
  3. gears        declared gear pairs must keep a gap inside GEAR_GAP at every step: too small binds, too large skips
  4. retention    every part that is not fixed is pushed 3 mm in 26 directions and tilted ±10° about 3 axes: if
                  nothing stops it within its allowed play, it can fall or lift out (a crankshaft in an open slot).
                  Its gear partners do not count as holding it: they would turn and let it out
  5. assembly     each part in ASSEMBLY can be moved in along its direction past the parts placed before it
                  (its gear partners are ignored: they can be turned to let it in). A step may move a tuple of
                  parts as one body (a sub-assembly), or be done on the bench against its own bench parts only
  6. print        overhang area per printed part in its print orientation (information for supports)
  7. keep-out     optional zones carried by a part (e.g. a spinning gear's faces thickened by the axial clearance it
                  needs, plus its float): no other part may enter them at any step, except the parts listed
  8. access       for each pin, screw or snap in ASSEMBLY, the finger or tool that pushes or turns it (a cylinder
                  from tool(), from the fastener out along its approach line) must reach it past every part placed
                  before it. Hardware left out of ASSEMBLY is a failure: a pin nobody can push in is not a design
  9. joints       every joint in JOINTS keeps at least its measured fit (cad/fits.py) on every side,
                  at every motion step, measured inside the joint's own region when the parts also touch elsewhere
 10. marks        every gear (GEARS) and every part flagged "phased" has an alignment mark declared in MARKS
  (6. print also reports overhangs whose support would stand on the part itself, in a pocket or under a bridge:
      support nobody can reach, or, with «On build plate only», an overhang printed over air; and pegs or posts
      printed upright thinner than Ø4, which break along the layers)
 11. seats        every part in SEATS sits fully home on its seat: pushed further along its direction, it is
                  stopped at once
 12. keep-in      every part listed in a KEEP_IN envelope stays inside a reference mesh inset by a wall (a
                  shell's inner surface) within a z range: its surface is sampled and every sample must be at
                  least `inset` inside the mesh. Named exceptions are boxes where samples may be outside, each with
                  its reason and an optional bound (min_z): a keel allowed under the shell, but never below min_z
 13. minimums     on the MINIMUMS parts, what a 0.4 nozzle prints: every gear's module read
                  from its mesh ≥ module, walls (ray thickness outside teeth and marks) ≥ wall, every mark cutter cut
                  from its part with each body ≥ mark long
 14. closed       every window in CLOSED is shut: rays cast along its direction over the window (0.5 mm grid, the part
                  at rest) must all hit the part, and the first hit must lie within max_depth of the part's outermost
                  hit in that window (a window shut at its front can hide an empty panel)
 15. features     every box in FEATURES (a snap rib, a finger: a designed feature fused into a part, in its STL frame) is at
                  least 95 % part material, else FAIL (a feature dropped by the fuse leaves the part valid)
 19. bed chamfer every BED_CHAMFER part (default: every printed part in GEARS), in its PRINT_ORIENT, has its bed
                  face's edges chamfered `size` (0.4, cad/dfm.bed_chamfer): the section 0.05 over the bed lies
                  >= size - 0.15 inside the section at size + 0.05 (holes too), else FAIL (the
                  first-layer flare on every bed-side gear face and journal jammed the train until sanded).
                  Runs in --smoke (checks 16-18 are described in their functions)
 21. walk         a spec with WALK walks a few seconds on a table in MuJoCo (`sim/walk.py`, model `sim/mjcf.py`):
                  FAIL if it does not walk forward, tips over, asks more than the motor's stall torque, or two parts
                  touch at a crank angle between the sweep's poses; WARN below 1.5 torque margin, for slipping feet and
                  for parts touching the table besides the feet. Inputs estimated until the robot is weighed and its
                  motor measured. Skipped by --quick and --smoke
 22. scenarios    a spec with SIM: each behaviour scenario in MuJoCo with its free parts held by contact only
                  (`sim/scenarios.py`): FAIL if a part does not sit, moves or turns past its limit, comes off, or a
                  released leg leaves its pivot; WARN «not evaluated» where the contact model is too coarse (that
                  question goes to a coupon). Skipped by --quick and --smoke
 23. operate      whatever a person works once the machine is closed (switch, button, charging port), in OPERATE: with
                  every part in place its finger or tool hits nothing, ends within 2 mm of it and comes from outside.
                  A part named as one (switch, button, knob, usb, jack) with no entry WARNs. Runs in --smoke

Two classes of tolerance:
  * fits: pairs where a part moves (over MOTION), GEARS, JOINTS, PAIR_GAP pairs, retention, seats, assembly paths:
    checked to their fit as before (cad/fits.py, 0.05-0.1 mm: a print showed 0.1 makes a part jam or go loose)
  * the rest is checked to COARSE (default 0.4 mm, the nozzle's line width): a gap between two fixed parts with no
    fit declared that is under MIN_GAP but not an overlap, and a keep-in envelope or bound missed by at most COARSE,
    are a WARN («coarse»), not a FAIL. An overlap between fixed parts is still a FAIL: they would not go together.
  Declaring a fixed pair in PAIR_GAP or JOINTS moves it to the fits class.

Spec file (all names optional except PARTS and poses):

    PARTS = {"frame": {"stl": "frame.stl", "fixed": True},
             "shaft": {"stl": "shaft.stl"},
             "pin":   {"mesh": rod(3.0, 12, [0, 0, 0], [1, 0, 0]), "hardware": True}}
    MOTION = [0, 30, 60, ...]                 # values passed to poses(); default [0]
    def poses(t): return {"shaft": 4x4 matrix, ...}   # parts left out stay where their STL puts them
    ALLOWED_CONTACT = {("pin", "frame"): "press fit"}  # pairs allowed to touch or overlap, with the reason
    GEARS = [("shaft", "idler")]              # meshing pairs
    RETAIN = {"shaft": {"spin": [1, 0, 0], "slide": None, "play": 1.0}}   # free rotation axis, free slide axis
                                              # "with": {"screw": "its thread in the part's pilot"}: the fastener moves with
                                              # the part (a thread is not a shape the mesh can hold); its head holds the pair
    ASSEMBLY = [("frame", None), ("shaft", [0, 0, 1])]   # order, and the direction each part comes in from
                                              # or a PATH: ("body", [[0, 0, -30], [0, 4, 0]]) = lowered 30 mm, then
                                              # slid 4 mm along +Y into place (moves in mm, in the order it goes in)
                                              # a way on with ROTATIONS: opts "path" = the moves from the SEATED pose
                                              # outward, in order: {"move": [dx, dy, dz]} a world translation, or
                                              # {"rot": [ax, ay, az], "deg": d, "about": [x, y, z]} a turn about an axis
                                              # given in the seated pose that travels with the part (so a lift first,
                                              # then a tilt about the seated pivot, tilts about the lifted pivot).
                                              # Swept in samples of <= 0.5 mm of travel at the part's farthest point;
                                              # fails on any new overlap, reports the smallest gap and where:
                                              # ("body", [0, 0, 1], {"path": [{"move": [0, 0, 0.7]},
                                              #   {"rot": [-1, 0, 0], "deg": 6, "about": [0, 36.6, 21]},
                                              #   {"move": [0, 1.4, 0]}, {"move": [0, 0, 20]}]})
                                              # a step may move parts as one body: (("motor", "pinion"), d); and
                                              # take opts: (("pinion",), d, {"bench": ["motor", "jig"],
                                              # "except": {"shaft": "press fit"}, "note": "..."}): done on the bench,
                                              # checked against the bench parts only, places nothing in the machine
                                              # PARTS[...]["bench"] = True: a jig used on the bench, not in the
                                              # machine (only assembly, integrity, print and pictures see it)
    PRINT_ORIENT = {"shaft": 4x4}             # how each part lies on the bed (default: as in its STL)
    SECTIONS = [([0, 0, 0], [1, 0, 0])]       # cut planes (point, normal) for the pictures
    SECTION_MIN = [{"part": "leg", "origin": [x, y, z], "axis": [ux, uy, uz], "s0": 3.0, "s1": 9.0, "min": 15.0,
                    "why": "neck: no plane through it thinner than this (mm2)"}]
                                              # planes normal to axis through origin + s * axis, s0..s1 (0.25 steps), in the
                                              # part's own STL frame: the section's piece nearest the axis must be >= min mm2
    PAIR_GAP = {("pin", "shaft"): 0.1}       # smallest gap for a pair, where MIN_GAP does not fit (a pin in its bore)
    KEEP_OUT = {"gear-faces": {"part": "shaft", "mesh": m, "except": ["frame"], "why": "0.8 mm axial"}}
                                              # m in the part's own frame, moves with it; "except": parts allowed in
    ACCESS = [{"at": "pin", "tool": tool("finger", [0, 0, 6], [1, 0, 0]), "why": "push the pin in by hand"}]
                                              # at: the ASSEMBLY entry it serves (a part, or a step's tuple); tool
                                              # from the fastener's outer end
                                              # outwards; "except": parts the tool may touch (the fastener itself)
    OPERATE = [{"at": "switch", "tool": tool("finger", [0, 60, 5], [0, 1, 0]), "why": "thumb on the lever"}]
                                              # worked by hand with everything closed (check 23): tool from the part
                                              # outwards, or a list (nail and fingertip); one entry per end of a
                                              # lever's travel; "except": what is opened first (a lid);
                                              # "tool": None and "why": nobody works it (a limit switch)
    JOINTS = {("cap", "frame"): {"fit": fits.WINDOW, "where": (center, size), "why": "cap in its opening"},
              ("pin", "shaft"): {"fit": fits.STEEL}}
                                              # fit: a fits.Fit (or anything with .side); where: optional box in the
                                              # ground frame where the gap is measured (when the pair touches;
                                              # a negative fit is an interference: the parts must overlap there
                                              # elsewhere, e.g. a cap resting on its frame); "moves": True to box
                                              # the region with the first part instead
    MARKS = {"shaft": "dot on the tooth that meets the idler's dot", "idler": "dot between two teeth"}
    SEATS = {"gear": {"on": "frame", "dir": [0, 0, -1], "why": "big gear in its pocket"}}   # tol: 0.2 mm default (one layer)
    GEAR_MOTION = [(a, 0) for a in range(0, 31)]   # optional: meshing pairs checked over these steps only (one
                                              # tooth pitch, finer) instead of MOTION; every other pair over MOTION
    KEEP_IN = {"shell": {"mesh": shell, "inset": 2.0, "z": (None, 72.5), "parts": ["module"],
                         "allow": {"keel": {"box": ((x0, y0, z0), (x1, y1, z1)), "min_z": 42.7, "why": "..."},
                                   "end": {"box": ..., "inset": 0.0, "why": "inside the shell, not its inner face"}},
                         "bodies": {"nut-1": mesh}, "why": "inside the shell's inner surface"}}
                                              # mesh: closed reference mesh (ground frame); parts placed at MOTION[0]
                                              # (WARN if a listed part moves); parts left out: every part that does
                                              # not move over MOTION; bodies: extra meshes (not parts), the same;
                                              # an allowance takes min_z, max_z or inset (WARN with none of them);
                                              # allow: boxes (first match wins), skipped or checked at their own inset;
                                              # samples: surface points per part (default 20000)
    MIN_GAP, GEAR_GAP, MIN_WALL, BED = 0.2, (0.08, 0.5), 0.8, (256, 256, 256)
    COARSE = 0.4                              # mm: tolerance of the coarse class (see «Two classes» above)
    MINIMUMS = {"parts": ["shaft", "idler"], "module": 1.0, "wall": 2.0, "mark": 3.0, "wall_frac": 0.01,
                "except": [{"part": "idler", "box": ((x0, y0, z0), (x1, y1, z1)), "why": "snap finger: flexes"}]}
    CLOSED = [{"part": "body", "dir": [0, 1, 0], "window": (x0, x1, z0, z1), "max_depth": 4.2, "max_step": 2.0,
               "why": "mouth closed"}]              # max_step optional: for a skin that curves away deeper than any hole's edge
                                              # window: the two axes across `dir`, in order (x, z for dir y; x, y for
                                              # dir z; y, z for dir x), each as (min, max)
    SEAT = [{"pair": ("body", "base"), "allow": [((x0, y0, z0), (x1, y1, z1))], "max": 0.05}]   # fixed parts touch, they do not
                                              # interpenetrate (printed they rock); allow: designed interference (snap hooks)
    RETAIN = {"body": {"by": ["base"], ...}}  # by: only these parts count as holding it (check 4)
    OPENINGS = {"parts": ["body", "base"], "known": [{"name": "leg window 0", "centre": (x, y, z), "radius": 12.0,
                                              "function": "..."}]}      # every through-opening of the shells declared (check 17)
    LED_VISIBLE = [{"part": "leds", "before": ["body"], "from": [x, y, z], "dir": [0, 1, 0], "why": "..."}]
    NOZZLE = {"min": 0.4, "area": 5.0}        # no connected region over `area` mm² thinner than `min` (check 18; the
                                              # MINIMUMS["except"] boxes are skipped)
    GEAR_GEOM = [{"part": "shaft", "origin": [0, 0, 0], "axis": [1, 0, 0], "width": 3.0, "teeth": 12}]
                                              # origin: on the gear's axis at its mid-face, the part's STL frame
    MARK_GEOM = {"shaft": "out/shaft-marks.stl", "idler": None}   # the engraving's cutter (mesh or STL path), or
                                              # None: no mark feature (MARKS says why, e.g. «any tooth»)
    STRENGTH = {"snaps": [...], "gears": {...}, "hand": True, "fea": [...]}   # check 20: see `cad/strength.py` check()
    WALK = {"cranks": {...}, "gears": {...}, "legs": {...}, "motor": {...}, ...}  # check 21: `sim/mjcf.py`
    SIM = {"scenarios": [{"name", "free" | "walk", "gravity", "push", "shake", "limit"}, ...]}  # check 22

Usage:
    rh verify path/to/spec.py [--out check-result.txt] [--render images/check] [--quick]
                                [--only part1,part2] [--per-pose] [--full]

Only a summary is printed (verdict, every FAIL, a count per check, the 10 closest gaps); the full report goes to
--out, or to .verify-last.txt next to the spec. --full prints it all. Read the summary, grep the file for one part.

GROUPS = {name: [parts]} in a spec names one interface's parts, for --only <name> (check one interface, not
the whole robot).
--smoke checks the rest pose only, without the motion sweep, assembly, access and print checks: seconds, after
every small fix (always PARTIAL).
--quick skips the wall thickness, the FEA (check 20), the walk (check 21) and the scenarios (check 22), and checks
retention at the first motion step only: use it while iterating (PARTIAL).
--only checks only what involves these parts (pairs with them, their retention, joints, marks): after a change to
one part, run with --only that part, and the full check once at the end.
Pairs whose relative position repeats (static parts, parts moving together) are computed once and reused, and the
results are kept between runs in .cad_verify_cache.pkl next to the spec (--no-cache to ignore it): after a change
to one part, only the pairs with that part cost time again.
Swept envelopes (the default): a part that does not move over MOTION against one that does (the shell against each
leg, fork and crankshaft) is one gap query against the moving part's swept envelope (its mesh at all its poses in
one mesh, built once per run and shared by every still part), not one overlap and one gap per step. Only a pair
whose envelope comes closer than every gap the report prints or checks (1 mm, MIN_GAP, PAIR_GAP) is scanned step by
step, so the report names its worst step exactly as before: gaps only when the envelope proves the pair never
overlaps, overlaps too when it touches. Declared contacts (ALLOWED_CONTACT) between a still and a moving part are
not computed at all (nothing about them is reported). GEARS pairs and pairs where both parts move are always
scanned step by step. The envelope results are cached like the pairs (by both parts' hashes and all the poses),
and so is how each pair ended: after a fix to the shell, a pair that came closer last time goes straight to the
step-by-step scan it needs (the envelope would only add a query), and the scan records whether it still is.
--per-pose turns the envelopes off: every pair at every step, as before. Either way each part becomes a manifold
once per run, not once per step.

--render writes assembly.png (3 views), assembly-steps.png (one panel per ASSEMBLY step: the parts already in place
in grey, the incoming part lifted out along its direction, the access tools in red) and section-N.png.

Exit code 0 when every check passes, 1 otherwise. Needs numpy, trimesh, manifold3d, rtree, matplotlib.
"""
import os

# macOS Accelerate runs BLAS on GCD threads, which do not survive os.fork(): the forked child (CHILD_SECTIONS)
# dies with SIGSEGV in dispatch_apply on its first matrix product. Single-threaded BLAS keeps GCD out; set
# before numpy loads.
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

from manifold3d import Manifold, Mesh  # noqa: E402

from . import settings  # noqa: E402
from .base import (  # noqa: E402
    COARSE,
    EPS_VOL,
    Report,
    TOOLS,
    _BASE,
    base_manifold,
    box_span,
    boxes_near,
    coarse_pair,
    directions,
    involves,
    mbox,
    mesh_hash,
    move,
    name_dir,
    overlap,
    pair_key,
    placed,
    poses_at,
    rel_key,
    rod,
    rot,
    static_parts,
    steps,
    to_manifold,
    tool,
    wall_thickness,
)
from .motion import (  # noqa: E402
    DISK,
    HASH,
    NEW,
    _ENV,
    _W,
    _worker_init,
    _worker_scan,
    check_keep_out,
    check_motion,
    check_retention,
    close_at,
    envelope,
    load_cache,
    pair_wanted,
    pose_key,
    save_cache,
    scan_pairs,
    scan_pairs_parallel,
    scan_radius,
    sweep_pairs,
)
from .assembly import (  # noqa: E402
    access_step,
    before_step,
    check_access,
    check_assembly,
    check_operate,
    gear_partners,
    move_words,
    path_poses,
    step_label,
    sweep_path,
    sweep_poses,
    worked_by_hand,
)
from .printing import (  # noqa: E402
    BED_CHAMFER_SHARE,
    BED_CHAMFER_SIZE,
    BED_CHAMFER_TOL,
    BED_CHAMFER_Z,
    _section_poly,
    _sphere_dirs,
    bed_inset,
    check_bed_chamfer,
    check_nozzle,
    check_openings,
    check_print,
    upright_slender,
)
from .features import (  # noqa: E402
    _mark_mesh,
    check_closed,
    check_features,
    check_integrity,
    check_joints,
    check_keep_in,
    check_marks,
    check_min_sections,
    check_minimums,
    check_scenarios,
    check_seat_fit,
    check_seats,
    check_strength,
    check_walk,
    gear_reading,
    signed_distance,
)
from .run import (  # noqa: E402
    CHILD_SECTIONS,
    load_meshes,
    load_spec,
    main,
    render,
    run_checks,
    shared,
    stale,
)

__all__ = ["Manifold", "Mesh", "settings", "COARSE", "EPS_VOL", "Report", "TOOLS", "_BASE", "base_manifold", "box_span", "boxes_near", "coarse_pair", "directions", "involves", "mbox", "mesh_hash", "move", "name_dir", "overlap", "pair_key", "placed", "poses_at", "rel_key", "rod", "rot", "static_parts", "steps", "to_manifold", "tool", "wall_thickness", "DISK", "HASH", "NEW", "_ENV", "_W", "_worker_init", "_worker_scan", "check_keep_out", "check_motion", "check_retention", "close_at", "envelope", "load_cache", "pair_wanted", "pose_key", "save_cache", "scan_pairs", "scan_pairs_parallel", "scan_radius", "sweep_pairs", "access_step", "before_step", "check_access", "check_assembly", "check_operate", "gear_partners", "move_words", "path_poses", "step_label", "sweep_path", "sweep_poses", "worked_by_hand", "BED_CHAMFER_SHARE", "BED_CHAMFER_SIZE", "BED_CHAMFER_TOL", "BED_CHAMFER_Z", "_section_poly", "_sphere_dirs", "bed_inset", "check_bed_chamfer", "check_nozzle", "check_openings", "check_print", "upright_slender", "_mark_mesh", "check_closed", "check_features", "check_integrity", "check_joints", "check_keep_in", "check_marks", "check_min_sections", "check_minimums", "check_scenarios", "check_seat_fit", "check_seats", "check_strength", "check_walk", "gear_reading", "signed_distance", "CHILD_SECTIONS", "load_meshes", "load_spec", "main", "render", "run_checks", "shared", "stale"]
