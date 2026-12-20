"""Strength of printed PLA parts: fast formulas first, linear FEA only where the shape beats them.

What broke or would not go together in the owner's hands, and the check that now catches it:

| Real failure | Check |
|---|---|
| A first print batch: a drive unit's 1.2 mm plates broke while the support came off | hand load on a section |
| A first print batch: a leg snapped at a tube -> rod junction, a 1.9 mm2 plane where the rod only butted the tube's rim | hand load on a section |
| A snap coupon: a slit tube would not go over its pin at 0.10-0.46 mm of interference a side; 0.05 went on | snap strain, calibrated |

Four checks, each a function here and one section of `cad/verify.py` check 20 «strength»:

- **Snaps** (`snap_check`): the bending strain of the flexing part as it passes the catch. Two shapes:
  `cantilever` (a finger or lip, Bayer: e = 1.5 t y / L2) and `c-ring` (a slit tube opening over a bead: e = t d /
  (2 R2), t the ring's radial thickness, R its mean radius, d the interference a side). The absolute value of either
  formula is rough; each kind is calibrated on its coupon, so the strain is compared with the strain of the largest
  step that went on (ok) and the smallest that did not (FAIL), both computed with the same formula. A snap with no
  coupon is held to the 2 % rule (cad-rules §3.2): FAIL over it, WARN under it (unmeasured). The 2 % rule alone
  would have passed a slit tube that did not go on (1.1 %): calibrate every new snap kind on a coupon.
- **Gear teeth** (`lewis_stress`): Lewis bending, s = W / (b m Y), with the stalled motor's torque through the train.
  Every tooth takes the largest mesh force of the train: with the other legs free, a stalled leg puts the whole
  torque through any one mesh.
- **Sections under a hand load** (`section_stress`): the thinnest planes a spec declares (`SECTION_MIN`) under a hand
  pushing at assembly or pulling a support off: `HAND` (a force at a lever), s = M / Z_min + F / A, Z_min the
  section's least modulus over every bending direction.
- **Linear FEA** (`fea_bend`, scikit-fem + gmsh, P1 tetrahedra): a junction the formulas cannot see (a rod running
  into a tilted tube, a cone blend), cut from the part's STEP between two planes, clamped on one and loaded on the
  other with the hand force across the axis. The worst principal stress (1 mm off both cut planes) and its direction.

Every stress is compared with the PLA strength **along its direction in the print**: in the layer plane the full
strength, across layers the interlayer strength, in between interpolated by cos2 of the angle to the print's up
axis (`allow`). PRINT_ORIENT in the spec says how each part lies; a part without one prints as its STL lies.
Verdict per item: FAIL when the safety factor is under 1 (it breaks), WARN under SF_TARGET, ok above.

    rh strength cad/robot/verify.py [--fea] [--only leg-0,crank-1]   # the strength report alone
    from robotics_harness.cad import strength; strength.snap_check("c-ring", interference=0.05, r_in=2.09, r_out=4.42)

Needs numpy and shapely; the FEA also scikit-fem and gmsh (pyproject.toml).
"""
import math
import os
import sys
import time
from dataclasses import dataclass

import numpy as np

# ---------------------------------------------------------------- material and loads


@dataclass(frozen=True)
class Value:
    value: float
    status: str        # "measured", "datasheet" or "assumed"
    source: str


# Default: a common PLA's technical data sheet (ISO 527 bars): X-Y 39 +- 2 MPa, Z 35 +- 3 MPa, E 2680 (X-Y) / 2160 (Z)
# MPa. A project with another material sets [material] strength_mpa in harness.toml.
from robotics_harness.core import config as _config  # noqa: E402
_mat = _config.get("material")
S_XY = Value(float(_mat.get("strength_mpa", 39.0)), "datasheet",
             f"{_mat.get('name', 'PLA')} data sheet, tensile strength X-Y (harness.toml [material])")
