#!/usr/bin/env python3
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
                  carcass shell's inner surface) within a z range: its surface is sampled and every sample must be at
                  least `inset` inside the mesh. Named exceptions are boxes where samples may be outside, each with
                  its reason and an optional bound (min_z): a keel allowed under the shell, but never below min_z
                  (base v2 chassis, 2026-11-14: 17 % of the module was outside the carcass and nothing said so)
 13. minimums     on the MINIMUMS parts, what a 0.4 nozzle prints (a first print batch, 2026-11-24): every gear's module read
                  from its mesh ≥ module, walls (ray thickness outside teeth and marks) ≥ wall, every mark cutter cut
                  from its part with each body ≥ mark long
 14. closed       every window in CLOSED is shut: rays cast along its direction over the window (0.5 mm grid, the part
                  at rest) must all hit the part, and the first hit must lie within max_depth of the part's outermost
                  hit in that window (2026-11-24: the mouth closed at the front; a panel came out empty and
                  nothing said so)
 15. features     every box in FEATURES (a snap rib, a finger: a designed feature fused into a part, in its STL frame) is at
                  least 95 % part material, else FAIL (a feature dropped by the fuse leaves the part valid)
 19. bed chamfer every BED_CHAMFER part (default: every printed part in GEARS), in its PRINT_ORIENT, has its bed
                  face's edges chamfered `size` (0.4, cad/dfm.bed_chamfer): the section 0.05 over the bed lies
                  >= size - 0.15 inside the section at size + 0.05 (holes too), else FAIL (a first print batch, a first print batch:
                  the first-layer flare on every bed-side gear face and journal jammed the train until sanded).
                  Runs in --smoke (checks 16-18 are described in their functions)
 21. walk         a spec with WALK walks a few seconds on a table in MuJoCo (`sim/walk.py`, model `sim/mjcf.py`):
                  FAIL if it does not walk forward, tips over, asks more than the motor's stall torque, or two parts
                  touch at a crank angle between the sweep's poses; WARN below 1.5 torque margin, for slipping feet and
                  for parts touching the table besides the feet. Inputs estimated until the robot is weighed and its
                  motor measured. Skipped by --quick and --smoke (2026-12-18)
 22. scenarios    a spec with SIM: each behaviour scenario in MuJoCo with its free parts held by contact only
                  (`sim/scenarios.py`): FAIL if a part does not sit, moves or turns past its limit, comes off, or a
                  released leg leaves its pivot; WARN «not evaluated» where the contact model is too coarse (that
                  question goes to a coupon). Skipped by --quick and --smoke (2026-12-20: coupons c14, c15 and g5 tested
                  behaviour a simulation shows)

