"""Helpers for spec files, geometry, the report and part placement: what every check uses."""
import hashlib
import itertools
import re

import numpy as np
import trimesh
from manifold3d import Manifold, Mesh

from robotics_harness.cad import checks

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

    def head(self, name, note=""):
        """Start a check's section: its name in `cad/checks.py` (any other title is written as it is)."""
        self.lines += ["", f"== {checks.heading(name, note) if name in checks.BY_NAME else name}"]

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

    @staticmethod
    def section(line):
        """The check a «== ...» line starts: its name, without the number reports before 0.12.0 carried."""
        return re.sub(r"^\d+b?\s+", "", re.split(r"[:(]", line[3:])[0].strip()).split()[0]

    def to_dict(self):
        """The report as data, for `cad/rounds.py`: the verdict, and per check its ok / WARN / FAIL counts and lines."""
        found, sec = {}, None
        for ln in self.lines:
            if ln.startswith("== "):
                sec = found.setdefault(self.section(ln), {"ok": 0, "warn": 0, "fail": 0, "fails": [], "warns": []})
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
                "checks": found, "fail_lines": [ln.strip()[6:] for ln in self.lines if ln.startswith("  FAIL")],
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

def in_box(pts, box):
    """Which points lie in a box ((x0, y0, z0), (x1, y1, z1))."""
    b0, b1 = np.asarray(box[0], float), np.asarray(box[1], float)
    return np.all((pts >= b0) & (pts <= b1), axis=1)

def wall_exceptions(spec, part):
    """The MINIMUMS["except"] entries of a part: where a thin wall is meant (a snap finger), in the part's STL frame."""
    return [e for e in (getattr(spec, "MINIMUMS", None) or {}).get("except", []) if e["part"] == part]

def in_teeth(pts, zones):
    """Which points lie on a gear's teeth: zones is [(origin, axis, half width, root radius)]."""
    hit = np.zeros(len(pts), bool)
    for o, ax, hw, rr in zones:
        d = pts - o
        s = d @ ax
        hit |= (np.abs(s) <= hw) & (np.linalg.norm(d - np.outer(s, ax), axis=1) >= rr)
    return hit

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

def static_parts(spec):
    """Parts that do not move over MOTION (and are not bench jigs): the default KEEP_IN parts list."""
    motion = list(getattr(spec, "MOTION", [0]))
    P = [poses_at(spec, t) for t in motion]
    return [n for n, p in spec.PARTS.items() if not p.get("bench") and
            all(np.allclose(Pt[n], P[0][n], atol=1e-6) for Pt in P[1:])]