E_XY = Value(2680.0, "datasheet", "PLA data sheet, Young's modulus X-Y")
NU = Value(0.35, "assumed", "PLA, usual value")
# Across layers: the TDS's Z bar (35) is a well-fused best case; small parts of a few lines fuse worse, and the
# literature puts their interlayer strength at 50-80 % of the in-plane one. Half, until a layer coupon measures it.
LAYER_FACTOR = Value(0.5, "assumed", "interlayer / in-plane strength of small FDM PLA parts (literature 0.5-0.8); "
                                     "no coupon yet")
S_Z = S_XY.value * LAYER_FACTOR.value

SF_TARGET = 2.0      # WARN under it; FAIL under 1


@dataclass(frozen=True)
class Hand:
    force: float       # N
    lever: float       # mm from where the hand (or the pliers on a support) pushes to the section
    status: str
    source: str


# A fingertip pushing a part home, or pliers twisting a support off: 10 N at 5 mm. With it a first print batch's drive unit
# 1.2 mm plate breaks (SF 0.8) and its 2.0 mm replacement holds (SF 2.1), as they did; leg 3's 1.9 mm2 junction
# breaks six times over (SF 0.16) and the Ø4.7 rod that replaced it holds (tests/test_strength.py).
HAND = Hand(10.0, 5.0, "assumed", "calibrated on a first print batch: drive unit plates 1.2 broke, 2.0 held")


def allow(cos_up):
    """Strength (MPa) for a stress whose direction makes cos `cos_up` with the print's up axis: S_XY in the layer
    plane (0), S_Z across the layers (1), cos2 between."""
    c2 = min(1.0, float(cos_up) ** 2)
    return S_XY.value - (S_XY.value - S_Z) * c2


def print_up(orient=None):
    """The print's up axis (+z on the bed) in the part's own frame, for a PRINT_ORIENT 4x4 (None: as the STL lies)."""
    if orient is None:
        return np.array([0.0, 0.0, 1.0])
    R = np.asarray(orient, float)[:3, :3]
    up = R.T @ np.array([0.0, 0.0, 1.0])
    return up / np.linalg.norm(up)


def cos_to(direction, up):
    d = np.asarray(direction, float)
    return abs(float(d @ up) / np.linalg.norm(d))


def verdict(sf):
    return "fail" if sf < 1.0 else "warn" if sf < SF_TARGET else "ok"


# ---------------------------------------------------------------- snaps


def cantilever_strain(t, length, deflection):
    """Bayer's constant-section cantilever: peak bending strain at the root for a tip deflection (mm, mm, mm)."""
    return 1.5 * t * deflection / length ** 2


def cring_strain(r_in, r_out, interference):
    """A slit tube (a C-ring) whose bead of inner radius r_in opens by `interference` a side over a pin: the ring keeps
    its length, so its curvature changes by d / R2 and the outer fibre strains t d / (2 R2)."""
    t, R = r_out - r_in, (r_out + r_in) / 2
    return t * interference / (2 * R ** 2)


def strain(kind, **g):
    if kind == "cantilever":
        return cantilever_strain(g["t"], g["length"], g["deflection"])
    if kind == "c-ring":
        return cring_strain(g["r_in"], g["r_out"], g["interference"])
    raise ValueError(f"snap kind {kind!r}: cantilever or c-ring")


@dataclass(frozen=True)
class SnapCal:
    kind: str
    ok: dict           # the geometry of the largest step that went on (and came off, held)
    no: dict | None    # the smallest step that would not go on (None: none failed)
    cos_up: float      # how the coupon's bending stress lay in its print (0: in the layer plane)
    source: str

    @property
    def eps_ok(self):
        return strain(self.kind, **self.ok)

    @property
    def eps_no(self):
        return None if self.no is None else strain(self.kind, **self.no)


# Snap calibrations are the project's measurements: each project defines SNAP_CAL = {"<coupon>": SnapCal(...)} in its
# cad/fits.py, from a coupon that put the snap on at one step and failed at the next (templates/project/cad/fits.py
# has a worked example). The harness ships none: an uncalibrated snap is held to the 2 % rule.
SNAP_CAL = {}