Two classes of tolerance (2026-11-23):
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
    KEEP_IN = {"shell": {"mesh": carcass, "inset": 2.0, "z": (None, 72.5), "parts": ["module"],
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
import argparse
import hashlib
import importlib.util
import itertools
import json
import os
import re
import sys
import time

# macOS Accelerate runs BLAS on GCD threads, which do not survive os.fork(): the forked child (CHILD_SECTIONS) dies
# with SIGSEGV in dispatch_apply on its first matrix product. Single-threaded BLAS keeps GCD out; set before numpy loads.
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

EPS_VOL = 1e-3          # mm³: anything below is numerical noise
COARSE = 0.4            # mm: the nozzle's line width; the default tolerance of the coarse class (spec.COARSE)


def coarse_pair(spec, k, static):
    """A pair in the coarse class: both parts fixed over MOTION, and no fit declared for it (GEARS, JOINTS,
    PAIR_GAP). Its gap below MIN_GAP is a WARN, not a FAIL; an overlap stays a FAIL."""
    declared = {pair_key(*p) for p in getattr(spec, "GEARS", [])} | \
        {pair_key(*p) for p in getattr(spec, "JOINTS", {})} | {pair_key(*p) for p in getattr(spec, "PAIR_GAP", {})}
    return k not in declared and all(n in static for n in k)


# ---------------------------------------------------------------- helpers for spec files

def rod(d, length, p0, axis, n=32):
    """Cylinder for a screw, pin or shaft (steel hardware), from p0 along axis."""
    axis = np.asarray(axis, float) / np.linalg.norm(axis)
    m = trimesh.creation.cylinder(radius=d / 2, height=length, sections=n)
    m.apply_translation([0, 0, length / 2])
    m.apply_transform(trimesh.geometry.align_vectors([0, 0, 1], axis))
    m.apply_translation(p0)
    return m


# Hands and tools the owner has (diameter, reach in mm), for ACCESS. A finger needs room for the fingertip and the
# knuckle behind it; the screwdriver is its shaft only (the handle is beyond the reach).
TOOLS = {"finger": (16.0, 40.0), "screwdriver": (6.0, 100.0), "pliers": (10.0, 60.0), "hex-key": (4.0, 50.0)}


def tool(kind, p0, axis, d=None, reach=None):
    """Room a finger or tool needs: a cylinder from p0 (the fastener's outer end) outwards along axis."""
    d0, r0 = TOOLS[kind]
    return rod(d or d0, reach or r0, p0, axis)


def rot(axis, deg, about=(0, 0, 0)):
    return trimesh.transformations.rotation_matrix(np.radians(deg), axis, about)


def move(v):
    return trimesh.transformations.translation_matrix(v)


# ---------------------------------------------------------------- geometry

def to_manifold(m):
    return Manifold(Mesh(vert_properties=np.asarray(m.vertices, np.float32),
                         tri_verts=np.asarray(m.faces, np.uint32)))


def overlap(a, b):
    return (a ^ b).volume()


def boxes_near(b1, b2, d):
    return np.all(b1[0] <= b2[1] + d) and np.all(b2[0] <= b1[1] + d)


def mbox(m):
    b = m.bounding_box()
    return np.array([b[:3], b[3:]])


def box_span(b_moving, b_fixed, d, pad=0.5):
    """Range of s for which box b_moving moved by d·s touches box b_fixed (padded); (inf, -inf) if never."""
    lo, hi = -np.inf, np.inf
    for i in range(3):
        a0, a1 = b_moving[0][i], b_moving[1][i]
        c0, c1 = b_fixed[0][i] - pad, b_fixed[1][i] + pad
        if abs(d[i]) < 1e-12:
            if a1 < c0 or a0 > c1:
                return np.inf, -np.inf
            continue
        s0, s1 = (c0 - a1) / d[i], (c1 - a0) / d[i]
        lo, hi = max(lo, min(s0, s1)), min(hi, max(s0, s1))
    return (lo, hi) if lo <= hi else (np.inf, -np.inf)


def directions():
    v = [np.array(d, float) for d in itertools.product((-1, 0, 1), repeat=3) if any(d)]
    return [d / np.linalg.norm(d) for d in v]


def name_dir(d):
    return "".join(f"{'+' if c > 0 else '-'}{a}" for c, a in zip(d, "XYZ") if abs(c) > 1e-9)


# ---------------------------------------------------------------- the checks

class Report:
    def __init__(self):
        self.lines, self.fails, self.warns, self.partial = [], 0, 0, False

    def head(self, s):
        self.lines += ["", f"== {s}"]

    def ok(self, s):
        self.lines.append(f"  ok    {s}")

    def info(self, s):
        self.lines.append(f"        {s}")

    def warn(self, s):
        self.warns += 1
        self.lines.append(f"  WARN  {s}")

    def fail(self, s):
        self.fails += 1
        self.lines.append(f"  FAIL  {s}")

    def text(self):
        verdict = ("PASS" if not self.fails else "FAIL") if not self.partial else \
            ("PARTIAL PASS" if not self.fails else "PARTIAL FAIL")
        return "\n".join([f"cad_verify: {verdict} ({self.fails} failures, {self.warns} warnings)"] + self.lines) + "\n"

    def to_dict(self):
        """The report as data, for `cad/rounds.py`: the verdict, and per check its ok / WARN / FAIL counts and lines."""
        checks, sec = {}, None
        for ln in self.lines:
            if ln.startswith("== "):
                sec = checks.setdefault(re.sub(r"^\d+\s+", "", re.split(r"[:(]", ln[3:])[0].strip()).split()[0],  # plan key
                                        {"ok": 0, "warn": 0, "fail": 0, "fails": [], "warns": []})
            elif sec is not None:
                if ln.startswith("  ok "):
                    sec["ok"] += 1
                elif ln.startswith("  WARN"):
                    sec["warn"] += 1
                    sec["warns"].append(ln.strip()[6:])
                elif ln.startswith("  FAIL"):
                    sec["fail"] += 1
                    sec["fails"].append(ln.strip()[6:])
        verdict = self.text().splitlines()[0].split(": ", 1)[1].split(" (")[0]
        return {"verdict": verdict, "partial": self.partial, "fails": self.fails, "warns": self.warns,
                "checks": checks, "fail_lines": [ln.strip()[6:] for ln in self.lines if ln.startswith("  FAIL")],
                "warn_lines": [ln.strip()[6:] for ln in self.lines if ln.startswith("  WARN")]}

    def summary(self, full_path, n_gaps=5, width=300):
        """What is printed on screen (the full report goes to a file): the verdict, every FAIL, a count per check,
        the closest gaps. Kept short so an agent reading it does not spend its context on hundreds of ok lines."""
        out = self.text().splitlines()[:1]
        out += [ln for ln in self.lines if ln.startswith("PARTIAL CHECK")]
        counts, sec = [], None
        for ln in self.lines:
            if ln.startswith("== "):
                sec = [re.split(r"[:(]", ln[3:])[0].strip(), 0, 0, 0]
                counts.append(sec)
            elif sec is not None:
                for i, tag in ((1, "  ok "), (2, "  WARN"), (3, "  FAIL")):
                    if ln.startswith(tag):
                        sec[i] += 1
        out.append("checks: " + "; ".join(f"{s} {o} ok" + (f", {w} warn" if w else "") + (f", {f} FAIL" if f else "")
                                          for s, o, w, f in counts))
        fails = [ln for ln in self.lines if ln.startswith("  FAIL")]
        if fails:
            out += ["failures:"] + [ln if len(ln) <= width else ln[:width] + " …" for ln in fails]
        gaps = []
        for ln in self.lines:
            m = re.search(r"gap (-?[\d.]+) mm", ln)
            if m:
                gaps.append((float(m.group(1)), ln.strip()))
        if gaps:
            out += [f"closest gaps ({min(n_gaps, len(gaps))} of {len(gaps)}):"]
            out += [f"  {ln[:width]}" for _, ln in sorted(gaps)[:n_gaps]]
        out.append(f"full report ({len(self.lines)} lines, {self.warns} warnings): {full_path}  "
                   f"(grep it for one part; --full prints it all)")
        return "\n".join(out) + "\n"


def wall_thickness(mesh, n=3000):
    """Local thickness at n surface samples: distance along the inward normal to the opposite surface."""
    pts, fi = trimesh.sample.sample_surface_even(mesh, n, seed=1)   # seeded: the same part gives the same answer on every run
    nrm = mesh.face_normals[fi]
    origins = pts - nrm * 1e-3
    locs, idx, _ = mesh.ray.intersects_location(origins, -nrm, multiple_hits=False)
    t = np.full(len(pts), np.inf)
    t[idx] = np.linalg.norm(locs - origins[idx], axis=1)
    return pts, t


def check_integrity(spec, meshes, rep, quick, only=None):
    rep.head("1 integrity (printed parts)")
    bed = np.array(getattr(spec, "BED", (256, 256, 256)))
    min_wall = getattr(spec, "MIN_WALL", 0.8)
    orient = getattr(spec, "PRINT_ORIENT", {})
    for name, p in spec.PARTS.items():
        if p.get("hardware") or not involves(only, name):
            continue
        m = meshes[name]
        bad = []
        if not m.is_watertight:
            bad.append("not watertight")
        if not m.is_winding_consistent:
            bad.append("inconsistent winding")
        if m.volume <= 0:
            bad.append(f"volume {m.volume:.1f} mm³ (inside out?)")
        bodies = len(m.split(only_watertight=False))
        if bodies != p.get("bodies", 1):
            bad.append(f"{bodies} separate bodies (expected {p.get('bodies', 1)})")
        degen = int((m.area_faces < 1e-9).sum())
        if degen and not m.is_watertight:
            bad.append(f"{degen} zero-area faces")
        elif degen:   # a sliver on a closed mesh: the slicer drops it (2026-11-23: lax on non-critical)
            rep.warn(f"{name}: {degen} zero-area faces on a watertight mesh (harmless for slicing)")
        o = m.copy()
        if name in orient:
            o.apply_transform(orient[name])
        size = o.extents
        if np.any(np.sort(size)[::-1] > np.sort(bed)[::-1]):
            bad.append(f"does not fit the bed: {size.round(1)} mm")
        if bad:
            rep.fail(f"{name}: " + "; ".join(bad))
            continue
        msg = f"{name}: closed solid, {m.volume:.0f} mm³, {' × '.join(f'{s:.1f}' for s in size)} mm"
        if quick:
            rep.ok(msg)
            continue
        pts, t = wall_thickness(m)
        thin = t < min_wall
        frac = thin.mean()
        if frac > 0.005:
            where = pts[thin][:3].round(1).tolist()
            rep.warn(f"{msg}; {frac:.1%} of the surface is thinner than {min_wall} mm "
                     f"(thinnest {t.min():.2f} mm, e.g. at {where})")
        else:
            rep.ok(f"{msg}; walls ≥ {min_wall} mm")


_BASE = {}      # id(mesh) -> (mesh, its manifold): each mesh becomes a manifold once per run, not once a step


def base_manifold(m):
    hit = _BASE.get(id(m))
    if hit is None or hit[0] is not m:
        hit = _BASE[id(m)] = (m, to_manifold(m))
    return hit[1]


def placed(spec, meshes, t, bench=False, names=None):
    """Every part as a manifold at motion step t (only those in `names`, if given). Bench parts (PARTS[...]["bench"]:
    a jig or gauge used on the bench, not in the machine) only with bench=True: the motion, retention, keep-out, joint
    and access checks never see them."""
    pose = spec.poses(t) if hasattr(spec, "poses") else {}
    out = {}
    for name in spec.PARTS:
        if (spec.PARTS[name].get("bench") and not bench) or (names is not None and name not in names):
            continue
        M = pose.get(name, np.eye(4))
        out[name] = base_manifold(meshes[name]).transform(np.asarray(M, float)[:3, :])
    return out


def pair_key(a, b):
    return frozenset((a, b))


def poses_at(spec, t):
    pose = spec.poses(t) if hasattr(spec, "poses") else {}
    return {n: np.asarray(pose.get(n, np.eye(4)), float) for n in spec.PARTS}


def rel_key(Ma, Mb):
    """Position of b relative to a, rounded: the same key means the same overlap and gap."""
    return (np.round(np.linalg.solve(Ma, Mb)[:3, :], 5) + 0.0).tobytes()     # + 0.0 turns -0.0 into 0.0


def involves(only, *names):
    return only is None or any(n in only for n in names)


def mesh_hash(m):
    """Fingerprint of a mesh's geometry: same hash, same shape (for the cache between runs)."""
    h = hashlib.md5(np.ascontiguousarray(m.vertices, dtype=np.float64).tobytes())
    h.update(np.ascontiguousarray(m.faces, dtype=np.int64).tobytes())
    return h.hexdigest()[:16]


# Results of pair computations kept between runs, next to the spec (.cad_verify_cache.pkl, not committed): a pair is
# recomputed only when one of its two meshes or their relative position changes, so after editing one part only the
# pairs with that part cost time
DISK, NEW, HASH = {}, {}, {}


def load_cache(spec_path, meshes):
    import pickle
    DISK.clear(), NEW.clear(), HASH.clear(), _ENV.clear()
    HASH.update({n: mesh_hash(m) for n, m in meshes.items()})
    f = os.path.join(os.path.dirname(os.path.abspath(spec_path)), ".cad_verify_cache.pkl")
    try:
        with open(f, "rb") as fh:
            DISK.update(pickle.load(fh))
    except (OSError, EOFError, pickle.UnpicklingError):
        pass
    return f


def save_cache(f):
    import pickle
    if not NEW:
        return
    DISK.update(NEW)
    if len(DISK) > 200000:                      # keep the file small: drop the oldest half
        for k in list(DISK)[:len(DISK) // 2]:
            del DISK[k]
    with open(f, "wb") as fh:
        pickle.dump(DISK, fh)


def scan_radius(spec, gmax):
    """How far the gap search looks: gaps beyond 1 mm (or the largest gap a pair needs) are neither reported nor
    checked, and a shorter search is much faster (a gap past it reads as the search length)."""
    return max([1.0, getattr(spec, "MIN_GAP", 0.2), gmax] + list(getattr(spec, "PAIR_GAP", {}).values())) + 0.05


def pair_wanted(spec, a, b, only, which, gears):
    g_pair = pair_key(a, b) in gears
    return involves(only, a, b) and not ((which == "gears" and not g_pair) or (which == "others" and g_pair))


def scan_pairs(spec, meshes, steps, only, gmax, which="all", skip=frozenset(), disjoint=frozenset()):
    """Overlap volume and gap of every pair of parts that come near each other, at each step:
    [(t, a, b, overlap, gap)]. A pair whose relative position repeats is computed once (and, through the disk cache,
    once across runs). which: "all", "gears" (only GEARS pairs) or "others" (every pair but GEARS). skip: pairs
    (pair_key) already settled by their swept envelope; disjoint: pairs whose envelope proved they never overlap
    (their overlap is 0 at every step: only the gap is computed)."""
    cache, hits, rows = {}, 0, []
    gears = {pair_key(*k) for k in getattr(spec, "GEARS", [])}
    radius = scan_radius(spec, gmax)
    names = [n for n in spec.PARTS if not spec.PARTS[n].get("bench")]
    todo = [(a, b) for a, b in itertools.combinations(names, 2)
            if pair_key(a, b) not in skip and pair_wanted(spec, a, b, only, which, gears)]
    need = {n for ab in todo for n in ab}
    for t in steps:
        ms = placed(spec, meshes, t, names=need)
        P = poses_at(spec, t)
        bx = {n: mbox(m) for n, m in ms.items()}
        for a, b in todo:
            if not boxes_near(bx[a], bx[b], max(1.0, gmax)):
                continue
            rk = rel_key(P[a], P[b])
            ck = (a, b, rk)
            dk = (HASH.get(a), HASH.get(b), rk, round(radius, 3))
            if ck in cache:
                v, g = cache[ck]
                hits += 1
            elif dk[0] and dk in DISK:
                v, g = cache[ck] = DISK[dk]
                hits += 1
            else:
                v = 0.0 if pair_key(a, b) in disjoint else overlap(ms[a], ms[b])
                g = 0.0 if v > EPS_VOL else ms[a].min_gap(ms[b], radius)
                cache[ck] = (v, g)
                if dk[0]:
                    NEW[dk] = (v, g)
            rows.append((t, a, b, v, g))
    return rows, len(cache), hits


# ---------------------------------------------------------------- swept envelopes
# A part that does not move over the motion, against a part that does: instead of one overlap and one gap per step,
# one gap query against the moving part's swept envelope (all its poses in one mesh). Only a pair that comes closer
# than every gap the report prints or checks, or overlaps, is scanned pose by pose, so the report names its worst
# step exactly as before.

SWEEP = True            # main() sets it False with --per-pose
_ENV = {}               # envelopes built in this run: key -> Manifold


def pose_key(M):
    return (np.round(np.asarray(M, float)[:3, :], 5) + 0.0).tobytes()


def envelope(name, mesh, poses):
    """The swept envelope of a part: its mesh at each of `poses` (4×4), concatenated into one mesh (overlapping
    copies, not a union: a gap query only needs the surfaces, and a union of 36 poses takes minutes). Built once per
    run and shared by every still part it is checked against; the query results are kept on disk (DISK) by both
    parts' hashes and the poses, so the envelope itself is not stored (it is ~6 MB a part and faster to rebuild)."""
    key = (HASH.get(name) or mesh_hash(mesh), b"".join(pose_key(P) for P in poses))
    if key not in _ENV:
        v0, f0 = np.asarray(mesh.vertices, float), np.asarray(mesh.faces, np.int64)
        V = np.vstack([v0 @ np.asarray(P, float)[:3, :3].T + np.asarray(P, float)[:3, 3] for P in poses])
        F = np.vstack([f0 + i * len(v0) for i in range(len(poses))])
        _ENV[key] = Manifold(Mesh(vert_properties=np.ascontiguousarray(V, np.float32),
                                  tri_verts=np.ascontiguousarray(F, np.uint32)))
    return _ENV[key]


def close_at(ms, mesh, Pm, radius, clear):
    """Does the moving part, at pose Pm, overlap or come closer than `clear` to the still part ms? (one step: a
    cheap probe before building an envelope for a pair that is close everywhere, a shaft in its bore)"""
    mm = base_manifold(mesh).transform(np.asarray(Pm, float)[:3, :])
    return overlap(ms, mm) > EPS_VOL or ms.min_gap(mm, radius) < clear


def sweep_pairs(spec, meshes, steps, only, gmax, which="all"):
    """Settle every pair of (a part that does not move over `steps`) × (a part that moves) with one query against
    the moving part's swept envelope. Returns (rows, skip, disjoint, stats):
      rows      one row (t, a, b, 0, gap) per settled pair: it never overlaps and its gap at every step is at least
                every gap the report prints or checks (so its step does not matter)
      skip      the pairs settled here, plus declared contacts (ALLOWED_CONTACT: nothing about them is reported)
      disjoint  pairs that never overlap but come closer: scan_pairs computes only their gap, pose by pose
    Every other such pair (an overlap, or surfaces touching) is scanned pose by pose as before, and so is a pair
    that came closer the last time it was checked (an earlier version of one of its parts; stats["learn"] lists
    them for check_motion to record how they end this time). GEARS pairs and pairs where both parts move are never
    swept."""
    gears = {pair_key(*k) for k in getattr(spec, "GEARS", [])}
    allowed = {pair_key(*k) for k in getattr(spec, "ALLOWED_CONTACT", {})}
    radius = scan_radius(spec, gmax)
    clear = radius - 0.05 + 0.01        # every gap the report prints (< 1 mm) or checks (MIN_GAP, PAIR_GAP), + 0.01
    margin = max(1.0, gmax)
    names = [n for n in spec.PARTS if not spec.PARTS[n].get("bench")]
    P = [poses_at(spec, t) for t in steps]
    keys = {n: [pose_key(Pt[n]) for Pt in P] for n in names}
    static = {n for n in names if len(set(keys[n])) == 1}
    rows, skip, disjoint = [], set(), set()
    st = {"far": 0, "settled": 0, "disjoint": 0, "scanned": 0, "allowed": 0, "cached": 0, "hinted": 0, "probed": 0,
          "learn": [], "clear": clear}
    uniq, boxes = {}, {}
    for a, b in itertools.combinations(names, 2):
        k = pair_key(a, b)
        if (a in static) == (b in static) or k in gears or not pair_wanted(spec, a, b, only, which, gears):
            continue
        if k in allowed:
            skip.add(k)
            st["allowed"] += 1
            continue
        s, m = (a, b) if a in static else (b, a)
        if m not in uniq:          # the moving part's distinct poses, in step order, with their boxes
            u = list(dict.fromkeys(keys[m]))
            first = {kk: keys[m].index(kk) for kk in u}
            uniq[m] = [(kk, P[first[kk]][m]) for kk in u]
            bm = base_manifold(meshes[m])
            boxes[m] = {kk: mbox(bm.transform(Pm[:3, :])) for kk, Pm in uniq[m]}
        ms = base_manifold(meshes[s]).transform(P[0][s][:3, :])
        bs = mbox(ms)
        near = [i for i, kk in enumerate(keys[m]) if boxes_near(boxes[m][kk], bs, margin)]
        if not near:                                    # never near: no rows, as pose by pose
            skip.add(k)
            st["far"] += 1
            continue
        dk = ("sweep", HASH.get(s), keys[s][0], HASH.get(m), hashlib.md5(b"".join(kk for kk, _ in uniq[m])).hexdigest(),
              round(radius, 3))
        last = ("sweep-last", s, m)             # how this pair ended last time, whatever the parts' versions
        if dk[1] and dk[3] and dk in DISK:
            g, nested = DISK[dk]
            st["cached"] += 1
        elif DISK.get(last) == "close" or (DISK.get(last) is None and close_at(ms, meshes[m], P[near[0]][m], radius,
                                                                                    clear)):
            # it came closer last time (the shell before this fix), or, never seen, at its first step near: the
            # envelope would only add a query to the scan step by step it needs anyway. check_motion learns from
            # the scan whether it is still close
            st["hinted" if DISK.get(last) == "close" else "probed"] += 1
            st["learn"].append((k, last))
            continue
        else:
            env = envelope(m, meshes[m], [Pm for _, Pm in uniq[m]])
            # min_gap boxes every face of its argument and looks it up in the other's tree: pass the smaller mesh
            g = env.min_gap(ms, radius) if env.num_tri() >= ms.num_tri() else ms.min_gap(env, radius)
            # surfaces apart at every pose can still overlap if one part is wholly inside the other: only possible
            # where one box holds the other; there the overlap is computed (exactly, as pose by pose)
            nested = False
            if g > 1e-3:
                bm = base_manifold(meshes[m])
                for kk, Pm in uniq[m]:
                    b_ = boxes[m][kk]
                    inside = np.all(b_[0] >= bs[0]) and np.all(b_[1] <= bs[1]) or \
                        np.all(bs[0] >= b_[0]) and np.all(bs[1] <= b_[1])
                    if inside and overlap(ms, bm.transform(Pm[:3, :])) > EPS_VOL:
                        nested = True
                        break
            if dk[1] and dk[3]:
                NEW[dk] = (g, nested)
                NEW[last] = "clear" if g > 1e-3 and not nested and g >= clear else "close"
        apart = g > 1e-3 and not nested         # surfaces at least 1 µm apart at every pose: no overlap anywhere
        if apart and g >= clear:
            skip.add(k)
            rows.append((steps[near[0]], a, b, 0.0, g))
            st["settled"] += 1
        elif apart:
            disjoint.add(k)
            st["disjoint"] += 1
        else:
            st["scanned"] += 1
    return rows, frozenset(skip), frozenset(disjoint), st


SPEC_PATH, JOBS = None, 1     # set by main(): worker processes load the spec themselves
_W = {}


def _worker_init(path):
    _W["spec"] = load_spec(path)
    _W["meshes"] = load_meshes(_W["spec"], path)
    load_cache(path, _W["meshes"])


def _worker_scan(args):
    NEW.clear()
    rows, n, hits = scan_pairs(_W["spec"], _W["meshes"], *args)
    return rows, n, hits, dict(NEW)


def scan_pairs_parallel(spec, meshes, steps, only, gmax, which="all", skip=frozenset(), disjoint=frozenset()):
    """scan_pairs split over JOBS processes, in contiguous chunks of the motion (so repeats stay in one chunk)."""
    if JOBS <= 1 or SPEC_PATH is None or len(steps) < 60:     # each process spends ~5-10 s loading the spec
        return scan_pairs(spec, meshes, steps, only, gmax, which, skip, disjoint)
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    chunks = [list(c) for c in np.array_split(np.arange(len(steps)), JOBS)]
    args = [([steps[i] for i in c], only, gmax, which, skip, disjoint) for c in chunks if len(c)]
    with ProcessPoolExecutor(JOBS, mp_context=multiprocessing.get_context("spawn"), initializer=_worker_init,
                             initargs=(SPEC_PATH,)) as ex:
        parts = list(ex.map(_worker_scan, args))
    for p in parts:
        NEW.update(p[3])
    return [r for p in parts for r in p[0]], sum(p[1] for p in parts), sum(p[2] for p in parts)


def check_motion(spec, meshes, rep, only=None, sweep=None):
    rep.head("2 motion: overlaps and gaps at every step   3 gears: backlash")
    motion = list(getattr(spec, "MOTION", [0]))
    min_gap = getattr(spec, "MIN_GAP", 0.2)
    gmin, gmax = getattr(spec, "GEAR_GAP", (0.08, 0.5))
    allowed = {pair_key(*k): v for k, v in getattr(spec, "ALLOWED_CONTACT", {}).items()}
    gears = {pair_key(*k) for k in getattr(spec, "GEARS", [])}
    pair_gap = {pair_key(*k): v for k, v in getattr(spec, "PAIR_GAP", {}).items()}
    worst_overlap, closest, gear_overlap = {}, {}, {}
    gear_gap = {g: (np.inf, -np.inf, None, None) for g in gears if involves(only, *g)}
    gear_motion = getattr(spec, "GEAR_MOTION", None)
    sweep = SWEEP if sweep is None else sweep
    # parts that do not move × parts that do: settled by the moving part's swept envelope where they stay clear
    which = "others" if gear_motion is not None else "all"
    rs, skip, disjoint, st = sweep_pairs(spec, meshes, motion, only, gmax, which) if sweep else \
        ([], frozenset(), frozenset(), None)
    if gear_motion is not None:
        # meshing pairs repeat every tooth: they are checked, finer, over GEAR_MOTION only; the rest over MOTION
        r1, n1, h1 = scan_pairs_parallel(spec, meshes, motion, only, gmax, "others", skip, disjoint)
        r2, n2, h2 = scan_pairs_parallel(spec, meshes, list(gear_motion), only, gmax, "gears")
        rows, ncache, hits = rs + r1 + r2, n1 + n2, h1 + h2
    else:
        rows, ncache, hits = scan_pairs_parallel(spec, meshes, motion, only, gmax, "all", skip, disjoint)
        rows = rs + rows
    for t, a, b, v, g in rows:
        k = pair_key(a, b)
        if v > EPS_VOL:
            if k in gears:
                gear_overlap[k] = max(gear_overlap.get(k, (0, None)), (v, t), key=lambda x: x[0])
            elif k not in allowed and v > worst_overlap.get(k, (0, None))[0]:
                worst_overlap[k] = (v, t)
        if k in gears:
            lo, hi, tlo, thi = gear_gap[k]
            gear_gap[k] = (min(lo, g), max(hi, g), t if g < lo else tlo, t if g > hi else thi)
        elif k not in allowed and g < closest.get(k, (np.inf, None))[0]:
            closest[k] = (g, t)
    if worst_overlap:
        for k, (v, t) in sorted(worst_overlap.items(), key=lambda x: -x[1][0]):
            rep.fail(f"{' × '.join(sorted(k))}: overlap {v:.2f} mm³ (worst at {t})")
    else:
        rep.ok(f"no undeclared overlaps over {len(motion)} steps" + (f" (only pairs with {', '.join(sorted(only))})"
                                                                     if only else ""))
    rep.info(f"{ncache} pair positions computed, {hits} repeats reused")
    if st:
        rep.info(f"swept envelopes (still part × moving part): {st['settled']} pairs clear at every step in one query"
                 f" each, {st['disjoint']} closer (gaps step by step, no overlap); scanned step by step: "
                 f"{st['scanned']} overlapping or touching, {st['hinted']} close last time, {st['probed']} close at their first step; "
                 f"{st['far']} never near, {st['allowed']} declared contacts skipped; {st['cached']} envelope results "
                 f"from the cache")
        for k, last in st["learn"]:        # a pair scanned for being close last time: is it still close?
            close = any(pair_key(a, b) == k and (v > EPS_VOL or g < st["clear"]) for _, a, b, v, g in rows)
            NEW[last] = "close" if close else "clear"
    coarse = getattr(spec, "COARSE", COARSE)
    static = set(static_parts(spec))
    for k, (g, t) in sorted(closest.items(), key=lambda x: x[1][0]):
        if k in worst_overlap:
            continue
        need = pair_gap.get(k, min_gap)
        if g < need and need - g <= coarse and coarse_pair(spec, k, static):
            rep.warn(f"{' × '.join(sorted(k))}: gap {g:.2f} mm < {need} (at {t}): coarse, fixed parts with no fit, "
                     f"within {coarse:g}")
        elif g < need:
            rep.fail(f"{' × '.join(sorted(k))}: gap {g:.2f} mm < {need} (at {t})")
        elif g < 1.0:
            rep.info(f"{' × '.join(sorted(k))}: gap {g:.2f} mm (closest at {t})")
    for k, reason in allowed.items():
        rep.info(f"{' × '.join(sorted(k))}: contact allowed ({reason})")
    for k, (lo, hi, tlo, thi) in sorted(gear_gap.items(), key=lambda x: sorted(x[0])):
        pair = " × ".join(sorted(k))
        if k in gear_overlap:
            v, t = gear_overlap[k]
            rep.fail(f"gears {pair}: teeth overlap {v:.2f} mm³ (worst at {t}): they interfere and will jam")
        elif lo < gmin:
            rep.fail(f"gears {pair}: gap {lo:.2f} mm at {tlo} < {gmin}: no backlash, they will bind")
        elif hi > gmax:
            rep.fail(f"gears {pair}: gap {hi:.2f} mm at {thi} > {gmax}: teeth disengage, they will skip")
        else:
            rep.ok(f"gears {pair}: gap {lo:.2f}–{hi:.2f} mm over the motion")


def check_retention(spec, meshes, rep, quick, only=None):
    rep.head("4 retention: can a part fall, lift or tip out?")
    retain = getattr(spec, "RETAIN", {})
    motion = list(getattr(spec, "MOTION", [0]))
    samples = motion[:1] if quick else motion[:: max(1, len(motion) // 3)][:3]
    dirs = directions()
    for name, p in spec.PARTS.items():
        if p.get("fixed") or p.get("bench") or not involves(only, name):
            continue
        r = retain.get(name, {})
        play = r.get("play", 1.0)
        max_tilt = r.get("tilt", 5.0)
        # push only as far as the allowed play (in quarters of it, so the answer is exact): a part that gets that far
        # is not held, however much further it could go
        step, travel = play / 4, play + 1e-9
        tstep, ttravel = max_tilt / 5, max_tilt + 1e-9
        spin = np.asarray(r["spin"], float) / np.linalg.norm(r["spin"]) if r.get("spin") is not None else None
        slide = np.asarray(r["slide"], float) / np.linalg.norm(r["slide"]) if r.get("slide") is not None else None
        # a meshing gear never holds its partner in: it turns and lets the teeth out. Same for parts named in not_by
        not_by = set(r.get("not_by", [])) | {b for a, b in getattr(spec, "GEARS", []) if a == name} | \
            {a for a, b in getattr(spec, "GEARS", []) if b == name}
        problems = []
        for t in samples:
            ms = placed(spec, meshes, t)
            me = ms.pop(name)
            for w in r.get("with", {}):      # opt-in: a fastener whose thread is in this part moves with it (RETAIN[name]["with"] =
                me = me + ms.pop(w)          # {screw: why}); its head then holds the pair against what it bears on. Other parts unchanged
            for other in not_by:
                ms.pop(other, None)
            if r.get("by") is not None:      # only these parts may hold it: a neighbour it merely passes (legs through the body's
                ms = {k: v for k, v in ms.items() if k in r["by"]}      # notches, pockets, LEDs, switch) is not a holder
            bme = mbox(me)
            # every pair is cut to what can touch (≈ 10× faster with a 74k-triangle body on either side, same volumes):
            # no point moves farther than `reach` (push, or tilt about the box centre), so only the neighbour within
            # `reach` of the part's box, and only the part within `reach` of the neighbour's box, can ever overlap
            reach = max(travel, np.linalg.norm(bme[1] - bme[0]) / 2 * np.radians(ttravel)) + 1.0

            def cut(m, b):
                return m ^ Manifold.cube(list(b[1] - b[0] + 2 * reach)).translate(list(b[0] - reach))

            pairs = [(cut(me, mbox(o)), cut(o, bme)) for o in ms.values() if boxes_near(bme, mbox(o), travel + 1)]
            base = [overlap(a, o) for a, o in pairs]

            def blocked(move):
                return any(overlap(move(a), o) > b0 + EPS_VOL for (a, o), b0 in zip(pairs, base))

            for d in dirs:
                if slide is not None and abs(d @ slide) > 0.98:
                    continue
                free = travel
                for s in np.arange(step, travel, step):
                    if blocked(lambda m: m.translate(list(d * s))):
                        free = s - step
                        break
                if free >= play - 1e-9:
                    problems.append(f"moves {play:g}+ mm towards {name_dir(d)} (at {t})")
            c = (bme[0] + bme[1]) / 2
            for ax in np.eye(3):
                if spin is not None and abs(ax @ spin) > 0.98:
                    continue
                for sgn in (1, -1):
                    free = ttravel
                    for a in np.arange(tstep, ttravel, tstep):
                        M = rot(ax * sgn, a, c)
                        if blocked(lambda m: m.transform(M[:3, :])):
                            free = a - tstep
                            break
                    if free >= max_tilt - 1e-9:
                        problems.append(f"tilts {max_tilt:g}+° about "
                                        f"{'+' if sgn > 0 else '-'}{'XYZ'[int(np.argmax(ax))]} (at {t})")
        if problems:
            rep.fail(f"{name} is not held{' by ' + ', '.join(r['by']) if r.get('by') is not None else ''}: " + "; ".join(dict.fromkeys(problems)))
        else:
            rep.ok(f"{name}: held{' by ' + ', '.join(r['by']) if r.get('by') is not None else ''}"
                   f"{' (moved with ' + '; '.join(f'{w}: {y}' for w, y in r['with'].items()) + ')' if r.get('with') else ''} within {play} mm / {max_tilt}° "
                   f"(free: {'spin' if spin is not None else ''}{' slide' if slide is not None else ''})")


def check_keep_out(spec, meshes, rep, only=None):
    zones = getattr(spec, "KEEP_OUT", {})
    if not zones:
        return
    rep.head("7 keep-out zones (moving with their part, at every step)")
    motion = list(getattr(spec, "MOTION", [0]))
    worst = {z: {} for z in zones}
    closest = {z: (np.inf, None, None) for z in zones}
    zm = {z: to_manifold(d["mesh"]) for z, d in zones.items()}
    for t in motion:
        pose = spec.poses(t) if hasattr(spec, "poses") else {}
        ms = placed(spec, meshes, t)
        for z, d in zones.items():
            me = zm[z].transform(np.asarray(pose.get(d["part"], np.eye(4)), float)[:3, :])
            skip = set(d.get("except", [])) | {d["part"]}
            for n, m in ms.items():
                if n in skip or not involves(only, d["part"], n) or not boxes_near(mbox(me), mbox(m), 1.0):
                    continue
                v = overlap(me, m)
                if v > EPS_VOL:
                    if v > worst[z].get(n, (0, None))[0]:
                        worst[z][n] = (v, t)
                else:
                    g = me.min_gap(m, 2.0)
                    if g < closest[z][0]:
                        closest[z] = (g, n, t)
    for z, d in zones.items():
        if worst[z]:
            for n, (v, t) in sorted(worst[z].items(), key=lambda x: -x[1][0]):
                rep.fail(f"{n} enters {z} ({d.get('why', '')}): {v:.2f} mm³ (worst at {t})")
        else:
            g, n, t = closest[z]
            extra = f"; closest {n}, {g:.2f} mm outside it (at {t})" if n else ""
            rep.ok(f"{z} ({d.get('why', '')}): clear over {len(motion)} steps{extra}")
        if d.get("except"):
            rep.info(f"{z}: not checked against {', '.join(d['except'])}" +
                     (f" ({d['except_why']})" if d.get("except_why") else ""))


def steps(spec):
    """ASSEMBLY normalised: one dict per step. An entry is (name, d) or (name, d, opts); name is one part or a tuple
    of parts moved in as one body (a sub-assembly: a motor with its pressed-on pinion). d is the side the part comes
    in from (a vector), or a PATH: a list of moves in mm in the order the part moves going in, e.g.
    [[0, 0, -30], [0, 4, 0]] = lowered 30 mm, then slid 4 mm along +Y into place ("path" holds the moves; "d" is
    then the side the last move comes from). opts: "bench": the parts on
    the bench in this step (the step is done off the machine: the moving body is checked against these only, and
    the step places nothing in the machine; its parts go in with a later step); "except": {part: why} the moving
    body may pass through (a press fit modelled at zero clearance); "note": what the step means; "at": the motion
    step the machine stands at for this step (the crank turned by hand before it; default the first of MOTION)."""
    out = []
    for e in getattr(spec, "ASSEMBLY", None) or []:
        names, d = e[0], e[1]
        opts = e[2] if len(e) > 2 else {}
        path = None
        if d is not None and np.ndim(d) == 2:      # a path: the moves in mm, in the order the part moves going in
            path = [np.asarray(m, float) for m in d]
            d = -path[-1]                          # d stays the side the last move comes from, as for a straight step
        names = (names,) if isinstance(names, str) else tuple(names)
        exc = opts.get("except", {})
        exc = exc if isinstance(exc, dict) else {n: "" for n in exc}
        out.append({"names": names, "d": None if d is None else np.asarray(d, float) / np.linalg.norm(d), "path": path,
                    "bench": list(opts["bench"]) if opts.get("bench") is not None else None, "except": exc,
                    "note": opts.get("note", ""), "at": opts.get("at"), "moves": opts.get("path")})
    return out


def step_label(st):
    return " + ".join(st["names"])


def gear_partners(spec, names):
    g = getattr(spec, "GEARS", [])
    return {b for a, b in g if a in names} | {a for a, b in g if b in names}


def before_step(spec, seq, k):
    """Parts already there when step k is done: on the bench its bench parts, in the machine every part placed by
    the machine steps before it."""
    if seq[k]["bench"] is not None:
        return [n for n in seq[k]["bench"] if n not in seq[k]["names"]]
    done = []
    for st in seq[:k]:
        if st["bench"] is None:
            done += [n for n in st["names"] if n not in done]
    return done


def move_words(m):
    """A move in mm, in words: «down 30 mm», «+Y 4 mm»."""
    m = np.asarray(m, float)
    i = int(np.argmax(np.abs(m)))
    ax = "XYZ"[i]
    w = ("down" if m[i] < 0 else "up") if ax == "Z" else f"{'+' if m[i] > 0 else '-'}{ax}"
    return f"{w} {abs(m[i]):g} mm" if np.count_nonzero(np.abs(m) > 1e-9) == 1 else f"{name_dir(m)} {np.linalg.norm(m):g} mm"


def sweep_path(me, others, path):
    """Move `me` (at its place) along `path` (moves in mm, in order, ending at the place). Overlap above the one at
    the place with any of `others` = blocked. Returns (move number, mm into that move) of the first block, or None.
    A straight move cannot reach an obstacle farther than its gap: against obstacles clear at the place the part
    advances by that gap (conservative advancement), not by 0.25 mm steps; obstacles it overlaps at the place (a press
    fit) are scanned every 0.25 mm as before."""
    base = [overlap(me, o) for o in others]
    bme = mbox(me)
    pos = -sum(path)                          # offset of the start from the place
    for i, mv in enumerate(path):
        ln = float(np.linalg.norm(mv))
        if ln < 1e-9:
            continue
        u = mv / ln
        off = np.array([bme[0] + pos, bme[1] + pos])
        near = [(o, b0, box_span(off, mbox(o), u)) for o, b0 in zip(others, base)]
        near = [(o, b0, lo, hi) for o, b0, (lo, hi) in near if hi >= 0 and lo <= ln]
        s = 0.0 if i == 0 else 0.25
        while True:
            live = [(o, b0) for o, b0, lo, hi in near if lo - 0.25 <= s <= hi + 0.25]
            step = 0.25
            if live:
                m2 = me.translate(list(pos + u * s))
                if any(b0 > EPS_VOL and overlap(m2, o) > b0 + EPS_VOL for o, b0 in live):
                    return i + 1, s
                clear = [o for o, b0 in live if b0 <= EPS_VOL]
                if clear:
                    g = min(m2.min_gap(o, 2.0) for o in clear)
                    if g <= 1e-4 and any(overlap(m2, o) > EPS_VOL for o in clear):
                        return i + 1, s
                    if all(b0 <= EPS_VOL for _, b0 in live):        # a press-fit obstacle in reach keeps the 0.25 scan
                        step = max(step, g - 0.02)
            else:                                 # nothing near this stretch: jump to the next obstacle's box
                ahead = [lo - 0.25 for o, b0, lo, hi in near if lo - 0.25 > s]
                step = max(0.25, min(ahead) - s) if ahead else ln - s
            if s >= ln:
                break
            s = min(ln, s + step)
        pos = pos + mv
    return None


def path_poses(moves, pts, max_step=0.5):
    """The poses of a part along `moves` (a rotation path, see the ASSEMBLY docs) from the seated pose outward: a list
    of (4x4 matrix, move number, amount into the move: mm or deg). pts: the part's vertices at its seat, to size the
    samples (<= max_step mm of travel at the farthest point). A move is a world translation (left-multiplied); a rot
    turns about an axis fixed in the seated pose that travels with the part (right-multiplied)."""
    E = np.eye(4)
    out = [(E.copy(), 0, 0.0)]
    for i, mv in enumerate(moves, 1):
        if "move" in mv:
            v = np.asarray(mv["move"], float)
            ln = float(np.linalg.norm(v))
            n = max(1, int(np.ceil(ln / max_step - 1e-9)))
            for j in range(1, n + 1):
                f = j / n
                M = E.copy(); M[:3, 3] += v * f
                out.append((M, i, ln * f))
            E[:3, 3] += v
        elif "rot" in mv:
            ax = np.asarray(mv["rot"], float); about = np.asarray(mv.get("about", [0, 0, 0]), float)
            deg = float(mv["deg"])
            a = ax / np.linalg.norm(ax)
            Pc = E[:3, :3] @ pts.T + E[:3, 3:4]             # the part now; the axis is carried with it
            c0 = E[:3, :3] @ about + E[:3, 3]; ax_w = E[:3, :3] @ a
            d = Pc.T - c0
            r = float(np.linalg.norm(d - np.outer(d @ ax_w, ax_w), axis=1).max())
            n = max(1, int(np.ceil(np.radians(abs(deg)) * r / max_step - 1e-9)))
            for j in range(1, n + 1):
                out.append((E @ rot(a, deg * j / n, about), i, deg * j / n))
            E = E @ rot(a, deg, about)
        else:
            raise ValueError(f"path move {i}: needs 'move' or 'rot'")
    return out


def sweep_poses(me, others, moves, reach=2.0, names=None):
    """Sweep `me` (seated) along a rotation path against `others`. Returns (blocked, min_gap): blocked = (move number,
    amount, part) of the first new overlap or None; min_gap = (gap mm, move number, amount, part) the smallest clearance over the
    samples after the seat (against parts clear at the seat), capped at `reach`."""
    base = [overlap(me, o) for o in others]
    obox = [mbox(o) for o in others]
    v = me.to_mesh().vert_properties[:, :3].astype(float)
    names = names or [f'#{j}' for j in range(len(others))]
    nm = dict(zip(map(id, others), names))
    best = (reach, 0, 0.0, '')
    for k, (M, i, amt) in enumerate(path_poses(moves, v)):
        m2 = me.transform(M[:3, :])
        b2 = mbox(m2)
        live = [(o, b0) for o, b0, bo in zip(others, base, obox) if boxes_near(b2, bo, reach)]
        for o, b0 in live:
            if overlap(m2, o) > b0 + EPS_VOL:
                return (i, amt, nm[id(o)]), best
        if k:
            for o, b0 in live:
                if b0 <= EPS_VOL:
                    g = m2.min_gap(o, reach)
                    if g < best[0]:
                        best = (g, i, amt, nm[id(o)])
    return None, best


def check_assembly(spec, meshes, rep):
    seq = steps(spec)
    rep.head("5 assembly order")
    if not seq:
        rep.warn("no ASSEMBLY order in the spec: cannot tell whether the parts can be put together")
        return
    motion = list(getattr(spec, "MOTION", [0]))
    at_cache = {}
    for k, st in enumerate(seq):
        t_at = motion[0] if st.get("at") is None else st["at"]
        if t_at not in at_cache:
            at_cache[t_at] = placed(spec, meshes, t_at, bench=True)
        ms = at_cache[t_at]
        names, d = st["names"], st["d"]
        where = (" on the bench" if st["bench"] is not None else "") + (f" (machine at step {t_at})" if st.get("at") is not None else "")
        if d is None:
            if where:
                rep.info(f"{step_label(st)}: set out{where}")
            continue
        bad = [n for n in names if n not in ms]
        if bad:
            rep.fail(f"ASSEMBLY step {k + 1}: no such parts {', '.join(bad)}")
            continue
        me = ms[names[0]]
        for n in names[1:]:
            me = me + ms[n]
        skip = set(names) | set(st["except"]) | gear_partners(spec, names)
        others = [ms[n] for n in before_step(spec, seq, k) if n not in skip]
        what = step_label(st) + (" (as one body)" if len(names) > 1 else "")
        if st.get("moves"):
            mv = st["moves"]
            words = ", then ".join(f"turn {m['deg']:g} deg" if "rot" in m else move_words(m["move"]) for m in mv)
            hit, (g, gi, ga, gp) = sweep_poses(me, others, mv, names=[n for n in before_step(spec, seq, k) if n not in skip])
            if hit is None:
                rep.ok(f"{what} goes in (way on, swept from the seat): {words}{where}; smallest gap {g:.2f} mm"
                       + (f" against {gp} in move {gi} at {ga:.2f}" if g < 2.0 else " (over 2 mm)"))
            else:
                rep.fail(f"{what} cannot go in: way off {words}{where}: blocked by {hit[2]} on move {hit[0]} at {hit[1]:.2f}")
            for n, why in st["except"].items():
                rep.info(f"{what}: not checked against {n}" + (f" ({why})" if why else ""))
            continue
        if st["path"] is not None:
            words = ", then ".join(move_words(m) for m in st["path"])
            hit = sweep_path(me, others, st["path"])
            if hit is None:
                rep.ok(f"{what} goes in: {words}{where}")
            else:
                rep.fail(f"{what} cannot go in: {words}{where}: blocked on move {hit[0]} at {hit[1]:.2f} mm")
            for n, why in st["except"].items():
                rep.info(f"{what}: not checked against {n}" + (f" ({why})" if why else ""))
            continue
        bme = mbox(me)
        grid = np.arange(0.25, 60, 0.25)
        # only the travel where the moving part's box crosses an obstacle's box can collide: test those steps only
        spans = [box_span(bme, mbox(o), d) for o in others]
        near = [(o, lo, hi) for o, (lo, hi) in zip(others, spans) if hi >= grid[0] and lo <= grid[-1]]
        base = [overlap(me, o) for o, _, _ in near]
        hit = None
        for s in grid:
            live = [(o, b0) for (o, lo, hi), b0 in zip(near, base) if lo - 0.25 <= s <= hi + 0.25]
            if not live:
                continue
            mv = me.translate(list(d * s))
            if any(overlap(mv, o) > b0 + EPS_VOL for o, b0 in live):
                hit = s
                break
        what = step_label(st) + (" (as one body)" if len(names) > 1 else "")
        if hit is None:
            rep.ok(f"{what} goes in from {name_dir(np.sign(d.round(3)))}{where}")
        else:
            rep.fail(f"{what} cannot go in from {name_dir(np.sign(d.round(3)))}{where}: blocked {hit:.2f} mm out")
        for n, why in st["except"].items():
            rep.info(f"{what}: not checked against {n}" + (f" ({why})" if why else ""))
    named = {n for st in seq for n in st["names"]} | {n for st in seq for n in (st["bench"] or [])}
    missing = set(spec.PARTS) - named
    hw = sorted(n for n in missing if spec.PARTS[n].get("hardware"))
    if hw:
        rep.fail(f"hardware not in ASSEMBLY (how does it go in?): {', '.join(hw)}")
    if missing - set(hw):
        rep.warn(f"not in ASSEMBLY: {', '.join(sorted(missing - set(hw)))}")
    in_machine = {n for st in seq if st["bench"] is None for n in st["names"]}
    for n in sorted(named - in_machine):
        if not spec.PARTS.get(n, {}).get("bench"):
            rep.fail(f"{n}: only in bench steps, never goes into the machine (mark it PARTS[...]['bench'] if it is "
                     f"a jig)")


def access_step(seq, at):
    """Index of the ASSEMBLY step an ACCESS entry serves: its "at" is a step's part, or its tuple of parts."""
    key = (at,) if isinstance(at, str) else tuple(at)
    for k, st in enumerate(seq):
        if st["names"] == key:
            return k
    for k, st in enumerate(seq):
        if len(key) == 1 and key[0] in st["names"]:
            return k
    return None


def check_access(spec, meshes, rep):
    rep.head("8 access: can a finger or tool reach each fastener when it goes in?")
    seq = steps(spec)
    acc = getattr(spec, "ACCESS", [])
    hw_steps = [k for k, st in enumerate(seq) if st["d"] is not None and
                any(spec.PARTS.get(n, {}).get("hardware") for n in st["names"])]
    if not acc:
        if hw_steps:
            rep.fail(f"no ACCESS entries, but fasteners go in: {', '.join(step_label(seq[k]) for k in hw_steps)}")
        else:
            rep.info("no fasteners in ASSEMBLY, nothing to reach")
        return
    served = {access_step(seq, a["at"]) for a in acc}
    for k in hw_steps:
        if k not in served:
            rep.fail(f"{step_label(seq[k])}: no ACCESS entry (which finger or tool pushes it in, and from where?)")
    motion = list(getattr(spec, "MOTION", [0]))
    ms = placed(spec, meshes, motion[0], bench=True)
    for a in acc:
        at = a["at"]
        k = access_step(seq, at)
        label = at if isinstance(at, str) else " + ".join(at)
        if k is None:
            rep.fail(f"ACCESS for {label}: not an ASSEMBLY entry")
            continue
        skip = set(a.get("except", [])) | set(seq[k]["names"])
        before = [n for n in before_step(spec, seq, k) if n not in skip]
        tm = to_manifold(a["tool"])
        hits = []
        for n in before:
            if boxes_near(mbox(tm), mbox(ms[n]), 0.5):
                v = overlap(tm, ms[n])
                if v > EPS_VOL:
                    hits.append(f"{n} ({v:.0f} mm³)")
        if hits:
            rep.fail(f"{label}: the tool ({a.get('why', '')}) hits {', '.join(hits)}")
        else:
            rep.ok(f"{label}: reachable ({a.get('why', '')})")


def check_print(spec, meshes, rep):
    rep.head("6 print (overhangs over 45°, in print orientation)")
    orient = getattr(spec, "PRINT_ORIENT", {})
    for name, p in spec.PARTS.items():
        if p.get("hardware"):
            continue
        m = meshes[name].copy()
        if name in orient:
            m.apply_transform(orient[name])
        z0 = m.bounds[0][2]
        nz = m.face_normals[:, 2]
        zc = m.triangles_center[:, 2]
        over = (nz < -np.cos(np.radians(45))) & (zc > z0 + 0.3)
        a = m.area_faces[over].sum()
        if a <= 1:
            rep.info(f"{name}: no overhangs")
            continue
        # straight down from each overhang: does it reach the bed, or land on the part itself?
        idx = np.nonzero(over)[0]
        origins = m.triangles_center[idx] + np.array([0, 0, -1e-3])
        on_part = m.ray.intersects_any(origins, np.tile([0.0, 0.0, -1.0], (len(idx), 1)))
        trapped = m.area_faces[idx[on_part]].sum()
        msg = f"{name}: {a:.0f} mm² of overhang needing support"
        slender = upright_slender(m)
        for e in (getattr(spec, "MINIMUMS", None) or {}).get("except", []):      # a declared exception (MINIMUMS["except"], the part's STL frame) covers its stubs too
            if e["part"] != name:
                continue
            cs = np.array([[x, y, z] for x in (e["box"][0][0], e["box"][1][0]) for y in (e["box"][0][1], e["box"][1][1]) for z in (e["box"][0][2], e["box"][1][2])], float)
            if name in orient:
                cs = (np.c_[cs, np.ones(len(cs))] @ np.asarray(orient[name]).T)[:, :3]
            lo, hi = cs.min(0), cs.max(0)
            hit = [t for t in slender if lo[0] <= t[2][0] <= hi[0] and lo[1] <= t[2][1] <= hi[1] and t[0] >= lo[2] - 1e-6 and t[1] <= hi[2] + 1e-6]
            for t in hit:
                rep.info(f"{name}: upright feature {t[3]:.1f} mm² at {t[2]} excepted: {e['why']}")
            slender = [t for t in slender if t not in hit]
        for z0_, z1_, c, a_ in slender[:3]:
            rep.warn(f"{name}: upright feature thinner than Ø4 ({a_:.1f} mm² section) from z {z0_:.1f} to {z1_:.1f} at "
                     f"{c} in print orientation: it breaks along the layers; make it Ø4 or more, lay it down, or use a "
                     f"steel pin")
        if trapped > 5:
            pts = m.triangles_center[idx[on_part]]
            where = [round(float(v), 1) for v in pts[np.argmax(m.area_faces[idx[on_part]])]]
            rep.warn(f"{msg}, {trapped:.0f} mm² of it over the part itself (support standing in a pocket or under a "
                     f"bridge, or printed over air with «On build plate only»; largest near {where} in print "
                     f"orientation): open it, split the part, or give the reason in the design review")
        else:
            rep.info(f"{msg}, all of it over the bed")


def upright_slender(m, min_area=np.pi * 2.0 ** 2, min_height=2.0, dz=0.4):
    """Pegs, posts and pins printed upright with a section under Ø4 (in print orientation), standing for at least
    min_height: [(z_from, z_to, [x, y], smallest area)]. They break along the layers (base v1, 2026-11-13)."""
    z0, z1 = m.bounds[0][2], m.bounds[1][2]
    zs = np.arange(z0 + dz, z1 - dz / 2, dz)
    if len(zs) < 2:
        return []
    secs = m.section_multiplane(plane_origin=[0, 0, 0], plane_normal=[0, 0, 1], heights=zs)
    tracks, done = [], []
    for z, sec in zip(zs, secs):
        islands = []
        if sec is not None:
            for poly in sec.polygons_full:
                if poly.area < min_area:
                    islands.append((np.array(poly.centroid.coords[0]), poly.area))
        nxt = []
        for c, a_ in islands:
            for t in tracks:
                if np.linalg.norm(t["c"] - c) < 1.0:
                    t.update(c=c, z1=z, a=min(t["a"], a_))
                    nxt.append(t)
                    break
            else:
                nxt.append({"c": c, "z0": z, "z1": z, "a": a_})
        done += [t for t in tracks if all(t is not u for u in nxt)]
        tracks = nxt
    done += tracks
    out = [(t["z0"], t["z1"], [round(float(v), 1) for v in t["c"]], t["a"]) for t in done
           if t["z1"] - t["z0"] >= min_height - 1e-9]
    return sorted(out, key=lambda x: x[3])


def check_joints(spec, meshes, rep, only=None):
    joints = getattr(spec, "JOINTS", {})
    rep.head("9 joints: every fit at least its measured clearance, at every step")
    if not joints:
        rep.warn("no JOINTS in the spec: fits are not checked against the measured values (cad/fits.py)")
        return
    motion = list(getattr(spec, "MOTION", [0]))
    for (a, b), j in joints.items():
        if not involves(only, a, b):
            continue
        fit = j["fit"]
        need = getattr(fit, "side", fit)
        status = getattr(fit, "status", "")
        where = j.get("where")
        worst, cache = (np.inf, None), {}
        for t in motion:
            P = poses_at(spec, t)
            ck = rel_key(P[a], P[b])
            if ck in cache and where is None:
                g = cache[ck]
            else:
                ms = placed(spec, meshes, t, names={a, b})
                ma, mb = ms[a], ms[b]
                if where is not None:
                    c, s = np.asarray(where[0], float), np.asarray(where[1], float)
                    box = Manifold.cube(list(s), center=True).translate(list(c))
                    if j.get("moves"):
                        box = box.transform(P[a][:3, :])
                    ma, mb = ma ^ box, mb ^ box
                    if ma.is_empty() or mb.is_empty():
                        rep.fail(f"{a} × {b}: the joint region {where} misses one of the parts (at {t})")
                        break
                g = ma.min_gap(mb, need + 1.0)               # 0 when they touch or overlap: no boolean needed
                if g <= 1e-6:
                    g = 0.0
                cache[ck] = g
            if g < worst[0]:
                worst = (g, t)
        g, t = worst
        label = f"{a} × {b} ({j.get('why', getattr(fit, 'what', ''))})"
        if need < 0:            # a designed interference (preload): the parts must overlap in the joint's region
            if g > 0:
                rep.fail(f"{label}: {g:.2f} mm apart at {t}, the fit is a {-need:.2f} mm interference")
            else:
                rep.ok(f"{label}: overlap at every step (interference {-need:.2f}{', ' + status if status else ''})")
        elif g < need - 0.01:
            rep.fail(f"{label}: {g:.2f} mm a side at {t}, measured fit needs {need:.2f}")
        else:
            rep.ok(f"{label}: ≥ {g:.2f} mm a side (fit {need:.2f}{', ' + status if status else ''})")
        if status == "assumed":
            rep.warn(f"{a} × {b}: fit not measured yet ({getattr(fit, 'source', '')}): prove it on a coupon first")


def check_min_sections(spec, meshes, rep, only=None):
    """SECTION_MIN: the thinnest plane through a junction (planes normal to an axis, in the part's STL frame): the piece of the
    section nearest the axis point must keep `min` mm2 at every step (a neck that only butts a rim shows up as ~0)."""
    from shapely.geometry import Point
    items = getattr(spec, "SECTION_MIN", [])
    if not items:
        return
    rep.head("9b junction sections: no thin plane through a neck")
    for e in items:
        if not involves(only, e["part"]):
            continue
        o, ax = np.asarray(e["origin"], float), np.asarray(e["axis"], float)
        ax = ax / np.linalg.norm(ax)
        worst = (1e9, None)
        for sv in np.arange(e["s0"], e["s1"] + 1e-9, e.get("step", 0.25)):
            pt = o + sv * ax
            sec = meshes[e["part"]].section(plane_origin=pt, plane_normal=ax)
            area = 0.0
            if sec is not None:
                p2, T = sec.to_2D()
                q = np.linalg.solve(T, np.append(pt, 1.0))[:2]
                gs = list(p2.polygons_full)
                if gs:
                    area = min(gs, key=lambda g: g.distance(Point(q))).area
            if area < worst[0]:
                worst = (area, sv)
        msg = f"{e['part']}: thinnest plane {worst[0]:.1f} mm2 at s {worst[1]:.2f} (>= {e['min']:.1f}; s {e['s0']:.2f}..{e['s1']:.2f}): {e.get('why', '')}"
        (rep.ok if worst[0] >= e["min"] else rep.fail)(msg)


def check_features(spec, meshes, rep, only=None):
    """FEATURES: {part: [{"name", "box": [lo, hi]}]} in the part's STL frame: a designed feature fused into the part (a snap rib,
    a finger) must be in its solid: at least 95 % of the box's volume is part material, else FAIL. A feature that floats off the
    part (a derived position that left its range) is dropped by the fuse and the part still builds, valid and one solid
    (the snap ribs at S 1.0, 2026-11-28: yw clipped by a constant scan range)."""
    ft = getattr(spec, "FEATURES", None)
    if not ft:
        return
    rep.head("15 features: designed features present in the part's solid")
    for n, items in ft.items():
        if n not in meshes or not involves(only, n):
            continue
        pm = to_manifold(meshes[n])
        for it in items:
            lo, hi = np.asarray(it["box"][0], float), np.asarray(it["box"][1], float)
            bm = to_manifold(trimesh.creation.box(extents=hi - lo, transform=trimesh.transformations.translation_matrix((lo + hi) / 2)))
            frac = overlap(pm, bm) / max(bm.volume(), 1e-9)
            msg = f"{n}: {it['name']} {frac:.0%} inside the part's solid (box {np.round(lo, 1).tolist()}..{np.round(hi, 1).tolist()})"
            if frac < 0.95:
                rep.fail(msg + ": the designed feature is missing from the part (floating, dropped by the fuse, or misplaced)")
            else:
                rep.ok(msg)


def check_seats(spec, meshes, rep, only=None):
    """A part that must sit fully home (a gear in its pocket, a block on its ledge) touches its seat: pushed further
    along its direction it is stopped at once. If it can move further, it floats above its seat as designed (base v1,
    2026-11-13: the big gear did not go fully into its pocket)."""
    seats = getattr(spec, "SEATS", {})
    if not seats:
        return
    rep.head("11 seats: does each part sit fully home?")
    motion = list(getattr(spec, "MOTION", [0]))
    ms = placed(spec, meshes, motion[0])
    for name, st in seats.items():
        if not involves(only, name, st["on"]):
            continue
        d = np.asarray(st["dir"], float) / np.linalg.norm(st["dir"])
        tol = st.get("tol", 0.2)          # one 0.2 layer: less is mesh noise, not a part off its seat (was 0.05)
        me, on = ms[name], ms[st["on"]]
        v0 = overlap(me, on)
        free = None
        for s_ in np.arange(0.02, 2.0 + 1e-9, 0.02):
            if overlap(me.translate(list(d * s_)), on) > v0 + EPS_VOL:
                free = s_ - 0.02
                break
        label = f"{name} on {st['on']} ({st.get('why', '')})"
        if free is None:
            rep.fail(f"{label}: nothing under it along {name_dir(np.sign(d.round(3)))} within 2 mm")
        elif free > tol:
            rep.fail(f"{label}: {free:.2f} mm above its seat as designed (more than {tol} mm): it is not home")
        else:
            rep.ok(f"{label}: home (≤ {max(free, 0):.2f} mm)")


def static_parts(spec):
    """Parts that do not move over MOTION (and are not bench jigs): the default KEEP_IN parts list."""
    motion = list(getattr(spec, "MOTION", [0]))
    P = [poses_at(spec, t) for t in motion]
    return [n for n, p in spec.PARTS.items() if not p.get("bench") and
            all(np.allclose(Pt[n], P[0][n], atol=1e-6) for Pt in P[1:])]


def signed_distance(env, env_key, pts):
    """trimesh's signed distance (positive inside), kept in the disk cache by envelope and points: the points come
    from a part's mesh and pose (seeded sampling), so an unchanged part costs nothing on the next run."""
    key = ("keep-in", env_key, hashlib.md5(np.ascontiguousarray(pts, dtype=np.float64).tobytes()).hexdigest()[:16])
    if key in DISK:
        return DISK[key]
    d = NEW[key] = trimesh.proximity.signed_distance(env, pts)
    return d


def check_keep_in(spec, meshes, rep, only=None):
    """Parts that must stay inside an envelope (a carcass shell inset by its wall) do: sampled surface points, signed
    distance to the reference mesh (positive inside) at least `inset`, except inside named, bounded allowances.
    The parts are placed at MOTION[0] only: a listed part that moves over MOTION gets a WARN (check it in a pose
    of its own). "parts" left out: every part that does not move over MOTION. An allowance with no bound (no
    min_z, max_z or inset) gets a WARN: it lets anything out in its box. An allowance's box is checked over its
    full height, past the entry's "z" range too (a bound above the deck is checked where it applies)."""
    envs = getattr(spec, "KEEP_IN", {})
    if not envs:
        return
    rep.head("12 keep-in: does every part stay inside its envelope?")
    motion = list(getattr(spec, "MOTION", [0]))
    pose = spec.poses(motion[0]) if hasattr(spec, "poses") else {}
    static = set(static_parts(spec))
    coarse = getattr(spec, "COARSE", COARSE)

    def miss(by, msg):          # an envelope missed by at most COARSE is a WARN (coarse class), more is a FAIL
        (rep.warn if by <= coarse else rep.fail)(msg + (f": coarse, within {coarse:g}" if by <= coarse else ""))

    for en, e in envs.items():
        inset, tol = e.get("inset", 0.0), e.get("tol", 0.02)
        env_key = mesh_hash(e["mesh"])
        z0, z1 = e.get("z", (None, None))
        allow = e.get("allow", {})
        plist = e["parts"] if e.get("parts") is not None else [n for n in spec.PARTS if n in static]
        if e.get("parts") is None:
            rep.info(f"{en}: parts by default, every part that does not move over MOTION: {', '.join(plist)}")
        for an, a in allow.items():
            if all(a.get(k) is None for k in ("min_z", "max_z", "inset")):
                rep.warn(f"{en} / {an}: allowance with no bound (no min_z, max_z or inset): anything in its box may "
                         f"stand out of the envelope ({a.get('why', '')})")
        moving = [pn for pn in plist if pn not in static and pn in spec.PARTS]
        if moving:
            rep.warn(f"{en}: {', '.join(moving)} move over MOTION but are checked at MOTION[0] only")
        bodies = {pn: None for pn in plist} | dict(e.get("bodies", {}))
        for pn, body in bodies.items():
            if body is None and not involves(only, pn):
                continue
            if body is None:
                m = meshes[pn].copy()
                m.apply_transform(np.asarray(pose.get(pn, np.eye(4)), float))
            else:
                m = body
            pts, _ = trimesh.sample.sample_surface_even(m, e.get("samples", 20000), seed=1)
            pts = np.vstack([pts, m.vertices])
            keep = np.ones(len(pts), bool)
            if z0 is not None:
                keep &= pts[:, 2] >= z0
            if z1 is not None:
                keep &= pts[:, 2] <= z1
            for a in allow.values():            # an allowance's box is checked over its full height, past "z" too
                lo, hi = (np.asarray(v, float) for v in a["box"])
                keep |= np.all((pts >= lo) & (pts <= hi), axis=1)
            pts = pts[keep]
            if not len(pts):
                rep.info(f"{en}: {pn} has no surface in z {z0}..{z1}")
                continue
            free = np.zeros(len(pts), bool)
            for an, a in allow.items():
                lo, hi = (np.asarray(v, float) for v in a["box"])
                inb = np.all((pts >= lo) & (pts <= hi), axis=1) & ~free
                if not inb.any():
                    continue
                low, top = pts[inb, 2].min(), pts[inb, 2].max()
                bounds = []
                if a.get("min_z") is not None:
                    bounds.append(f"z ≥ {a['min_z']}")
                    if low < a["min_z"] - tol:
                        miss(a["min_z"] - low, f"{en} / {an}: {pn} reaches z {low:.2f}, below its bound {a['min_z']} ({a['why']})")
                if a.get("max_z") is not None:
                    bounds.append(f"z ≤ {a['max_z']}")
                    if top > a["max_z"] + tol:
                        miss(top - a["max_z"], f"{en} / {an}: {pn} reaches z {top:.2f}, above its bound {a['max_z']} ({a['why']})")
                bound = f" (bound {', '.join(bounds)})" if bounds else ""
                rep.info(f"{en} / {an}: {pn} allowed outside here, {inb.sum()} samples, z {low:.2f}..{top:.2f}"
                         f"{bound}: {a['why']}")
                if a.get("inset") is not None:          # a smaller inset here instead of none
                    da = signed_distance(e["mesh"], env_key, pts[inb])
                    if (da < a["inset"] - tol).any():
                        miss(a["inset"] - da.min(), f"{en} / {an}: {pn} {(da < a['inset'] - tol).sum()} samples less than "
                                 f"{a['inset']} inside (worst {a['inset'] - da.min():.2f} mm out)")
                    else:
                        rep.ok(f"{en} / {an}: {pn} ≥ {a['inset']:g} inside here (closest {da.min() - a['inset']:+.2f})")
                free |= inb
            chk = pts[~free]
            d = signed_distance(e["mesh"], env_key, chk) if len(chk) else np.zeros(0)
            bad = d < inset - tol
            label = f"{en}: {pn} ({e.get('why', '')})"
            if bad.any():
                w = int(np.argmin(d))
                miss(inset - d[w], f"{label}: {bad.sum()} of {len(chk)} samples ({100 * bad.mean():.1f} %) less than {inset} "
                         f"inside; worst {inset - d[w]:.2f} mm out at ({', '.join(f'{v:.1f}' for v in chk[w])})")
            else:
                rep.ok(f"{label}: {len(chk)} samples ≥ {inset} inside (closest {d.min() - inset:+.2f} mm)"
                       if len(chk) else f"{label}: every sample in an allowance")


def check_marks(spec, rep, only=None):
    rep.head("10 marks: can each part that must be lined up be lined up?")
    marks = getattr(spec, "MARKS", {})
    need = {n for pair in getattr(spec, "GEARS", []) for n in pair} | \
        {n for n, p in spec.PARTS.items() if p.get("phased")}
    for n in sorted(need):
        if not involves(only, n):
            continue
        if n in marks:
            rep.ok(f"{n}: {marks[n]}")
        else:
            rep.fail(f"{n}: meshes or is phased but has no alignment mark in MARKS (where is it, how is it lined up?)")
    for n in sorted(set(marks) - need):
        rep.info(f"{n}: {marks[n]}")


def gear_reading(mesh, origin, axis, bins=720):
    """A spur gear read from its part's mesh: the section through origin normal to axis (the gear's mid-face, on its
    axis), the outer ring of the piece nearest the axis in polar coordinates about it. Tip radius = the largest radius,
    teeth = the times the ring rises through the radius halfway between root and tip; module = 2 r_tip / (z + 2).
    Returns (teeth, module, r_root, r_tip), or None when the plane misses the part."""
    from shapely.geometry import Point
    o, ax = np.asarray(origin, float), np.asarray(axis, float)
    ax = ax / np.linalg.norm(ax)
    sec = mesh.section(plane_origin=o, plane_normal=ax)
    if sec is None:
        return None
    p2, T = sec.to_2D()
    q = np.linalg.solve(T, np.append(o, 1.0))[:2]
    gs = list(p2.polygons_full)
    if not gs:
        return None
    ring = np.asarray(min(gs, key=lambda g: g.distance(Point(q))).exterior.coords) - q
    seg = np.diff(ring, axis=0)
    pts = np.vstack([ring[:-1] + seg * f for f in np.linspace(0, 1, 8, endpoint=False)])   # densified edges
    r, th = np.hypot(*pts.T), np.arctan2(pts[:, 1], pts[:, 0])
    b = ((th + np.pi) / (2 * np.pi) * bins).astype(int) % bins
    env = np.full(bins, -1.0)
    np.maximum.at(env, b, r)
    for i in range(bins):                     # a bin no edge reached: the one before it (circular)
        if env[i] < 0:
            env[i] = env[i - 1]
    rt, rr = float(env.max()), float(env.min())
    up = env > (rt + rr) / 2
    z = int(np.sum(up & ~np.roll(up, 1)))
    return z, (2 * rt / (z + 2) if z else 0.0), rr, rt


def _mark_mesh(v):
    """A MARK_GEOM value: a mesh, or an STL path relative to the spec."""
    if v is None or isinstance(v, trimesh.Trimesh):
        return v
    return trimesh.load(os.path.join(os.path.dirname(SPEC_PATH or "."), v), force="mesh")


def check_closed(spec, meshes, rep, only=None):
    """CLOSED: a window the part (or the parts listed, together) must shut. Rays along `dir` over the window on a 0.5 mm grid, from outside the
    part (the part at MOTION[0]); a ray that misses it, or whose first hit is deeper than `max_depth` behind the
    outermost hit of the window (something behind an open hole, not the surface), is a FAIL. A curved skin falls away
    from its outermost point by more than a hole's depth near the window's edge; the optional `max_step` then
    catches the hole instead: a first hit more than max_step deeper or shallower than a neighbouring ray's (0.5 mm
    away) is an edge of a hole. Reports the count and the worst point."""
    cl = getattr(spec, "CLOSED", [])
    if not cl:
        return
    rep.head("14 closed: windows that must be shut")
    motion = list(getattr(spec, "MOTION", [0]))
    pose = spec.poses(motion[0]) if hasattr(spec, "poses") else {}
    for e in cl:
        pns = [e["part"]] if isinstance(e["part"], str) else list(e["part"])   # one part, or several that shut it together
        if any(n not in spec.PARTS for n in pns) or not involves(only, *pns):
            continue
        pn = " + ".join(pns)
        ms = [meshes[n].copy() for n in pns]
        for n, mm in zip(pns, ms):
            mm.apply_transform(np.asarray(pose.get(n, np.eye(4)), float))
        m = trimesh.util.concatenate(ms)
        d = np.asarray(e["dir"], float); d /= np.linalg.norm(d)
        ax = int(np.argmax(np.abs(d))); sg = 1.0 if d[ax] > 0 else -1.0
        oth = [i for i in range(3) if i != ax]            # window axes, in index order (x, y, z minus the ray's)
        a0, a1, b0, b1 = e["window"]
        ga, gb = np.meshgrid(np.arange(a0, a1 + 1e-9, 0.5), np.arange(b0, b1 + 1e-9, 0.5), indexing="ij")
        ga, gb = ga.ravel(), gb.ravel()
        org = np.zeros((len(ga), 3)); org[:, oth[0]] = ga; org[:, oth[1]] = gb
        org[:, ax] = m.bounds[0 if sg > 0 else 1][ax] - sg * 5.0
        locs, ri, _ = m.ray.intersects_location(org, np.tile(d, (len(ga), 1)), multiple_hits=True)
        first = np.full(len(ga), np.nan)                  # distance along dir to the first hit
        for p, r in zip(locs, ri):
            t = (p[ax] - org[r, ax]) * sg
            if np.isnan(first[r]) or t < first[r]:
                first[r] = t
        miss = np.isnan(first)
        if miss.all():
            rep.fail(f"{pn}: {e['why']}: every ray of the window misses the part"); continue
        t0 = np.nanmin(first); depth = first - t0
        bad = miss | (np.nan_to_num(depth, nan=1e9) > e["max_depth"])
        if e.get("max_step") is not None:
            g = first.reshape(len(np.unique(ga)), -1)
            st = np.zeros(g.shape, bool)
            for ax_ in (0, 1):
                dd = np.abs(np.diff(g, axis=ax_)) > e["max_step"]
                hi = [slice(None)] * 2; lo = [slice(None)] * 2; hi[ax_] = slice(1, None); lo[ax_] = slice(0, -1)
                st[tuple(hi)] |= dd; st[tuple(lo)] |= dd
            bad |= st.ravel()
        # a seam narrower than COARSE (a 0.2 mm gap between two parts) lets single rays through: a bad ray is in a gap
        # under the nozzle, not a hole, when along one window axis the surface is found on both sides of it (0.05 mm
        # steps) less than COARSE apart
        def _ok(o):
            l, r_, _ = m.ray.intersects_location(o, np.tile(d, (len(o), 1)), multiple_hits=False)
            t = np.full(len(o), np.nan); t[r_] = (l[:, ax] - o[r_, ax]) * sg
            return ~np.isnan(t) & (np.nan_to_num(t - t0, nan=1e9) <= e["max_depth"])
        ib = np.flatnonzero(bad)
        if len(ib):
            seam = np.zeros(len(ib), bool); hs = np.arange(0.05, COARSE + 1e-9, 0.05)
            for k in oth:
                dist = {}
                for sgn in (-1, 1):
                    dk = np.full(len(ib), np.inf)
                    for h in hs:
                        o = org[ib].copy(); o[:, k] += sgn * h
                        dk = np.where(np.isinf(dk) & _ok(o), h, dk)
                    dist[sgn] = dk
                seam |= dist[-1] + dist[1] < COARSE + 1e-9
            bad[ib[seam]] = False
            miss = miss & bad
        nseam = int(len(ib) - bad[ib].sum()) if len(ib) else 0
        if nseam:
            depth = depth.copy(); depth[ib[~bad[ib]]] = np.nan          # rays in a sub-nozzle seam: not the surface
        w = int(np.argmax(np.where(miss, 1e9, np.where(bad, depth, -1))))
        wp = (round(float(ga[w]), 1), round(float(gb[w]), 1))
        if bad.any():
            rep.fail(f"{pn}: {e['why']}: {int(bad.sum())} of {len(ga)} rays miss the part or first hit it more than "
                     f"{e['max_depth']:g} mm behind the outermost hit; worst at {wp} ({'no hit' if miss[w] else f'{depth[w]:.1f} mm'})")
        else:
            sm = f"; {nseam} rays through seams under {COARSE:g} mm" if nseam else ""
            rep.ok(f"{pn}: {e['why']}: {len(ga)} rays, deepest first hit {np.nanmax(depth):.1f} mm behind the outermost (limit {e['max_depth']:g}){sm}")


def check_minimums(spec, meshes, rep, only=None):
    """MINIMUMS: the smallest features a 0.4 mm nozzle prints well, on the parts listed (a first print batch, 2026-11-24: module
    0.6 teeth came out wrong, 1.2 walls snapped when touched, Ø0.7 dots could not be seen). Three readings, all from
    the parts' meshes, none from a declared number:
      module  every gear in GEAR_GEOM (and every GEARS part listed must have one): read by gear_reading
      wall    local thickness (rays inward from surface samples), outside the gears' teeth, the marks' cuts and
              the declared exceptions: FAIL when more than `wall_frac` of the samples is thinner than `wall`
      mark    every MARK_GEOM cutter (the engraving's tool solid, in the part's STL frame) is cut from its part
              (none of it left as material, touching it) and each of its bodies (a digit) is at least `mark` long;
              every listed part that must be lined up (GEARS, "phased") needs a MARK_GEOM entry, None when MARKS
              says why it needs no mark feature (e.g. «any tooth»)"""
    mn = getattr(spec, "MINIMUMS", None)
    if not mn:
        return
    rep.head("13 minimums: printable features (gear module, walls, marks)")
    parts = [n for n in mn["parts"] if n in spec.PARTS and involves(only, n)]
    for n in sorted(set(mn["parts"]) - set(spec.PARTS)):
        rep.fail(f"MINIMUMS lists {n}, which is not in PARTS")
    m_min, w_min, k_min = mn.get("module", 1.0), mn.get("wall", 2.0), mn.get("mark", 3.0)
    gg = getattr(spec, "GEAR_GEOM", [])
    marks = getattr(spec, "MARK_GEOM", {})
    gear_parts = {x for p in getattr(spec, "GEARS", []) for x in p}
    teeth_zone = {}                                    # part -> [(origin, axis, half width, root radius)]
    for e in gg:
        n = e["part"]
        if n not in parts:
            continue
        got = gear_reading(meshes[n], e["origin"], e["axis"])
        label = f"{n} gear at {[round(float(v), 1) for v in e['origin']]}"
        if got is None or not got[0]:
            rep.fail(f"{label}: the plane through its origin normal to its axis cuts no teeth")
            continue
        z, m, rr, rt = got
        ax = np.asarray(e["axis"], float)
        teeth_zone.setdefault(n, []).append((np.asarray(e["origin"], float), ax / np.linalg.norm(ax),
                                             e.get("width", 3.0) / 2 + 0.3, rr - 0.3))
        if e.get("teeth") and z != e["teeth"]:
            rep.fail(f"{label}: read {z} teeth, GEAR_GEOM says {e['teeth']}: the plane misses this gear's teeth")
        elif m < m_min - 0.02:
            rep.fail(f"{label}: module {m:.2f} ({z} T, tip Ø{2 * rt:.1f}) < {m_min:.1f}: its teeth are {np.pi * m / 2:.2f} "
                     f"mm thick, {np.pi * m / 2 / 0.4:.1f} lines")
        else:
            rep.ok(f"{label}: module {m:.2f} ({z} T, tip Ø{2 * rt:.1f}) ≥ {m_min:.1f}")
    for n in sorted(gear_parts & set(parts) - set(teeth_zone)):
        if not any(e["part"] == n for e in gg):
            rep.fail(f"{n}: meshes (GEARS) but has no GEAR_GEOM entry: its module cannot be read")
    phased = {n for n, p in spec.PARTS.items() if p.get("phased")}
    cutters = {}
    for n in parts:
        if n not in marks:
            if n in gear_parts | phased:
                rep.fail(f"{n}: must be lined up but has no MARK_GEOM entry: give its mark's cutter, or None when MARKS "
                         f"says why it needs no mark feature")
            continue
        c = _mark_mesh(marks[n])
        if c is None:
            rep.ok(f"{n}: no mark feature ({getattr(spec, 'MARKS', {}).get(n, 'MARKS says nothing: say why')})")
            continue
        cutters[n] = c
        pm, cm = to_manifold(meshes[n]), to_manifold(c)
        left = overlap(pm, cm)
        if left > 0.01 * max(c.volume, 1e-6):
            rep.fail(f"{n}: {left:.2f} mm³ of its mark cutter is still material: the mark is not cut")
            continue
        if pm.min_gap(cm, 0.1) > 1e-3:
            rep.fail(f"{n}: its mark cutter does not reach the part's surface: no mark is cut")
            continue
        bodies = c.split(only_watertight=False)
        sizes = sorted(float(b.bounding_box_oriented.extents.max()) for b in bodies)
        if sizes[0] < k_min - 0.05:
            rep.fail(f"{n}: mark feature {sizes[0]:.1f} mm long ({len(bodies)} bodies, largest {sizes[-1]:.1f}) "
                     f"< {k_min:.1f}: it cannot be read on the print")
        else:
            rep.ok(f"{n}: mark cut, {len(bodies)} bodies, each ≥ {sizes[0]:.1f} mm (≥ {k_min:.1f})")
    exc = mn.get("except", [])
    frac_max = mn.get("wall_frac", 0.01)
    for n in parts:
        if spec.PARTS[n].get("hardware"):
            continue
        m = meshes[n]
        pts, t = wall_thickness(m, n=int(np.clip(m.area / 2, 2000, 20000)))
        keep = np.ones(len(pts), bool)
        for o, ax, hw, rr in teeth_zone.get(n, []):
            d = pts - o
            s = d @ ax
            keep &= ~((np.abs(s) <= hw) & (np.linalg.norm(d - np.outer(s, ax), axis=1) >= rr))
        if n in cutters:
            b = cutters[n].bounds
            keep &= ~np.all((pts >= b[0] - 0.6) & (pts <= b[1] + 0.6), axis=1)
        for e in exc:
            if e["part"] == n:
                b0, b1 = np.asarray(e["box"][0], float), np.asarray(e["box"][1], float)
                inside = np.all((pts >= b0) & (pts <= b1), axis=1)
                rep.info(f"{n}: {inside.mean():.1%} of its surface excepted from the wall minimum: {e['why']}")
                keep &= ~inside
        tk = t[keep]
        if not len(tk):
            rep.warn(f"{n}: every wall sample is excepted: no wall minimum checked")
            continue
        # The meshes checked are the coarse STLs (robotics_harness.cad.build.STL_TOL: chord deviation 0.05; fine 0.02): a round wall of exactly w_min
        # reads up to that much thinner from its facets. Samples thinner than w_min by no more than the deviation are a coarse WARN, not counted in wall_frac.
        dev = min(0.05, float(getattr(spec, "CHORD_DEV", 0.05)))
        thin = tk < w_min - dev
        soft = (tk < w_min) & ~thin
        if soft.any():
            rep.warn(f"{n}: {soft.mean():.1%} of its surface reads {w_min - tk[soft].min():.2f} mm or less under {w_min:.1f} mm "
                     f"(within the mesh's chord deviation {dev:.2f}: coarse, not counted)")
        where = pts[keep][thin]
        msg = (f"{n}: {thin.mean():.1%} of its surface (outside teeth and marks) thinner than {w_min:.1f} mm, thinnest "
               f"{tk.min():.2f}" + (f", e.g. at {where[np.argmin(tk[thin])].round(1).tolist()}" if thin.any() else ""))
        if thin.mean() > frac_max:
            rep.fail(msg + ": it snaps when handled")
        elif thin.any():
            rep.warn(msg + f" (≤ {frac_max:.0%}: edges or a few samples; look at it)")
        else:
            rep.ok(f"{n}: walls ≥ {w_min:.1f} mm outside teeth and marks (thinnest {tk.min():.2f})")


def check_seat_fit(spec, meshes, rep, only=None):
    """SEAT: two parts that are fixed to each other (a body on its base) touch with zero gap or not at all. CAD locks them
    when they interpenetrate over curved faces (the volume is shared, so nothing moves), but printed they ride on the high
    spots and rock (a shell resting on its base). The pair's overlap at MOTION[0], outside the `allow` boxes (a snap's
    hook in its rib: a designed interference), must be at most `max` (default 0.05 mm³); touching is fine."""
    seat = getattr(spec, "SEAT", [])
    if not seat:
        return
    rep.head("16 seat fit: fixed parts touch, they do not interpenetrate")
    motion = list(getattr(spec, "MOTION", [0]))
    for e in seat:
        a, b = e["pair"]
        if a not in spec.PARTS or b not in spec.PARTS or not involves(only, a, b):
            continue
        ms = placed(spec, meshes, motion[0], names={a, b})
        inter = ms[a] ^ ms[b]
        total = inter.volume()
        for lo, hi in e.get("allow", []):
            lo, hi = np.asarray(lo, float), np.asarray(hi, float)
            inter = inter - Manifold.cube(list(hi - lo)).translate(list(lo))
        left, mx = inter.volume(), e.get("max", 0.05)
        label = f"{a} × {b}"
        if left > mx:
            bb = np.asarray(inter.bounding_box()).reshape(2, 3)
            parts = sorted((p.volume() for p in inter.decompose()), reverse=True)
            rep.fail(f"{label}: fixed parts seated with negative clearance: printed, they ride on high spots: {left:.2f} mm³ shared "
                     f"outside the snap boxes (total {total:.2f}; limit {mx:g}; {len(parts)} regions, largest {parts[0]:.2f}; "
                     f"within {bb[0].round(1).tolist()}..{bb[1].round(1).tolist()})")
        else:
            rep.ok(f"{label}: {left:.3f} mm³ shared outside the snap boxes (≤ {mx:g}; total {total:.2f} in them)")


def _sphere_dirs(n):
    i = np.arange(n) + 0.5
    ph, th = np.arccos(1 - 2 * i / n), np.pi * (1 + 5 ** 0.5) * i
    return np.c_[np.cos(th) * np.sin(ph), np.sin(th) * np.sin(ph), np.cos(ph)]


def check_openings(spec, meshes, rep, only=None):
    """OPENINGS: every through-opening of a shell must have a function (a leg window, a lever slot...); LED_VISIBLE: an LED
    must be seen from outside along its axis. Four 0.4 mm lines is the smallest thing a print holds, so a hole nobody
    designed (a leftover cutter, a bore for something that is not there) is as much a FAIL as a missing one.
    Method (OPENINGS = {"parts": [...], "known": [{"name", "centre", "radius", "function"}], "step": 8, "rays": 1500}):
      1. the listed parts, placed at MOTION[0], are one mesh (a body on its base: the rim's big opening is closed);
      2. cavity points: a grid of `step` mm; a point is in a cavity when it is not in the material and 80 % of `rays`
         directions (a Fibonacci sphere) hit the mesh;
      3. a ray from a cavity point that escapes (hits nothing) goes through an opening; so does one whose first hit is a wall
         thinner than the nozzle (0.4 mm along the normal: the slicer drops it, e.g. a 0.3 mm dome) and that finds nothing
         behind it, cast again from the far side of that wall;
      4. the opening's place on an escaping ray: the last local minimum of the ray's distance to the mesh (the waist, found
         on a 400k-point surface sample, 1.5 mm steps); a waist narrower than COARSE (twice its distance to the walls)
         is a seam under the nozzle, not an opening; a thin wall's place is its hit;
      5. a waist inside a `known` sphere (centre, radius) is that opening; the others are clustered (3 mm linking; a cluster
         counts from `min_rays` (10) escaping rays or 3 rays through a thin wall) and each cluster is a FAIL with its centre, extent and the part it is nearest to.
    LED_VISIBLE = [{"part": "leds", "before": ["body"], "from": [x, y, z], "dir": [0, 1, 0], "why": "..."}]: the first hit of
    that ray over all the listed parts and `part` must be `part`."""
    op, leds = getattr(spec, "OPENINGS", None), getattr(spec, "LED_VISIBLE", [])
    if not op and not leds:
        return
    rep.head("17 openings: every opening has a function; LEDs are seen")
    motion = list(getattr(spec, "MOTION", [0]))
    pose = spec.poses(motion[0]) if hasattr(spec, "poses") else {}

    def placed_mesh(n):
        m = meshes[n].copy(); m.apply_transform(np.asarray(pose.get(n, np.eye(4)), float)); return m
    if op and involves(only, *op["parts"]):
        import scipy.sparse as sp
        import scipy.sparse.csgraph as cg
        from scipy.spatial import cKDTree
        pm = {n: placed_mesh(n) for n in op["parts"]}
        M = trimesh.util.concatenate(list(pm.values()))
        nz, nr = getattr(spec, "COARSE", COARSE), op.get("rays", 1500)
        D = _sphere_dirs(nr)
        step = op.get("step", 8.0)
        lo, hi = M.bounds
        axes = [np.arange(np.ceil((l + 2) / step) * step, h - 1, step) for l, h in zip(lo, hi)]      # multiples of step: symmetric about x = 0
        grid = np.stack(np.meshgrid(*axes, indexing="ij"), -1).reshape(-1, 3)
        grid = grid[~M.contains(grid)]
        waists, thin_pts, ncav = [], [], 0
        for P in grid:
            O, DD = np.tile(P, (nr, 1)), D
            loc, ri, ti = M.ray.intersects_location(O, DD, multiple_hits=False)
            if len(ri) / nr < 0.8:
                continue                                       # not inside a cavity
            ncav += 1
            esc = np.ones(nr, bool); esc[ri] = False
            waists.append((np.tile(P, (int(esc.sum()), 1)), DD[esc]))
            cos = np.abs(np.einsum("ij,ij->i", M.face_normals[ti], DD[ri]))
            ok = cos >= 0.5                                    # a grazing ray cannot tell a thin wall from a thick one
            o2 = loc[ok] + DD[ri][ok] * (nz / cos[ok] + 0.02)[:, None]
            l2, r2, _ = M.ray.intersects_location(o2, DD[ri][ok], multiple_hits=False)
            through = np.ones(len(o2), bool); through[r2] = False
            if through.any():                                  # and the wall there really is a thin one (inward along the normal, as wall_thickness):
                h, fi = loc[ok][through], ti[ok][through]      # not an edge, where the inward ray meets the next face at once
                n_ = M.face_normals[fi]
                l3, r3, _ = M.ray.intersects_location(h - n_ * 1e-3, -n_, multiple_hits=False)
                tt = np.full(len(h), np.inf); tt[r3] = np.linalg.norm(l3 - (h - n_ * 1e-3)[r3], axis=1)
                thin_pts += list(h[(tt >= 0.05) & (tt < nz)])
        # place the escaping rays: waist = last local minimum of the distance to the mesh along the ray
        CAP = 6.0                                     # a waist farther than this from every wall is no opening
        sam = trimesh.sample.sample_surface_even(M, 400000, seed=1)[0]
        kd = cKDTree(sam)
        pts = []
        if waists:
            Os = np.concatenate([w[0] for w in waists]); Ds = np.concatenate([w[1] for w in waists])
            ss = np.arange(0.0, float(np.linalg.norm(hi - lo)) + 5.0, 1.5)
            for a in range(0, len(Os), 4000):
                O_, D_ = Os[a:a + 4000], Ds[a:a + 4000]
                P = O_[:, None, :] + D_[:, None, :] * ss[None, :, None]
                d = kd.query(P.reshape(-1, 3), distance_upper_bound=CAP, workers=-1)[0].reshape(len(O_), -1)
                d = np.minimum(d, CAP)                        # far from every wall: flat, so the last strict descent is the waist
                dd = np.diff(d, axis=1)
                k = np.where(dd < 0, np.arange(dd.shape[1])[None, :] + 1, 0).max(1)
                dk = d[np.arange(len(O_)), k]
                good = (k > 0) & (2 * dk >= nz)               # k 0: no waist; a gap narrower than the nozzle's line is a seam, not an opening
                pts += list(P[np.arange(len(O_)), k][good])
        isthin = np.r_[np.zeros(len(pts), bool), np.ones(len(thin_pts), bool)]
        pts = np.array(pts + thin_pts).reshape(-1, 3)
        known = op.get("known", [])
        used = set()
        free = np.ones(len(pts), bool)
        for i, kn in enumerate(known):
            hit = np.linalg.norm(pts - np.asarray(kn["centre"], float), axis=1) <= kn["radius"]
            if hit.any():
                used.add(i)
            free &= ~hit
        left, lthin = pts[free], isthin[free]
        nclu = 0
        if len(left) >= 3:
            pr = cKDTree(left).query_pairs(3.0, output_type="ndarray")
            g = sp.coo_matrix((np.ones(len(pr)), (pr[:, 0], pr[:, 1])), shape=(len(left),) * 2)
            nc, lab = cg.connected_components(g, directed=False)
            for c in range(nc):
                q = left[lab == c]
                nth = int(lthin[lab == c].sum())
                if len(q) - nth < op.get("min_rays", 10) and nth < 3:
                    continue                                   # a few rays through a slit: a hole of Ø2 seen from 30 mm gives dozens
                nclu += 1
                ctr = q.mean(0); ext = q.max(0) - q.min(0)
                ap = 2 * float(np.median(M.nearest.on_surface(q[:200])[1]))       # exact distance to the walls at the waists: the aperture
                near = min(pm, key=lambda n: np.linalg.norm(trimesh.proximity.closest_point(pm[n], ctr[None])[0][0] - ctr))
                rep.fail(f"opening with no function: centre {ctr.round(1).tolist()}, extent {ext.round(1).tolist()} mm, aperture ~{ap:.1f} mm, {len(q)} rays ({nth} through walls under {nz:g}), "
                         f"in {near} (a hole nobody declared: add it to OPENINGS with its function, or close it)")
        for i, kn in enumerate(known):
            if i not in used:
                rep.warn(f"OPENINGS entry «{kn['name']}» {list(kn['centre'])} r {kn['radius']:g}: no ray found it open (stale entry?)")
        if not nclu:
            rep.ok(f"{' + '.join(pm)}: {len(grid)} grid points, {ncav} in cavities, {len(pts)} escaping rays ({len(thin_pts)} through walls under "
                   f"{nz:g}): all inside the {len(used)} declared openings of {len(known)}")
        else:
            rep.info(f"{' + '.join(pm)}: {ncav} cavity points, {len(pts)} escaping rays, {int(free.sum())} outside the declared openings")
    for e in leds:
        names = [e["part"]] + list(e.get("before", []))
        if any(n not in spec.PARTS for n in names) or not involves(only, *names):
            continue
        o, d = np.asarray(e["from"], float), np.asarray(e["dir"], float)
        d = d / np.linalg.norm(d)
        best = {}
        for n in names:
            loc, _, _ = placed_mesh(n).ray.intersects_location(o[None], d[None], multiple_hits=False)
            if len(loc):
                best[n] = float(np.linalg.norm(loc[0] - o))
        if not best:
            rep.fail(f"{e['part']}: {e['why']}: the ray from {e['from']} hits nothing")
            continue
        first = min(best, key=best.get)
        if first == e["part"]:
            rep.ok(f"{e['part']}: {e['why']}: the ray from {e['from']} along {e['dir']} hits it first ({best[first]:.1f} mm)")
        else:
            lp = f", {e['part']} at {best[e['part']]:.1f} mm" if e["part"] in best else ""
            rep.fail(f"{e['part']} hidden: {e['why']}: the ray from {e['from']} along {e['dir']} hits {first} first ({best[first]:.1f} mm{lp})")


def check_nozzle(spec, meshes, rep, only=None):
    """NOZZLE = {"min": 0.4, "area": 5.0, ...}: material thinner than the nozzle's line is not printed (a 0.3 mm dome: the
    slicer dropped it). Local thickness (inward ray from dense surface samples, 1 per `density` mm², default 0.25) under
    `min`: a connected region (samples with at least 6 thin neighbours within 1.8 spacings: an edge or a line of them is
    not a region; linked at 2.4 spacings) of more than `area` mm² is a FAIL, unless its samples are in a
    MINIMUMS["except"] box. A sheet's two faces both read thin, so the area is half the samples'. Samples under `skip`
    (0.05) are not counted: the inward ray meets the adjoining face at once, the sharp edge or a sliver, not a wall.
    Parts: `parts`, else every printed part of the spec (no hardware, no bench)."""
    nzl = getattr(spec, "NOZZLE", None)
    if nzl is None:
        return
    rep.head("18 nozzle: no region thinner than the nozzle's line")
    import scipy.sparse as sp
    import scipy.sparse.csgraph as cg
    from scipy.spatial import cKDTree
    tmin, amax, skip, dens = nzl.get("min", 0.4), nzl.get("area", 5.0), nzl.get("skip", 0.05), nzl.get("density", 0.25)
    sp_ = dens ** 0.5
    exc = (getattr(spec, "MINIMUMS", None) or {}).get("except", [])
    names = nzl.get("parts") or [n for n, p in spec.PARTS.items() if not p.get("hardware") and not p.get("bench")]
    for n in names:
        if n not in spec.PARTS or not involves(only, n):
            continue
        m = meshes[n]
        pts, t = wall_thickness(m, n=int(np.clip(m.area / dens, 2000, 400000)))
        thin = (t >= skip) & (t < tmin)
        for e in exc:
            if e["part"] == n:
                b0, b1 = np.asarray(e["box"][0], float), np.asarray(e["box"][1], float)
                thin &= ~np.all((pts >= b0) & (pts <= b1), axis=1)
        P, tt = pts[thin], t[thin]
        bad = 0
        if len(P) >= 6:
            tr = cKDTree(P)
            nb = np.array([len(x) - 1 for x in tr.query_ball_point(P, 1.8 * sp_)])
            keep = nb >= 6
            Q, tq = P[keep], tt[keep]
            if len(Q):
                pr = cKDTree(Q).query_pairs(2.4 * sp_, output_type="ndarray")
                g = sp.coo_matrix((np.ones(len(pr)), (pr[:, 0], pr[:, 1])), shape=(len(Q),) * 2)
                nc, lab = cg.connected_components(g, directed=False)
                for c in range(nc):
                    q = Q[lab == c]
                    area = len(q) * dens / 2
                    if area > amax:
                        bad += 1
                        rep.fail(f"{n}: {area:.0f} mm² thinner than the nozzle's {tmin:g} mm (thinnest {tq[lab == c].min():.2f}) at "
                                 f"{q.mean(0).round(1).tolist()}, extent {(q.max(0) - q.min(0)).round(1).tolist()}: the slicer drops it")
        if not bad:
            rep.ok(f"{n}: no region over {amax:g} mm² thinner than {tmin:g} mm")


BED_CHAMFER_SIZE = 0.4      # mm: cad/dfm.BED_CHAMFER (a first print batch: the first-layer flare jammed a gear train)
BED_CHAMFER_TOL = 0.1       # mm: the coarse STL's chord (0.05) and the low section's height above the bed (0.05)
BED_CHAMFER_Z = 0.05        # mm above the bed: the low section (the first layer's outline)
BED_CHAMFER_SHARE = 0.02    # share of the bed outline allowed under the inset (corner and chord samples)


def _section_poly(m, z):
    """The mesh's section at height z as one shapely (Multi)Polygon in x, y (None if the plane misses it)."""
    from shapely.ops import unary_union
    sec = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if sec is None:
        return None
    p2, _ = sec.to_2D(to_2D=np.eye(4), check=False)
    polys = list(p2.polygons_full)
    return unary_union(polys).buffer(0) if polys else None


def bed_inset(m, size=BED_CHAMFER_SIZE, z_low=BED_CHAMFER_Z, holes=True, step=0.05):
    """How far the outline just above the bed (z_low over the mesh's lowest point) sits inside the outline at
    size + z_low (above a chamfer of `size`): samples every `step` mm along the low outline (its holes too, unless
    holes=False), each one's distance to the upper outline, + inside it, - outside. Returns (insets, ring length)
    or None when a section is empty. A chamfered bed edge reads size - z_low; a square one reads about 0."""
    z0 = float(m.bounds[0][2])
    lo, hi = _section_poly(m, z0 + z_low), _section_poly(m, z0 + size + z_low)
    if lo is None or hi is None or lo.is_empty or hi.is_empty:
        return None
    rings = []
    for g in getattr(lo, "geoms", [lo]):
        rings.append(g.exterior)
        if holes:
            rings += list(g.interiors)
    out, length = [], 0.0
    bnd = hi.boundary
    for r in rings:
        n = max(8, int(r.length / step))
        length += r.length
        for k in range(n):
            p = r.interpolate(k * r.length / n)
            d = bnd.distance(p)
            out.append(d if hi.covers(p) else -d)
    return np.array(out), length


def check_bed_chamfer(spec, meshes, rep, only=None):
    """BED_CHAMFER = {"parts": [...], "size": 0.4, "holes": True}: every listed part, laid on the bed as PRINT_ORIENT
    says, has the edges of its bed face chamfered `size` (cad/dfm.bed_chamfer): the section BED_CHAMFER_Z above the bed
    must lie at least size - BED_CHAMFER_Z - BED_CHAMFER_TOL inside the section at size + BED_CHAMFER_Z, on all but
    BED_CHAMFER_SHARE of its outline (holes included unless "holes": False). Without BED_CHAMFER in the spec, the parts
    are every printed part in GEARS (gears and the cranks' journals: a first print batch, every bed-side gear face and journal
    needed sanding)."""
    bc = getattr(spec, "BED_CHAMFER", None)
    if bc is None:
        names = sorted({n for pair in getattr(spec, "GEARS", []) for n in pair})
        bc = {"parts": names, "size": BED_CHAMFER_SIZE}
        why = "default: the GEARS parts"
    else:
        why = "BED_CHAMFER"
    names = [n for n in bc.get("parts", []) if n in spec.PARTS and not spec.PARTS[n].get("hardware")
             and involves(only, n)]
    if not names:
        return
    size, holes = float(bc.get("size", BED_CHAMFER_SIZE)), bc.get("holes", True)
    need = size - BED_CHAMFER_Z - BED_CHAMFER_TOL
    rep.head(f"19 bed chamfer: bed-side edges chamfered {size:g} mm against the first-layer flare ({why})")
    orient = getattr(spec, "PRINT_ORIENT", {})
    for n in names:
        m = meshes[n].copy()
        if n in orient:
            m.apply_transform(orient[n])
        res = bed_inset(m, size, holes=holes)
        if res is None:
            rep.fail(f"{n}: no section {BED_CHAMFER_Z} or {size + BED_CHAMFER_Z:g} mm over the bed in its print orientation")
            continue
        ins, length = res
        short = float(np.mean(ins < need))
        msg = (f"{n}: bed outline inset min {ins.min():.2f}, median {np.median(ins):.2f} mm (needs {need:.2f}), "
               f"{short:.0%} of its {length:.0f} mm under it")
        if short > BED_CHAMFER_SHARE:
            rep.fail(f"{msg}: chamfer the bed face's edges {size:g} mm (cad/dfm.bed_chamfer), or the first layer's "
                     f"flare jams it (a first print batch)")
        else:
            rep.ok(msg)


def check_strength(spec, meshes, rep, only=None, fea=True):
    """Check 20 (`cad/strength.py`): snaps against their coupons, gear teeth at the motor's stall, a hand on every
    SECTION_MIN plane, FEA of the spec's junctions (skipped by --quick and --smoke). In the main process: gmsh does not
    survive a fork."""
    import robotics_harness.cad.strength as strength
    strength.check(spec, meshes, rep, only, fea=fea, spec_dir=os.path.dirname(SPEC_PATH or "."))


# ---------------------------------------------------------------- pictures

def check_scenarios(spec, meshes, rep, only=None):
    """Check 22 (`sim/scenarios.py`): behaviour scenarios, parts held by contact only. Skipped by --quick and
    --smoke."""
    import robotics_harness.sim.scenarios as scenarios
    scenarios.check(spec, meshes, rep, only, spec_dir=os.path.dirname(SPEC_PATH or "."))


def check_walk(spec, meshes, rep, only=None):
    """Check 21 (`sim/walk.py`): a spec with WALK walks a few seconds on a table in MuJoCo: forward speed and stride,
    tipping, the motor's torque margin, parts on the table besides the feet, parts touching between the sweep's poses.
    Skipped by --quick and --smoke (a sweep of its own, ~45 s on the Mac; GitHub Actions runs it on every push)."""
    import robotics_harness.sim.walk as walk
    walk.check(spec, meshes, rep, only, spec_dir=os.path.dirname(SPEC_PATH or "."))


def render(spec, meshes, outdir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(outdir, exist_ok=True)
    motion = list(getattr(spec, "MOTION", [0]))
    ms = placed(spec, meshes, motion[0])
    tri = {}
    for n, m in ms.items():
        mm = m.to_mesh()
        tri[n] = trimesh.Trimesh(mm.vert_properties[:, :3], mm.tri_verts, process=False)
    # assembly pictures in the house style (`core/figures.py`): correct depth order, outlines, words for directions;
    # the sections use the same colour per part
    import robotics_harness.core.figures as figures
    col = figures.colours(spec)
    figures.exploded(spec, meshes, os.path.join(outdir, "assembly.png"))
    figures.assembly_steps(spec, meshes, os.path.join(outdir, "assembly-steps.png"))
    for i, (o, nrm) in enumerate(getattr(spec, "SECTIONS", [])):
        fig, ax = plt.subplots(figsize=(8, 8))
        nrm = np.asarray(nrm, float) / np.linalg.norm(nrm)
        to2d = trimesh.geometry.plane_transform(origin=o, normal=nrm)
        for n, t in tri.items():
            s = t.section(plane_origin=o, plane_normal=nrm)
            if s is None:
                continue
            s.vertices = s.vertices - np.outer(s.vertices @ nrm - np.dot(o, nrm), nrm)   # snap onto the plane
            p2, _ = s.to_2D(to_2D=to2d)
            for poly in p2.polygons_full:
                xs, ys = poly.exterior.xy
                ax.fill(xs, ys, color=col[n], alpha=0.8, label=n)
                for hole in poly.interiors:
                    hx, hy = hole.xy
                    ax.fill(hx, hy, color="white")
        h, l = ax.get_legend_handles_labels()
        u = dict(zip(l, h))
        ax.legend(u.values(), u.keys(), fontsize=8)
        ax.set_aspect("equal")
        ax.set_title(f"section {i}: point {[round(float(v), 1) for v in o]}, normal {[round(float(v), 2) for v in nrm]}")
        fig.savefig(os.path.join(outdir, f"section-{i}.png"), dpi=110, bbox_inches="tight")
        plt.close(fig)


# ---------------------------------------------------------------- main

def shared(design_dir):
    """The project's shared CAD modules (cad/build.py `shared`)."""
    from robotics_harness.cad import build as B
    return B.shared(design_dir)


def stale(stl):
    """The sources an exported STL is out of date with: its design's build.py (the folder that holds its out/) and the
    project's shared CAD modules. Checks measure the parametric model through its export, so an export older than its
    model would measure a design that no longer exists (2026-11-20). With the export's stamp (<name>.sources.json,
    B.export) the contents are compared: a file rewritten unchanged (a checkout, a merge) is not a change (Spider-Bot,
    2026-12-20: a merge made all 59 STLs «older» and forced an 8-minute rebuild of identical parts). Without one, dates."""
    from robotics_harness.cad import build as B
    d = os.path.dirname(os.path.dirname(os.path.abspath(stl)))
    build = os.path.join(d, "build.py")
    if not os.path.exists(build):
        return []
    rec = B.stamped_sources(stl)
    if rec is not None:
        now = B.sources(d)
        return sorted([f for f, h in now.items() if rec.get(f) != h] + [f for f in rec if f not in now])
    t = os.path.getmtime(stl)
    return [os.path.relpath(f, d) for f in [build] + shared(d) if os.path.getmtime(f) > t]


def load_meshes(spec, path):
    """Every part's mesh: the STL its build.py exported (or an in-memory mesh). FAIL, before any check, if an STL is
    missing or older than the model it comes from: rebuild it with build.py."""
    base = os.path.dirname(os.path.abspath(path))
    bad = []
    for name, p in spec.PARTS.items():
        if "mesh" in p:
            continue
        f = os.path.join(base, p["stl"])
        if not os.path.exists(f):
            bad.append(f"{name}: {p['stl']} missing")
        elif stale(f):
            bad.append(f"{name}: {p['stl']} is older than {', '.join(stale(f))}")
    if bad:
        print("FAIL stale or missing STL (run build.py first):\n  " + "\n  ".join(bad))
        sys.exit(1)
    return {name: p["mesh"] if "mesh" in p else trimesh.load(os.path.join(base, p["stl"]), force="mesh")
            for name, p in spec.PARTS.items()}


def load_spec(path):
    path = os.path.abspath(path)
    sys.path.insert(0, os.path.dirname(path))
    s = importlib.util.spec_from_file_location("cad_spec", path)
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", help="write the full report here (default: .verify-last.txt next to the spec)")
    ap.add_argument("--full", action="store_true",
                    help="print the full report; by default only a summary is printed (verdict, FAILs, closest gaps)")
    ap.add_argument("--json", metavar="PATH", help="also write the report as data (for `cad/rounds.py`)")
    ap.add_argument("--render", metavar="DIR", help="write assembly.png and section-N.png here")
    ap.add_argument("--quick", action="store_true",
                    help="skip wall thickness, FEA, the walk and the scenarios; retention at the first step only")
    ap.add_argument("--smoke", action="store_true",
                    help="seconds: the rest pose only (first MOTION step, no sweep), no wall thickness, assembly, "
                         "access or print checks; the check after every small fix (always PARTIAL)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1,
                    help="processes for the motion check (default: all cores; 1 to run in one process)")
    ap.add_argument("--only", help="comma-separated parts or GROUPS names from the spec: check only what involves "
                                   "them (while iterating)")
    ap.add_argument("--no-cache", action="store_true",
                    help="ignore and do not write .cad_verify_cache.pkl")
    ap.add_argument("--per-pose", action="store_true",
                    help="no swept envelopes: every pair is computed at every motion step (the old mode)")
    args = ap.parse_args()
    only = set(args.only.split(",")) if args.only else None
    global SPEC_PATH, JOBS, SWEEP
    SPEC_PATH, JOBS, SWEEP = os.path.abspath(args.spec), max(1, args.jobs), not args.per_pose
    spec = load_spec(args.spec)
    if args.smoke:
        args.quick = True
        spec.MOTION = list(getattr(spec, "MOTION", [0]))[:1]
        if getattr(spec, "GEAR_MOTION", None) is not None:
            spec.GEAR_MOTION = list(spec.GEAR_MOTION)[:1]
        SWEEP = False
    meshes = load_meshes(spec, args.spec)
    cache_file = None if args.no_cache else load_cache(args.spec, meshes)
    rep = Report()
    groups = getattr(spec, "GROUPS", {})     # {"i7": ["drive-module", "chassis", ...]}: one interface's parts
    if only:
        only = set().union(*({*groups[o]} if o in groups else {o} for o in only))
    if only and only - set(spec.PARTS):
        sys.exit(f"--only: no such parts in the spec: {', '.join(sorted(only - set(spec.PARTS)))}")
    if args.smoke:
        rep.partial = True
        rep.lines.append("PARTIAL CHECK: smoke (rest pose only; no motion sweep, assembly, access or print checks)")
    elif args.quick:                # --quick alone: every part, but retention at the first motion step only
        rep.partial = True
        rep.lines.append("PARTIAL CHECK: quick (no wall thickness, FEA, walk or scenarios; retention at the first "
                         "motion step only)")
    if only:
        rep.partial = True
        rep.lines.append(f"PARTIAL CHECK: only what involves {', '.join(sorted(only))}. Run the full check before "
                         f"returning")
    try:
        run_checks(spec, meshes, rep, args, only)
    finally:
        if cache_file:              # even when a check crashes, keep what was computed
            save_cache(cache_file)
    txt = rep.text()
    full_path = args.out or os.path.join(os.path.dirname(SPEC_PATH), ".verify-last.txt")
    with open(full_path, "w") as f:
        f.write(txt)
    print(txt if args.full else rep.summary(full_path, n_gaps=3 if args.smoke else 5))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rep.to_dict(), f, indent=1, ensure_ascii=False)
    if args.render:
        render(spec, meshes, args.render)
    sys.exit(1 if rep.fails else 0)


CHILD_SECTIONS = ("retention", "print")       # run in a second process when JOBS > 1 (the other half: assembly, motion...)


def run_checks(spec, meshes, rep, args, only):
    """Every check, in its section order. With JOBS > 1 the CHILD_SECTIONS run in a forked process at the same time
    (each section writes its own report; they are joined in order, so the report is the same as in one process)."""
    smoke = getattr(args, "smoke", False)
    sections = [("integrity", lambda r: check_integrity(spec, meshes, r, args.quick, only)),
                ("motion", lambda r: check_motion(spec, meshes, r, only)),
                ("retention", lambda r: check_retention(spec, meshes, r, args.quick, only)),
                ("assembly", None if smoke else lambda r: check_assembly(spec, meshes, r)),
                ("print", None if smoke else lambda r: check_print(spec, meshes, r)),
                ("keep-out", lambda r: check_keep_out(spec, meshes, r, only)),
                ("access", None if smoke else lambda r: check_access(spec, meshes, r)),
                ("joints", lambda r: (check_joints(spec, meshes, r, only), check_min_sections(spec, meshes, r, only))),
                ("seats", lambda r: check_seats(spec, meshes, r, only)),
                ("keep-in", lambda r: check_keep_in(spec, meshes, r, only)),
                ("marks", lambda r: check_marks(spec, r, only)),
                ("minimums", lambda r: check_minimums(spec, meshes, r, only)),
                ("features", lambda r: check_features(spec, meshes, r, only)),
                ("closed", lambda r: check_closed(spec, meshes, r, only)),
                ("seat-fit", lambda r: check_seat_fit(spec, meshes, r, only)),
                ("openings", lambda r: check_openings(spec, meshes, r, only)),
                ("nozzle", lambda r: check_nozzle(spec, meshes, r, only)),
                ("bed-chamfer", lambda r: check_bed_chamfer(spec, meshes, r, only)),
                ("strength", lambda r: check_strength(spec, meshes, r, only, fea=not args.quick)),
                ("walk", None if args.quick else lambda r: check_walk(spec, meshes, r, only)),
                ("scenarios", None if args.quick else lambda r: check_scenarios(spec, meshes, r, only))]
    sections = [(lb, fn) for lb, fn in sections if fn is not None]

    def run(names):
        out = {}
        for lb, fn in sections:
            if lb not in names:
                continue
            r, t0 = Report(), time.perf_counter()
            fn(r)
            out[lb] = (r.lines, r.fails, r.warns)
            print(f"[{lb} {time.perf_counter() - t0:.0f} s]", file=sys.stderr, flush=True)
        return out

    # No fork (Windows): every section in this process, the same report, only slower
    child = ([lb for lb, _ in sections if lb in CHILD_SECTIONS] if JOBS > 1 and not smoke and hasattr(os, "fork")
             else [])
    res, pid, path = {}, None, None
    if child:
        import pickle
        import tempfile
        fd, path = tempfile.mkstemp(suffix=".cad_verify"); os.close(fd)
        pid = os.fork()
        if pid == 0:                                  # the child: its sections, pickled to `path`, then out
            try:
                with open(path, "wb") as f:
                    pickle.dump(run(child), f)
            except BaseException:                     # say why on stderr: the parent only sees an empty file
                import traceback
                traceback.print_exc()
            finally:
                os._exit(0)
    try:
        res.update(run([lb for lb, _ in sections if lb not in child]))
    finally:
        if pid:
            os.waitpid(pid, 0)
            import pickle
            try:
                with open(path, "rb") as f:
                    res.update(pickle.load(f))
            except (OSError, EOFError, pickle.UnpicklingError):
                rep.fail(f"the checks run in a second process ({', '.join(child)}) did not finish: run with --jobs 1")
            os.unlink(path)
    for lb, _ in sections:
        if lb in res and rep is not None:
            lines, fails, warns = res[lb]
            rep.lines += lines; rep.fails += fails; rep.warns += warns


if __name__ == "__main__":
    main()