def _project_cal(key):
    """SNAP_CAL from the project's cad/fits.py (import path: the project root)."""
    if key in SNAP_CAL:
        return SNAP_CAL[key]
    root = _config.project_root()
    if root not in sys.path:
        sys.path.insert(0, root)
    try:
        from cad import fits as _fits
    except ImportError as e:
        raise KeyError(f"snap calibration {key!r}: no cad/fits.py in {root} ({e})") from e
    cal = getattr(_fits, "SNAP_CAL", {})
    if key not in cal:
        raise KeyError(f"snap calibration {key!r} is not in cad/fits.py SNAP_CAL")
    return cal[key]
SNAP_RULE = Value(0.02, "assumed", "cad-rules §3.2: snap strain <= 2 % (no coupon)")


def snap_check(kind, cal=None, cos_up=0.0, **geom):
    """One snap: its strain against its coupon's (`cal`, a SNAP_CAL key) or the 2 % rule. The limits are derated by
    the layers: a snap bending across layers where its coupon bent in them gets allow(cos_up) / allow(coupon's) of the
    coupon's strain. Returns {"level", "eps", "ok", "no", "msg"}."""
    eps = strain(kind, **geom)
    if cal is None:             # the rule as written (no layer derating: nothing measured to derate from)
        lim = SNAP_RULE.value
        lvl = "fail" if eps > lim else "warn"
        across = "; it bends across the layers, where the rule was never tried" if cos_up > 0.7 else ""
        return {"level": lvl, "eps": eps, "ok": None, "no": lim,
                "msg": f"strain {eps:.2%} against the 2 % rule (cad-rules §3.2){across}: no coupon calibrates this "
                       f"snap, prove it on one"}
    c = _project_cal(cal)
    if c.kind != kind:
        raise ValueError(f"{cal} calibrates {c.kind}, not {kind}")
    k = allow(cos_up) / allow(c.cos_up)
    ok, no = c.eps_ok * k, None if c.eps_no is None else c.eps_no * k
    tol = 0.1 * ((no if no is not None else 2 * ok) - ok)      # a tenth of the untested gap: the robot's own round-off
    if no is not None and eps >= no:
        lvl, why = "fail", f"at or over {no:.2%}, the strain of the step that would not go on"
    elif eps <= ok + tol:
        lvl, why = "ok", f"within {ok:.2%}, the step that went on"
    else:
        lvl, why = "warn", (f"between {ok:.2%} (went on) and {no:.2%} (would not): untested" if no is not None
                            else f"over {ok:.2%}, the most a coupon put on: untested")
    return {"level": lvl, "eps": eps, "ok": ok, "no": no,
            "msg": f"strain {eps:.2%}: {why} ({c.source}{_derate_txt(cos_up, c.cos_up)})"}


def _derate_txt(cos_up, cos_cal):
    if abs(allow(cos_up) / allow(cos_cal) - 1) < 0.05:
        return ""
    return f"; limits x {allow(cos_up) / allow(cos_cal):.2f}: it bends {'across' if cos_up > cos_cal else 'along'} " \
           f"the layers more than its coupon"


# ---------------------------------------------------------------- gears

# Lewis form factor, 20 deg full-depth involute, load at the tip (Shigley, table 14-2; 10 and 11 teeth: the usual
# extension of that table)
LEWIS_Y = [(10, 0.201), (11, 0.226), (12, 0.245), (13, 0.261), (14, 0.277), (15, 0.290), (16, 0.296), (17, 0.303),
           (18, 0.309), (19, 0.314), (20, 0.322), (21, 0.328), (22, 0.331), (24, 0.337), (26, 0.346), (28, 0.353),
           (30, 0.359), (34, 0.371), (38, 0.384), (43, 0.397), (50, 0.409), (60, 0.422), (75, 0.435), (100, 0.447),
           (150, 0.460), (300, 0.472), (400, 0.480)]


def lewis_y(teeth):
    z = [a for a, _ in LEWIS_Y]
    if teeth < z[0]:
        raise ValueError(f"{teeth} teeth: Lewis table starts at {z[0]}")
    return float(np.interp(teeth, z, [b for _, b in LEWIS_Y]))


def lewis_stress(force, width, module, teeth):
    """Root bending stress (MPa) of a spur tooth carrying `force` (N) at its tip."""
    return force / (width * module * lewis_y(teeth))


def train_force(torque, gears, driver):
    """The largest tangential force (N) any mesh of a train carries with `torque` (N mm) on the driver.
    gears: [{"part", "teeth", "module", "ratio"}], ratio = the part's speed per crank turn (drive.RATIO), one entry per
    toothed face. Torque at a part = torque x ratio(driver) / ratio(part) (no losses: the worst case); force = torque at
    the part / its pitch radius."""
    rd = abs(next(g["ratio"] for g in gears if g["part"] == driver))
    worst = (0.0, None)
    for g in gears:
        if abs(g["ratio"]) < 1e-9:
            continue
        f = torque * rd / abs(g["ratio"]) / (g["module"] * g["teeth"] / 2)
        if f > worst[0]:
            worst = (f, g)
    return worst


# ---------------------------------------------------------------- sections


def _ring(c):
    """Area and first and second moments of a closed ring (shoelace), signed by its winding."""
    x, y = c[:-1, 0], c[:-1, 1]
    x1, y1 = c[1:, 0], c[1:, 1]
    cr = x * y1 - x1 * y
    a = cr.sum() / 2
    sx = ((x + x1) * cr).sum() / 6
    sy = ((y + y1) * cr).sum() / 6
    ixx = ((x * x + x * x1 + x1 * x1) * cr).sum() / 12      # integral of x2
    iyy = ((y * y + y * y1 + y1 * y1) * cr).sum() / 12
    ixy = ((x * y1 + 2 * x * y + 2 * x1 * y1 + x1 * y) * cr).sum() / 24
    return np.array([a, sx, sy, ixx, iyy, ixy])


def section_props(poly, n_dir=72):
    """A shapely polygon (holes allowed): area (mm2) and the least section modulus (mm3) over every in-plane bending
    direction, with that direction (unit 2D: the stress grows along it)."""
    from shapely.geometry.polygon import orient
    p = orient(poly, 1.0)
    m = _ring(np.asarray(p.exterior.coords)) + sum((_ring(np.asarray(r.coords)) for r in p.interiors), np.zeros(6))
    a = m[0]
    cx, cy = m[1] / a, m[2] / a
    J = np.array([[m[3] - a * cx * cx, m[5] - a * cx * cy], [m[5] - a * cx * cy, m[4] - a * cy * cy]])
    pts = np.asarray(p.exterior.coords) - [cx, cy]
    best = (np.inf, None)
    for th in np.linspace(0, np.pi, n_dir, endpoint=False):
        n = np.array([math.cos(th), math.sin(th)])
        c = np.abs(pts @ n).max()
        z = float(n @ J @ n / c) if c > 0 else np.inf
        if z < best[0]:
            best = (z, n)
    return {"area": float(a), "z_min": best[0], "dir": best[1]}


def section_stress(poly, hand=HAND):
    """Stress (MPa) of a section under the hand: the moment about its weakest direction plus the force as tension."""
    p = section_props(poly)
    return hand.force * hand.lever / p["z_min"] + hand.force / p["area"], p


def section_check(poly, cos_up, hand=HAND):
    """A section whose normal makes cos `cos_up` with the print's up axis (its bending stress runs along the normal)."""
    s, p = section_stress(poly, hand)
    a = allow(cos_up)
    sf = a / s
    return {"level": verdict(sf), "stress": s, "allow": a, "sf": sf, **p}


# ---------------------------------------------------------------- linear FEA


def fea_bend(step, origin, axis, s_load, s_fix, radius, force=HAND.force, size=0.5, directions=None):
    """Linear elastic FEA of a part's STEP cut to the cylinder of `radius` about `axis` through `origin`, between the
    planes s_load and s_fix along it: clamped on the s_fix cut, `force` (N) spread over the s_load cut, across the axis
    in each of `directions` (default: two perpendicular ones). P1 tetrahedra of `size` mm (0.5 is within 5 % of 0.4 on
    the leg junction). Returns the worst {"stress" (max principal, MPa), "dir" (its unit direction, part frame), "s",
    "at", "load_dir", "nodes", "seconds"}, skipping elements within 1 mm of either cut (the clamp is not real)."""
    import gmsh
    import skfem as fem
    from scipy.sparse.linalg import splu
    from skfem.helpers import sym_grad
    from skfem.models.elasticity import lame_parameters, linear_elasticity
    t0 = time.perf_counter()
    o, u = np.asarray(origin, float), np.asarray(axis, float)
    u = u / np.linalg.norm(u)
    gmsh.initialize(["", "-noenv"])
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        ents = gmsh.model.occ.importShapes(step)
        p0 = o + s_load * u
        cyl = gmsh.model.occ.addCylinder(*p0, *((s_fix - s_load) * u), radius)
        gmsh.model.occ.intersect(ents, [(3, cyl)])
        gmsh.model.occ.synchronize()
        gmsh.option.setNumber("Mesh.MeshSizeMax", size)
        gmsh.option.setNumber("Mesh.MeshSizeMin", size / 3)
        gmsh.model.mesh.generate(3)
        tags, xyz, _ = gmsh.model.mesh.getNodes()
        _, conn = gmsh.model.mesh.getElementsByType(4)
    finally:
        gmsh.finalize()
    P = xyz.reshape(-1, 3)
    pos = np.full(int(tags.max()) + 1, -1)
    pos[tags.astype(int)] = np.arange(len(tags))
    T = pos[conn.astype(int)].reshape(-1, 4)
    used = np.unique(T)
    remap = np.full(len(P), -1)
    remap[used] = np.arange(len(used))
    P, T = P[used], remap[T]
    if len(T) == 0:
        raise ValueError(f"FEA: the cut of {os.path.basename(step)} is empty (origin, axis, s or radius off the part)")
    m = fem.MeshTet(np.ascontiguousarray(P.T), np.ascontiguousarray(T.T))
    ib = fem.Basis(m, fem.ElementVector(fem.ElementTetP1()))
    lam, mu = lame_parameters(E_XY.value, NU.value)
    K = linear_elasticity(lam, mu).assemble(ib)
    s_of = lambda x: np.einsum("i...,i->...", x - o.reshape(3, *([1] * (x.ndim - 1))), u)
    fix = ib.get_dofs(lambda x: s_of(x) > s_fix - 0.05)
    load = ib.get_dofs(lambda x: s_of(x) < s_load + 0.05)
    if len(fix.flatten()) == 0 or len(load.flatten()) == 0:
        raise ValueError("FEA: no material on a cut plane (the part does not cross s_load or s_fix)")
    if directions is None:
        a = np.cross(u, [0, 0, 1.0]) if abs(u[2]) < 0.9 else np.cross(u, [1.0, 0, 0])
        a /= np.linalg.norm(a)
        directions = [a, np.cross(u, a)]
    D = fix.flatten()
    I = np.setdiff1d(np.arange(ib.N), D)
    lu = splu(K[I][:, I].tocsc())
    cen = P[T].mean(axis=1)
    sc = (cen - o) @ u
    keep = (sc > s_load + 1.0) & (sc < s_fix - 1.0)
    worst = None
    for d in directions:
        d = np.asarray(d, float) - (np.asarray(d, float) @ u) * u
        d /= np.linalg.norm(d)
        f = np.zeros(ib.N)
        for c in range(3):
            dofs = load.nodal[f"u^{c + 1}"]
            f[dofs] = force * d[c] / len(dofs)
        x = np.zeros(ib.N)
        x[I] = lu.solve(f[I])
        eps = sym_grad(ib.interpolate(x))
        tr = eps[0, 0] + eps[1, 1] + eps[2, 2]
        sig = 2 * mu * eps + lam * np.einsum("ij,...->ij...", np.eye(3), tr)
        S = np.moveaxis(np.asarray(sig).mean(axis=-1), -1, 0)
        w, v = np.linalg.eigh(S)
        s1 = np.where(keep, w[:, -1], -np.inf)
        k = int(np.argmax(s1))
        if worst is None or s1[k] > worst["stress"]:
            worst = {"stress": float(s1[k]), "dir": v[k][:, -1], "s": float(sc[k]), "at": cen[k], "load_dir": d}
    worst.update(nodes=len(P), seconds=time.perf_counter() - t0)
    return worst


# ---------------------------------------------------------------- the check (`cad/verify.py`, check 20)


def worst_sections(meshes, secs, orient, inv=lambda names: True, hand=HAND):
    """{(part, why): (section_check result, s, cos to the print's up)}: the weakest plane of every SECTION_MIN entry
    under `hand` (the assembly hand by default; a behaviour scenario's contact force in check 22)."""
    from shapely.geometry import Point
    worst = {}
    for e in secs:
        if not inv([e["part"]]) or e["part"] not in meshes:
            continue
        o, ax = np.asarray(e["origin"], float), np.asarray(e["axis"], float)
        ax = ax / np.linalg.norm(ax)
        c = cos_to(ax, print_up(orient.get(e["part"])))
        for sv in np.arange(e["s0"], e["s1"] + 1e-9, e.get("step", 0.25)):
            pt = o + sv * ax
            sec = meshes[e["part"]].section(plane_origin=pt, plane_normal=ax)
            if sec is None:
                continue
            p2, Tm = sec.to_2D()
            q = np.linalg.solve(Tm, np.append(pt, 1.0))[:2]
            gs = list(p2.polygons_full)
            if not gs:
                continue
            poly = min(gs, key=lambda gg: gg.distance(Point(q)))
            r = section_check(poly, c, hand)
            k = (e["part"], e.get("why", ""))
            if k not in worst or r["sf"] < worst[k][0]["sf"]:
                worst[k] = (r, sv, c)
    return worst


def check(spec, meshes, rep, only=None, fea=True, spec_dir="."):
    """STRENGTH in a spec (all optional):
        STRENGTH = {
          "snaps": [{"name": "leg snap", "parts": [...], "kind": "c-ring", "cal": "c1", "cos_up": 0.0,
                     "geom": {"r_in": .., "r_out": .., "interference": ..}, "why": ".."}],
          "gears": {"torque": Value (N mm, the stalled motor), "driver": "pinion", "ratio": {part: speed per crank turn},
                    "module": 1.0, "normal_torque": Value (optional, what walking needs)},   # teeth and width: GEAR_GEOM
          "hand": True,                                   # HAND on every SECTION_MIN entry (default when SECTION_MIN exists)
          "orient": {part: 4x4},                          # how a part lies on the bed, where PRINT_ORIENT does not say
          "fea": [{"part": "leg-0", "step": "out/leg-0.step", "origin": [..], "axis": [..], "s_load": 0.0, "s_fix": 14.0,
                   "radius": 6.0, "why": ".."}]}
    `fea` False (cad_verify --quick or --smoke) skips the FEA with a line saying so."""
    st = getattr(spec, "STRENGTH", None)
    secs = getattr(spec, "SECTION_MIN", [])
    if st is None and not secs:
        return
    st = st or {}
    orient = {**getattr(spec, "PRINT_ORIENT", {}), **st.get("orient", {})}
    inv = lambda names: only is None or any(n in only for n in names)
    rep.head(f"20 strength: snaps against their coupons, gear teeth at the motor's stall, sections and junctions under "
             f"a hand ({HAND.force:g} N at {HAND.lever:g} mm); PLA {S_XY.value:g} MPa in the layers, {S_Z:g} across "
             f"(assumed x{LAYER_FACTOR.value:g}); SF >= {SF_TARGET:g}")
    lv = {"ok": rep.ok, "warn": rep.warn, "fail": rep.fail}
    for sn in st.get("snaps", []):
        if not inv(sn["parts"]):
            continue
        r = snap_check(sn["kind"], sn.get("cal"), sn.get("cos_up", 0.0), **sn["geom"])
        lv[r["level"]](f"snap {sn['name']} ({', '.join(sn['parts'][:2])}{'…' if len(sn['parts']) > 2 else ''}): "
                       f"{r['msg']}{'; ' + sn['why'] if sn.get('why') else ''}")
    g = st.get("gears")
    geom = [e for e in getattr(spec, "GEAR_GEOM", []) if e["part"] in g["ratio"]] if g else []
    if geom:
        mod = g.get("module", 1.0)
        train = [{"part": e["part"], "teeth": e["teeth"], "module": mod, "ratio": g["ratio"][e["part"]]} for e in geom]
        T = g["torque"]
        W, at = train_force(T.value, train, g["driver"])
        rep.info(f"stalled motor {T.value:.0f} N mm ({T.source}): largest mesh force {W:.1f} N, at {at['part']} "
                 f"({at['teeth']} teeth); every tooth is checked at it")
        rows = {}                                   # gears alike (teeth, width, layers) share one line
        for e in geom:
            if not inv([e["part"]]):
                continue
            s = lewis_stress(W, e["width"], mod, e["teeth"])
            up = print_up(orient.get(e["part"]))
            c = math.sqrt(max(0.0, 1 - cos_to(e["axis"], up) ** 2))      # tooth bending stress lies across the axis
            key = (e["teeth"], round(e["width"], 2), round(allow(c), 1))
            if e["part"] not in rows.setdefault(key, (s, allow(c), c, []))[3]:
                rows[key][3].append(e["part"])
        for (z, w, _), (s, a, c, parts) in rows.items():
            sf = a / s
            msg = (f"gear {', '.join(parts)} ({z} teeth, {w:.2f} wide): Lewis {s:.1f} MPa at the stall, "
                   f"allow {a:.0f} ({'in the layers' if c < 0.2 else 'across layers'}), SF {sf:.2f}")
            if g.get("normal_torque") is not None:
                msg += f"; walking ({g['normal_torque'].value:.0f} N mm) SF {sf * T.value / g['normal_torque'].value:.0f}"
            lv[verdict(sf)](msg + (": a stalled leg can break these teeth" if sf < 1 else
                                   ": only a stall comes near it, walking stays far below" if sf < SF_TARGET else ""))
    if secs and st.get("hand", True):
        for (part, why), (r, sv, c) in worst_sections(meshes, secs, orient, inv).items():
            lv[r["level"]](f"section {part} at s {sv:.2f} ({why}): {r['area']:.1f} mm2, Z {r['z_min']:.1f} mm3, "
                           f"{r['stress']:.1f} MPa under the hand, allow {r['allow']:.0f}"
                           f"{' (across layers)' if c > 0.7 else ''}, SF {r['sf']:.1f}")
    for fe in st.get("fea", []):
        if not inv([fe["part"]]):
            continue
        if not fea:
            rep.info(f"FEA {fe['part']} skipped (--quick / --smoke): the full check runs it")
            continue
        step = fe["step"] if os.path.isabs(fe["step"]) else os.path.join(spec_dir, fe["step"])
        if not os.path.exists(step):
            rep.fail(f"FEA {fe['part']}: {fe['step']} missing (build.py writes it)")
            continue
        try:
            r = fea_bend(step, fe["origin"], fe["axis"], fe["s_load"], fe["s_fix"], fe["radius"],
                         size=fe.get("size", 0.5))
        except Exception as ex:        # a mesh that will not cut or mesh is a finding, not a crash of the whole check
            rep.fail(f"FEA {fe['part']}: {type(ex).__name__}: {ex}")
            continue
        c = cos_to(r["dir"], print_up(orient.get(fe["part"])))
        a = allow(c)
        sf = a / r["stress"]
        lv[verdict(sf)](f"FEA {fe['part']} ({fe.get('why', '')}): {r['stress']:.1f} MPa max principal at s {r['s']:.1f} "
                        f"under {HAND.force:g} N across the axis, allow {a:.0f} (cos {c:.2f} to the print's up), SF "
                        f"{sf:.1f}; {r['nodes']} nodes, {r['seconds']:.0f} s")


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--fea", action="store_true", help="also run the FEA entries (seconds per junction)")
    ap.add_argument("--only", help="comma-separated parts")
    args = ap.parse_args()
    import robotics_harness.cad.verify as CV
    spec = CV.load_spec(args.spec)
    meshes = CV.load_meshes(spec, args.spec)
    rep = CV.Report()
    check(spec, meshes, rep, set(args.only.split(",")) if args.only else None, fea=args.fea,
          spec_dir=os.path.dirname(os.path.abspath(args.spec)))
    print(rep.text())
    sys.exit(1 if rep.fails else 0)


if __name__ == "__main__":
    main()
