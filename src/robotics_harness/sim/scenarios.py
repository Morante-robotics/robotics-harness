"""Behaviour scenarios (check «scenarios», `rh sim`): what parts do under the loads of use, in MuJoCo, held by contact only.

    rh sim cad/robot/verify.py [--only <scenario>] [--json out.json]

The walk gate (check «walk») holds the mechanism with ideal joints: it can say whether the robot walks, not whether a
part stays where the design puts it. A scenario takes that assumption away. Its free parts are bodies held only by
their contacts with the parts around them (convex hulls of the real STLs, `sim/mjcf.py` `hulls`), and the scenario
loads them as use does: gravity in any direction (on its side, upside down), a push at a point, the shaking of the
walk, or the walk itself with its legs released from their ideal guide. Contact is modelled where it happens: each part is
cut to the patch its neighbour meets, and only that patch is decomposed and touches it. It answers the questions
coupons used to:
does it sit, does it stay put, does it come off, does the leg spin. A coupon is left for what depends on the print
itself (rules/cad.md «Coupons», `why_print`).

    SIM = {"scenarios": [
        {"name": "block upside down", "why": "the cap holds the block",
         "free": ["block"],                       # bodies held by contact only
         "ground": ["frame", "cap"],              # optional: default every part within ZONE of a free part
         "gravity": [0, 0, 1],                    # its direction in the robot frame (default [0, 0, -1])
         "push": [{"part": "block", "N": [2, 0, 0], "at": [0, 0, 5]}],   # optional, ramped in, held
         "shake": {"axis": [1, 0, 0], "hz": 6, "mm": 0.3},              # optional: the ground shaken
         "seconds": 1.0,
         "limit": {"move_mm": 0.5, "turn_deg": 3}},                     # while it settles and while loaded
        {"name": "legs guided while walking", "why": "the guide holds each leg's line through its pivot",
         "walk": {"release": ["leg-0", ...], "guides": {"leg-0": ["guide-0"], ...}, "pin_mm": 3,
                  "pin_tilt": {"leg-0": {"axis": [1, 0, 0], "deg": 11}},   # optional, below
                  "in_air": False},           # guides: one list for every leg, or each leg its own
         "seconds": 3.0, "limit": {"turn_deg": 10},
         "accepted": {"leg-3": "<the owner's reason and date>"}}],   # a part past its limit the owner accepts: WARN
     "refine": 3}                                 # finer decompositions tried before «not evaluated» (mjcf.REFINE,
                                                  # then cells of TILE_MM)

A released leg turns about its crank pin like a hinge, `pin_mm` long. A leg whose line leaves the crank's plane has to
tilt on its pin too, and a hinge would jam it: `pin_tilt` gives that leg a ball, with the tilt its bore leaves free,
measured on the parts (`deg`, from the bore's `axis`, robot frame at the leg's pose0). Tilting past it FAILS.

A hold scenario FAILS when a free part settles away from its designed place or moves or turns past its limit under
the load (past ESCAPE_MM it «comes off»). A walk scenario FAILS when a released leg's line leaves its pivot by more
than `turn_deg`, or the crank stops turning. Before any of it, each contact patch is measured: where its hulls
stand out of the real surface by more than `tol_mm` (default half of `move_mm`, else 0.2 mm) they are refined;
still too coarse, the scenario is «not evaluated» (WARN): its question goes to a coupon (`why_print: not_evaluated`).
The largest contact force at each pair is kept in out/scenarios.json for the strength check.
"""
import json
import os
import sys
import time
from types import SimpleNamespace

import numpy as np
import trimesh

from robotics_harness.cad import checks
from robotics_harness.sim import mjcf as MX

ESCAPE_MM = 5.0          # a free part this far from where it settled has come off
SETTLE_S = 0.3           # gravity alone first: where the part comes to rest is its seat
RAMP_S = 0.1             # a push is ramped in over this
ZONE = 1.0               # mm: a contact zone reaches this far past the allowed movement
INTERFERE_MM = 0.02      # a designed contact overlapping more than this at the design pose is a thread or a press fit
LOST_MM = 1.0            # a released leg this deep in a guide it clears as designed: the solver lost the contact
BUDGET_S = 600.0         # a scenario that would run longer stops: «not evaluated (too slow)», never an hour's wait
NEAR_PTS = 3000          # points sampled on the other part's patch: where contact can happen
LARGE_MM = 48.0          # a patch larger than this skips the finer whole decompositions and goes to cells
TILE_MM = 6.0            # the last refinement: a patch cut into cells this size, each decomposed on its own
SWEEP_PAD = 3.0          # mm more round a released leg's swept contact: it may leave its ideal line by that much
TOL_MM = 0.2             # the contact error allowed when the limit gives no movement
SAMPLES = 4000           # points sampled on a part's hulls to measure their error near a contact
STEEL = 7.85e-3          # g/mm³: a bought part with no mass given is steel (screws, pins)


# ---------------------------------------------------------------- the spec
def validate(sim, parts, walk=None):
    """Errors in the SIM block, as text."""
    err = []
    if not isinstance(sim, dict) or not isinstance(sim.get("scenarios"), list):
        return ['SIM: {"scenarios": [...]}']
    seen = set()
    for i, sc in enumerate(sim["scenarios"]):
        n = sc.get("name") or f"#{i}"
        if not sc.get("name") or n in seen:
            err.append(f"SIM scenario {i}: a unique name")
        seen.add(n)
        lim = sc.get("limit") or {}
        if "walk" in sc:
            w = sc["walk"]
            if walk is None:
                err.append(f"SIM {n}: a walk scenario needs the spec's WALK")
                continue
            for leg in w.get("release", []):
                if leg not in walk.get("legs", {}):
                    err.append(f"SIM {n}: {leg!r} is not a WALK leg")
            if not w.get("release") or not w.get("guides"):
                err.append(f"SIM {n}: walk needs release (legs) and guides (parts)")
            for leg, t in w.get("pin_tilt", {}).items():
                if leg not in w.get("release", []) or not isinstance(t, dict) or not t.get("deg") or \
                        len(t.get("axis", [])) != 3:
                    err.append(f"SIM {n}: pin_tilt {leg!r}: a released leg, with its bore's axis and the free tilt deg")
            if "turn_deg" not in lim:
                err.append(f"SIM {n}: limit.turn_deg (how far a leg's line may leave its pivot)")
        else:
            if not sc.get("free"):
                err.append(f"SIM {n}: free (the parts held by contact only)")
            if "move_mm" not in lim or "turn_deg" not in lim:
                err.append(f"SIM {n}: limit.move_mm and limit.turn_deg")
        for p, why in (sc.get("accepted") or {}).items():
            if p not in set(sc.get("free", [])) | set(sc.get("walk", {}).get("release", [])):
                err.append(f"SIM {n}: accepted {p!r} is not one of the scenario's free parts or released legs")
            if not str(why).strip():
                err.append(f"SIM {n}: accepted {p!r} needs the owner's reason")
        for p in list(sc.get("free", [])) + list(sc.get("ground", [])) + guide_parts(sc.get("walk", {})):
            if p not in parts:
                err.append(f"SIM {n}: {p!r} is not a part")
    return err


def guides_of(walk, leg):
    g = walk.get("guides", [])
    return list(g.get(leg, [])) if isinstance(g, dict) else list(g)


def guide_parts(walk):
    g = walk.get("guides", [])
    return sorted({p for v in g.values() for p in v}) if isinstance(g, dict) else list(g)


def tol_of(sc):
    lim = sc.get("limit", {})
    return float(sc.get("tol_mm", lim["move_mm"] / 2 if "move_mm" in lim else TOL_MM))


def grams(name, mesh, spec):
    """(grams, source) of a free part: SIM["mass"], else the walk model's masses (sliced plates, datasheets), else
    its volume in the project's material (steel for a bought part)."""
    sim = getattr(spec, "SIM", {})
    if name in sim.get("mass", {}):
        g, src = sim["mass"][name]
        return float(g), src
    if hasattr(spec, "WALK"):
        g, _, src = MX.part_mass(name, mesh, spec)
        return g, src
    vol = abs(mesh.volume) if mesh.is_volume else mesh.convex_hull.volume
    if spec.PARTS.get(name, {}).get("hardware"):
        return vol * STEEL, "estimated: volume x steel"
    return vol * MX.RHO_PLA.value, f"estimated: volume x {MX.RHO_PLA.value * 1e3:.2f} g/cm³ (solid)"


# ---------------------------------------------------------------- contact patches, and how close they are
def crop(mesh, lo, hi):
    """The part of `mesh` inside the box lo..hi, capped closed (None if nothing is inside); separate bodies are cut
    one by one and stay separate."""
    if mesh.body_count > 1:
        bits = [c for c in (crop(b, lo, hi) for b in mesh.split(only_watertight=False)) if c is not None]
        return trimesh.util.concatenate(bits) if bits else None
    m = mesh
    for ax in range(3):
        for sign, v in ((1.0, lo[ax]), (-1.0, hi[ax])):
            if (m.bounds[0][ax] >= v) if sign > 0 else (m.bounds[1][ax] <= v):
                continue
            nrm, o = np.zeros(3), np.zeros(3)
            nrm[ax], o[ax] = sign, v
            m = m.slice_plane(o, nrm, cap=True)
            if m is None or not len(m.faces):
                return None
    return MX.tidy(m)


def box_of(points, pad):
    p = np.asarray(points, float)
    return p.min(axis=0) - pad, p.max(axis=0) + pad


def patch_error(patch, hl, near=None, reach=None, n=SAMPLES, seed=0):
    """How far a patch's hulls stand out of its real surface (mm, 99th percentile of points sampled on the hulls).
    Only points outside the part count: faces where two convex pieces meet lie inside it, and are no error. With
    `near` (the other part's points, in this patch's frame, over the motion) only hull points within `reach` of them
    count: an error where nothing can touch is no error."""
    hm = [trimesh.Trimesh(V, F, process=False) for V, F in hl]
    area = np.array([h.area for h in hm])
    if not len(hm) or area.sum() <= 0:
        return 0.0
    rng = np.random.default_rng(seed)
    pts = np.vstack([trimesh.sample.sample_surface(h, max(8, int(n * a / area.sum())),
                                                   seed=int(rng.integers(1 << 30)))[0] for h, a in zip(hm, area)])
    if near is not None:
        from scipy.spatial import cKDTree
        d0, _ = cKDTree(near).query(pts, distance_upper_bound=reach)
        pts = pts[np.isfinite(d0)]
        if not len(pts):
            return 0.0
    if patch.is_watertight:
        d = np.maximum(0.0, -trimesh.proximity.ProximityQuery(patch).signed_distance(pts))   # + inside
    else:                                # not closed: inside is unknown, every distance counts (stricter)
        _, d, _ = trimesh.proximity.closest_point(patch, pts)
    return float(np.percentile(d, 99))


def neighbours(meshes, free, zone):
    """Parts whose bounding box comes within `zone` of a free part's."""
    out = set()
    for f in free:
        lo, hi = meshes[f].bounds
        for n, m in meshes.items():
            if n in free:
                continue
            l2, h2 = m.bounds
            if np.all(l2 <= hi + zone) and np.all(h2 >= lo - zone):
                out.add(n)
    return sorted(out)


def leg_sweep(spec, legs, n=24):
    """{leg: [(R, p mm)]}: each leg's body (origin at its pivot, posed frame) relative to the chassis over a crank turn,
    from the walk's own ideal kinematics (mjcf.qpos_at): where its guide meets it as it slides and swings."""
    import mujoco
    md = MX.build(spec, None, geoms=False)
    model = mujoco.MjModel.from_xml_string(md.xml)
    data = mujoco.MjData(model)
    ich = model.body("chassis").id
    out = {leg: [] for leg in legs}
    for th in np.linspace(0, 2 * np.pi, n, endpoint=False):
        data.qpos[:] = MX.qpos_at(model, spec, th)
        mujoco.mj_kinematics(model, data)
        Rc, pc = data.xmat[ich].reshape(3, 3), data.xpos[ich]
        for leg in legs:
            b = model.body(leg).id
            out[leg].append((Rc.T @ data.xmat[b].reshape(3, 3), Rc.T @ (data.xpos[b] - pc) / MX.MM))
    return out


def _surface(m, n=NEAR_PTS):
    p, _ = trimesh.sample.sample_surface(m, n, seed=1)
    return np.vstack([p, m.vertices])


def patches_for(pairs, posed, zone, sweep=None, pivots=None):
    """{(part, other): {"mesh", "near", "motion"}}: each part cut down to where the other meets it; `near` the other's
    surface points in this part's frame over the motion (where contact can happen); `motion` [(R, t)] taking this
    part's frame to the robot's (x R^T + t). Without `sweep` the other's box (parts that only shake in their play);
    with it, a released leg against its guide over the whole crank turn."""
    out = {}
    still = [(np.eye(3), np.zeros(3))]
    for a, b in pairs:
        A, B = posed(a), posed(b)
        if sweep and a in sweep:
            P = pivots[a]
            seen = np.vstack([(B.vertices - p) @ R + P for R, p in sweep[a]])
            pa = crop(A, *box_of(seen, zone))
            if pa is None:
                continue
            swept = np.vstack([(pa.vertices - P) @ R.T + p for R, p in sweep[a]])
            pb = crop(B, *box_of(swept, zone))
            if pb is None:
                continue
            sa, sb = _surface(pa), _surface(pb)
            motion = [(R, p - R @ P) for R, p in sweep[a]]
            near_a = np.vstack([(sb - t) @ R for R, t in motion])
            near_b = np.vstack([sa @ R.T + t for R, t in motion])
        else:
            pa = crop(A, *box_of(B.bounds, zone))
            if pa is None:
                continue
            pb = crop(B, *box_of(pa.bounds, zone))
            if pb is None:
                continue
            motion = still
            near_a, near_b = _surface(pb), _surface(pa)
        out[(a, b)] = {"mesh": pa, "near": near_a, "motion": motion}
        out[(b, a)] = {"mesh": pb, "near": near_b, "motion": still}
    return out


def tiles(m, size, near=None, reach=0.0):
    """A patch cut into cells of at most `size` mm, each closed: CoACD's error scales with what it decomposes, so a
    large shell is decomposed cell by cell. With `near`, only the cells the other part can reach (within `reach`)."""
    import itertools
    lo, hi = m.bounds
    n = np.maximum(1, np.ceil((hi - lo) / size)).astype(int)
    tree = None
    if near is not None:
        from scipy.spatial import cKDTree
        tree = cKDTree(near)
    out = []
    for ijk in itertools.product(*map(range, n)):
        ijk = np.asarray(ijk)
        a, b = lo + (hi - lo) * ijk / n, lo + (hi - lo) * (ijk + 1) / n
        if tree is not None and not np.isfinite(tree.query((a + b) / 2, distance_upper_bound=np.linalg.norm(b - a) / 2
                                                                                          + reach)[0]):
            continue
        c = crop(m, a, b)
        if c is not None:
            out.append(("_".join(map(str, ijk)), c))
    return out


class LostContact(Exception):
    """a leg inside a guide it clears as designed: that simulation says nothing about the parts"""


class TooSlow(Exception):
    pass


def decompose(name, m, cache, lvl, near=None, reach=0.0, deadline=None, tol=None):
    """Hulls of a patch at refinement level `lvl`: 0 COACD, 1..len(REFINE) mjcf.REFINE, one more: the cells the other
    part can reach (TILE_MM), each as coarse as it can be within `tol` (one hull, then finer, cell by cell)."""
    if lvl <= len(MX.REFINE):
        return MX.hulls(name, m, cache, MX.REFINE[lvl - 1] if lvl else None)
    out = []
    for k, c in tiles(m, TILE_MM, near, reach):  # a cell named by its place in the grid: the cache finds it again
        if deadline and time.time() > deadline:
            raise TooSlow(f"decomposing {name}")
        for p in (None, *MX.REFINE):     # a small cell is mostly one hull already; only the rest is refined
            h = MX.hulls(f"{name}.t{k}", c, cache, p)
            if tol is None or patch_error(c, h, near, reach, n=400) <= tol:
                break
        out += h
    return out


def fit_patches(patches, tol, cache, refine, reach, deadline=None):
    """Hulls of every patch, refined (mjcf.REFINE, then cells) until within `tol` where the other part can reach.
    Returns ({(part, other): hulls}, {(part, other): (error mm, level)})."""
    hl, err = {}, {}
    for (a, b), pt in patches.items():
        m, near = pt["mesh"], pt["near"]
        lvl, large = 0, max(m.extents) > LARGE_MM
        while True:
            if deadline and time.time() > deadline:
                raise TooSlow(f"decomposing {a} near {b}")
            h = decompose(f"{a}@{b}", m, cache, lvl, near, reach, deadline, tol)
            e = patch_error(m, h, near, reach)
            if e <= tol or lvl >= refine:
                break
            lvl = len(MX.REFINE) + 1 if large else lvl + 1     # a large patch goes to cells: finer whole ones fail
            lvl = min(lvl, refine)
        hl[(a, b)], err[(a, b)] = h, (e, lvl)
    return hl, err


def close_pairs(ha, hb, motion_a, motion_b, pad):
    """(i, j) of the hulls of two facing patches that come within `pad` of each other somewhere over the motion:
    their swept boxes overlap. Only these are contact pairs: the rest can never touch."""
    def boxes(hl, motion):
        lo = np.array([np.min([(V @ R.T + t).min(axis=0) for R, t in motion], axis=0) for V, _ in hl])
        hi = np.array([np.max([(V @ R.T + t).max(axis=0) for R, t in motion], axis=0) for V, _ in hl])
        return lo, hi
    if not ha or not hb:
        return []
    la, ua = boxes(ha, motion_a)
    lb, ub = boxes(hb, motion_b)
    ok = np.all((la[:, None, :] <= ub[None, :, :] + pad) & (lb[None, :, :] <= ua[:, None, :] + pad), axis=2)
    return [tuple(map(int, ij)) for ij in np.argwhere(ok)]


def contact_pairs(patches, hl, pad):
    """{(part, other): [(i, j)]} for every facing pair of patches, each listed once."""
    out = {}
    for (a, b) in hl:
        if (b, a) in hl and (b, a) not in out:
            out[(a, b)] = close_pairs(hl[(a, b)], hl[(b, a)], patches[(a, b)]["motion"], patches[(b, a)]["motion"],
                                      pad)
    return out


# ---------------------------------------------------------------- a hold scenario
def hold_xml(spec, meshes, sc, hl, cp, welds=()):
    """A MuJoCo model: the ground parts' patches welded to the world, each free part a free body carrying its
    patches, gravity as the scenario says. Each patch touches only the patch it faces. `welds`: (free part, other)
    fastened where they were designed (`fastened`), the other None for a ground part."""
    free = list(sc["free"])
    g = np.asarray(sc.get("gravity", [0, 0, -1]), float)
    g = 9.81 * g / np.linalg.norm(g)
    mu = float(getattr(spec, "SIM", {}).get("friction", MX.MU_TABLE.value))
    assets, world, masses, pairs = [], [], [], []

    def geoms(n, origin):
        out = []
        for (a, b), h in hl.items():
            if a != n:
                continue
            for k, (V, F) in enumerate(h):
                nm = f"{a}@{b}~{k}"
                assets.append(f'<mesh name="{nm}" vertex="{MX.fmt((V - origin) * MX.MM)}" face="{MX.fmt(F)}" '
                              f'inertia="shell"/>')
                out.append(f'<geom name="{nm}" type="mesh" mesh="{nm}" contype="0" conaffinity="0"/>')
        return out

    for n in sorted({a for a, _ in hl} - set(free)):
        world += geoms(n, np.zeros(3))
    origin = {}
    for n in free:
        m = meshes[n]
        o = np.asarray(m.bounds.mean(axis=0), float)
        origin[n] = o
        gr, src = grams(n, m, spec)
        masses.append((n, gr, src))
        world += [f'<body name="{n}" pos="{MX.fmt(o * MX.MM)}">', f'<freejoint name="{n}-free"/>',
                  MX.inertial(*MX.mass_props(m, gr), o), *geoms(n, o), "</body>"]
    for (a, b), ij in cp.items():
        for i, j in ij:
            pairs.append(f'<pair geom1="{a}@{b}~{i}" geom2="{b}@{a}~{j}"/>')
    eq = [f'<weld body1="{a}"{"" if b is None else f' body2="{b}"'} solref="0.002 1"/>' for a, b in welds]
    xml = "\n".join([
        f'<mujoco model="{sc["name"]}">',
        '<compiler angle="radian" inertiafromgeom="false" autolimits="true"/>',
        f'<option timestep="{float(sc.get("timestep", 2.5e-4))}" integrator="implicitfast" cone="elliptic" '
        f'gravity="{MX.fmt(g)}">{MX.CCD}</option>',
        f'<default><geom condim="3" friction="{mu} 0.005 0.0001" solref="0.002 1" solimp="0.9 0.95 0.001"/>'
        f'<pair condim="3" friction="{mu} {mu} 0.005 0.0001 0.0001" solref="0.002 1" solimp="0.9 0.95 0.001"/>'
        '</default>',
        '<asset>', *assets, '</asset>', '<worldbody>', *world, '</worldbody>',
        '<contact>', *pairs, '</contact>', '<equality>', *eq, '</equality>', '</mujoco>'])
    return xml, origin, masses


def fastened(spec, meshes, sc, hl, cp):
    """Designed contacts (ALLOWED_CONTACT) that overlap at the design pose: a self-tapping thread in its pilot, a
    press fit. Rigid contact turns that overlap into a preload that is no load (some 30 N for an M3 in a Ø2.8 pilot)
    and shoves the part about, so such a pair is fastened where it was designed (a weld) instead of touching: its
    grip is its coupon's (why_print thread or fit). Returns ([(free, other or None)], [{pair, depth_mm, why}], cp)."""
    import mujoco
    allowed = getattr(spec, "ALLOWED_CONTACT", {})
    free = set(sc["free"])

    def why(a, b):
        return allowed.get((a, b)) or allowed.get((b, a))
    cand = {k for k in cp if why(*k) and (k[0] in free or k[1] in free)}
    if not cand:
        return [], [], cp
    model = mujoco.MjModel.from_xml_string(hold_xml(spec, meshes, sc, hl, {k: cp[k] for k in cand})[0])
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    depth = {}
    for i in range(data.ncon):
        c = data.contact[i]
        a, b = _part(model.geom(c.geom1).name), _part(model.geom(c.geom2).name)
        k = (a, b) if (a, b) in cand else (b, a)
        if k in cand:
            depth[k] = max(depth.get(k, 0.0), -c.dist / MX.MM)
    welds, info = [], []
    for (a, b), d in sorted(depth.items()):
        if d <= INTERFERE_MM:
            continue
        f, o = (a, b) if a in free else (b, a)
        welds.append((f, o if o in free else None))
        info.append({"pair": f"{f} × {o}", "depth_mm": d, "why": str(why(a, b))})
    gone = {(a, b) for a, b in depth if depth[(a, b)] > INTERFERE_MM}
    return welds, info, {k: v for k, v in cp.items() if k not in gone}


def _turn(R):
    return float(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))))


def _part(name):
    return name.split("~")[0].split("@")[0]


def _pair_forces(model, data, forces):
    import mujoco
    f6 = np.zeros(6)
    for i in range(data.ncon):
        c = data.contact[i]
        a, b = _part(model.geom(c.geom1).name), _part(model.geom(c.geom2).name)
        if not a or not b or a == b:
            continue
        mujoco.mj_contactForce(model, data, i, f6)
        k = " × ".join(sorted((a, b)))
        forces[k] = max(forces.get(k, 0.0), float(abs(f6[0])))


def run_hold(spec, meshes, sc, hl, cp, deadline=None):
    import mujoco
    welds, fast, cp = fastened(spec, meshes, sc, hl, cp)
    xml, origin, masses = hold_xml(spec, meshes, sc, hl, cp, welds)
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)
    dt = model.opt.timestep
    free = list(sc["free"])
    bid = {n: model.body(n).id for n in free}
    corners = {n: (trimesh.bounds.corners(meshes[n].bounds) - origin[n]) * MX.MM for n in free}

    def place(n):
        return data.xpos[bid[n]].copy(), data.xmat[bid[n]].reshape(3, 3).copy()

    def moved(n, ref):
        p0, R0 = ref
        p, R = place(n)
        d = (corners[n] @ R.T + p) - (corners[n] @ R0.T + p0)
        return float(np.linalg.norm(d, axis=1).max() / MX.MM), _turn(R0.T @ R)

    design = {n: (origin[n] * MX.MM, np.eye(3)) for n in free}
    for _ in range(int(round(SETTLE_S / dt))):
        mujoco.mj_step(model, data)
    seat = {n: moved(n, design[n]) for n in free}
    ref = {n: place(n) for n in free}
    push = sc.get("push", [])
    shake = sc.get("shake")
    worst = {n: (0.0, 0.0) for n in free}
    forces = {}
    t0 = data.time
    for s in range(int(round(float(sc.get("seconds", 1.0)) / dt))):
        t = data.time - t0
        data.xfrc_applied[:] = 0
        ramp = min(1.0, t / RAMP_S)
        for p in push:
            b = bid[p["part"]]
            F = np.asarray(p["N"], float) * ramp
            at = np.asarray(p.get("at", origin[p["part"]]), float) * MX.MM
            data.xfrc_applied[b, :3] += F
            data.xfrc_applied[b, 3:] += np.cross(at - data.xipos[b], F)
        if shake:                        # the ground shaken = every free body pushed back by its mass x the ground's
            ax = np.asarray(shake["axis"], float)
            w = 2 * np.pi * float(shake["hz"])
            acc = float(shake["mm"]) * MX.MM * w * w * np.sin(w * t) * ax / np.linalg.norm(ax)
            for n in free:
                data.xfrc_applied[bid[n], :3] += model.body_mass[bid[n]] * acc * ramp
        mujoco.mj_step(model, data)
        if deadline and s % 200 == 0 and time.time() > deadline:
            raise TooSlow(f"simulating at {data.time - t0:.2f} s of {sc.get('seconds', 1.0)}")
        if s % 8 == 0:
            for n in free:
                m, a = moved(n, ref[n])
                worst[n] = (max(worst[n][0], m), max(worst[n][1], a))
            _pair_forces(model, data, forces)
    return {"kind": "hold", "seat": seat, "loaded": worst, "masses": masses, "forces": forces, "fastened": fast}


# ---------------------------------------------------------------- a walk scenario: legs released from the ideal guide
def run_walk(spec, meshes, sc, hl, cp, deadline=None):
    import mujoco
    w = spec.WALK
    rel = sc["walk"]
    md = MX.build(spec, meshes, release=rel,
                  patches={"hulls": hl, "pairs": [((a, b), (b, a), ij) for (a, b), ij in cp.items()]})
    model = mujoco.MjModel.from_xml_string(md.xml)
    data = mujoco.MjData(model)
    dt = model.opt.timestep
    settle = float(w.get("settle", 0.4))
    ich = model.body("chassis").id
    jc = model.joint(next(iter(w["cranks"]))).id
    qa = model.jnt_qposadr[jc]
    legs = {}
    for n in rel["release"]:
        lg = w["legs"][n]
        P, A0 = np.asarray(lg["pivot"], float), np.asarray(lg["pin"], float)
        legs[n] = (model.body(n).id, model.site(f"leg-pin-{n}").id, P * MX.MM, MX.unit(P - A0))
    worst = {n: 0.0 for n in legs}
    bore = {n: MX.unit(np.asarray(t["axis"], float)) for n, t in rel.get("pin_tilt", {}).items() if n in legs}
    turn_ax, icr = MX.unit(w["axis"]), {n: model.body(w["legs"][n]["crank"]).id for n in bore}
    tilt = {n: 0.0 for n in bore}
    forces = {}
    theta0 = None
    leg_ids = [b for b, *_ in legs.values()]

    def deepest():                       # (mm, the two geoms) of the deepest contact of a released leg with another part
        g = data.contact.geom[:data.ncon]
        bodies = model.geom_bodyid[g]
        k = np.flatnonzero(np.isin(bodies, leg_ids).any(axis=1) & (bodies != 0).all(axis=1))
        if not len(k):
            return 0.0, ""
        i = k[data.contact.dist[k].argmin()]
        return -float(data.contact.dist[i]) / MX.MM, " x ".join(model.geom(j).name for j in g[i])
    mujoco.mj_forward(model, data)
    clears = deepest()[0] < 0.1          # a guide drawn too fat is judged as it is: it must FAIL, never «not evaluated»
    for s in range(int(round(float(sc.get("seconds", 3.0)) / dt))):
        data.ctrl[0] = 1.0 if data.time >= settle else 0.0
        mujoco.mj_step(model, data)
        if deadline and s % 200 == 0 and time.time() > deadline:
            raise TooSlow(f"simulating at {data.time:.2f} s of {sc.get('seconds', 3.0)}")
        if s % 8:
            continue
        deep, where = deepest()
        if clears and deep > LOST_MM:
            raise LostContact(f"{where} {deep:.1f} mm into each other at {data.time:.2f} s")
        if data.time < settle:
            continue
        if theta0 is None:
            theta0 = float(data.qpos[qa])
        Rc, pc = data.xmat[ich].reshape(3, 3), data.xpos[ich]
        for n, (b, site, P, u) in legs.items():
            ideal = MX.unit(pc + Rc @ P - data.site_xpos[site])
            actual = data.xmat[b].reshape(3, 3) @ u
            worst[n] = max(worst[n], float(np.degrees(np.arccos(np.clip(ideal @ actual, -1, 1)))))
        for n, c in bore.items():        # the pin (the crank's axis, no sense) seen from the leg, against its bore's axis
            pin = data.xmat[legs[n][0]].reshape(3, 3).T @ data.xmat[icr[n]].reshape(3, 3) @ turn_ax
            tilt[n] = max(tilt[n], float(np.degrees(np.arccos(min(1.0, abs(float(pin @ c)))))))
        _pair_forces(model, data, forces)
    turns = abs(float(data.qpos[qa]) - (theta0 or 0.0)) / (2 * np.pi)
    return {"kind": "walk", "legs": worst, "turns": turns, "forces": forces,
            "tilt": {n: (tilt[n], float(rel["pin_tilt"][n]["deg"])) for n in tilt}}


# ---------------------------------------------------------------- the check
def run(spec, meshes, only=None, cache=None):
    sim = spec.SIM
    refine = int(sim.get("refine", len(MX.REFINE) + 1))
    out = []
    for sc in sim["scenarios"]:
        involved = set(sc.get("free", [])) | set(sc.get("walk", {}).get("release", []))
        if only and sc["name"] not in only and not set(only) & involved:
            continue
        t = time.time()
        deadline = t + float(sc.get("budget_s", sim.get("budget_s", BUDGET_S)))
        tol = tol_of(sc)
        if "walk" in sc:
            wk, lg = sc["walk"], spec.WALK["legs"]

            def posed(n, lg=lg):
                m = meshes[n].copy()
                if n in lg:
                    m.apply_transform(np.asarray(lg[n]["pose0"], float))
                return m
            pairs = [(a, b) for a in wk["release"] for b in guides_of(wk, a)]
            reach = ZONE + SWEEP_PAD
            patches = patches_for(pairs, posed, reach, leg_sweep(spec, wk["release"]),
                                  {n: np.asarray(lg[n]["pivot"], float) for n in wk["release"]})
        else:
            zone = ZONE + float(sc["limit"]["move_mm"])
            free = list(sc["free"])
            ground = sc.get("ground") or neighbours(meshes, free, zone)
            pairs = [(a, b) for a in free for b in ground] + [(a, b) for i, a in enumerate(free) for b in free[i + 1:]]
            reach = zone
            patches = patches_for(pairs, lambda n: meshes[n], zone)
        res = {"name": sc["name"], "why": sc.get("why", ""), "limit": sc["limit"], "tol_mm": tol}
        try:
            hl, err = fit_patches(patches, tol, cache, refine, reach, deadline)
            res["contacts"] = [{"patch": f"{a} near {b}", "error_mm": e, "refined": lv, "hulls": len(hl[(a, b)])}
                               for (a, b), (e, lv) in err.items()]
            bad = [(e, a, b) for (a, b), (e, _) in err.items() if e > tol]
            if bad:
                e, a, b = max(bad)
                res["not_evaluated"] = {"pair": f"{a} near {b}", "error_mm": e}
            else:                        # no patch at all: nothing touches the free parts, and the simulation shows it
                cp = contact_pairs(patches, hl, reach)
                res["pairs"] = sum(len(v) for v in cp.values())
                res.update(run_walk(spec, meshes, sc, hl, cp, deadline) if "walk" in sc else
                           run_hold(spec, meshes, sc, hl, cp, deadline))
        except LostContact as e:
            res["not_evaluated"] = {"lost": str(e)}
        except TooSlow as e:
            res["not_evaluated"] = {"too_slow": str(e), "budget_s": deadline - t}
        res["wall_s"] = time.time() - t
        out.append(res)
    return out


def load_text(sc):
    bits = []
    g = sc.get("gravity")
    if g and list(np.sign(g)) != [0, 0, -1]:
        bits.append(f"gravity {list(g)}")
    for p in sc.get("push", []):
        bits.append(f"{np.linalg.norm(p['N']):.0f} N on {p['part']}")
    if sc.get("shake"):
        bits.append(f"shaken {sc['shake']['mm']} mm at {sc['shake']['hz']} Hz")
    return ", ".join(bits) or "gravity"


def report(spec, results, rep):
    scs = {sc["name"]: sc for sc in spec.SIM["scenarios"]}
    for r in results:
        sc, lim, n = scs[r["name"]], r["limit"], r["name"]
        acc = sc.get("accepted") or {}

        def fail(part, line):            # an owner-accepted part WARNs with their reason instead of failing
            if part in acc:
                rep.warn(f"{line}: accepted by the owner, {acc[part]}")
            else:
                rep.fail(line)
        why = f" ({r['why']})" if r["why"] else ""
        if "lost" in r.get("not_evaluated", {}):
            rep.warn(f"{n}: not evaluated{why}: the solver lost a contact ({r['not_evaluated']['lost']}), which plastic cannot "
                     f"do: a finer tol_mm or timestep, else its coupon is due (why_print: not_evaluated)")
            continue
        if "too_slow" in r.get("not_evaluated", {}):
            ne = r["not_evaluated"]
            rep.warn(f"{n}: not evaluated{why}: too slow, stopped at its budget ({ne['budget_s']:.0f} s) while "
                     f"{ne['too_slow']}: the contact patches need fewer pieces (a smaller patch, a larger tol_mm), "
                     f"else its coupon is due (why_print: not_evaluated)")
            continue
        if "not_evaluated" in r:
            ne = r["not_evaluated"]
            rep.warn(f"{n}: not evaluated{why}: the contact model of {ne['pair']} is {ne['error_mm']:.2f} mm off the "
                     f"real surface (allowed {r['tol_mm']:.2f}, after refining): its coupon is due (why_print: "
                     f"not_evaluated)")
            continue
        if r["kind"] == "walk":
            if r["turns"] < 0.5:
                rep.fail(f"{n}: the crank turned {r['turns']:.2f} times with the legs released: the guide jams them")
            for leg, (deg, free) in sorted(r.get("tilt", {}).items()):
                line = f"{n}: {leg} tilts {deg:.1f}° on its crank pin (its bore leaves {free:.1f}° free)"
                rep.fail(line + ": the bore's edge would hold it") if deg > free else rep.ok(line)
            for leg, deg in sorted(r["legs"].items()):
                line = f"{n}: {leg}'s line leaves its pivot by {deg:.1f}° walking (limit {lim['turn_deg']}°){why}"
                fail(leg, line) if deg > lim["turn_deg"] else rep.ok(line)
            continue
        held = {f["pair"].split(" × ")[0]: f for f in r.get("fastened", [])}
        for f in r.get("fastened", []):
            rep.lines.append(f"  {n}: {f['pair']} fastened as designed ({f['depth_mm']:.2f} mm of designed "
                             f"interference: {f['why']}): rigid here, its grip is its coupon's (why_print thread or fit)")
        for part in sc["free"]:
            sm, sa = r["seat"][part]
            lm, la = r["loaded"][part]
            if sm > lim["move_mm"] or sa > lim["turn_deg"]:
                fail(part, f"{n}: {part} settles {sm:.2f} mm / {sa:.1f}° from its designed place (limit "
                         f"{lim['move_mm']} mm / {lim['turn_deg']}°): it does not sit{why}")
            if lm > ESCAPE_MM:
                fail(part, f"{n}: {part} comes off under {load_text(sc)} (moved {lm:.1f} mm){why}")
            elif lm > lim["move_mm"] or la > lim["turn_deg"]:
                fail(part, f"{n}: {part} moves {lm:.2f} mm / turns {la:.1f}° under {load_text(sc)} (limit "
                         f"{lim['move_mm']} mm / {lim['turn_deg']}°){why}")
            else:
                by = f" (fastened by {held[part]['pair'].split(' × ')[1]}'s designed interference)" if part in held else ""
                rep.ok(f"{n}: {part} stays within {lm:.2f} mm / {la:.1f}° under {load_text(sc)}; seated "
                       f"{sm:.2f} mm from design{by}{why}")
    for r in results:
        top = sorted(r.get("forces", {}).items(), key=lambda kv: -kv[1])[:3]
        f = "; largest contact forces " + ", ".join(f"{k} {v:.1f} N" for k, v in top) if top else ""
        rep.lines.append(f"  {r['name']}: {checks.REUSED + r['at'] + ', ' if r.get('reused') else ''}{r['wall_s']:.0f} s; contacts within "
                         f"{max((c['error_mm'] for c in r.get('contacts', [])), default=0):.2f} mm, "
                         f"{r.get('pairs', 0)} contact pairs{f}")


def section_loads(spec, meshes, results, rep):
    """Strength under use: where a scenario pressed a part harder than the assembly hand (check «strength»'s HAND), its
    SECTION_MIN planes are checked again at that contact force, at the hand's lever."""
    from robotics_harness.cad import strength as ST
    secs = getattr(spec, "SECTION_MIN", [])
    peak = {}
    for r in results:
        for pair, n in r.get("forces", {}).items():
            for p in pair.split(" × "):
                if n > peak.get(p, (0.0,))[0]:
                    peak[p] = (n, r["name"], pair)
    orient = {**getattr(spec, "PRINT_ORIENT", {}), **getattr(spec, "STRENGTH", {}).get("orient", {})}
    lv = {"ok": rep.ok, "warn": rep.warn, "fail": rep.fail}
    for part in sorted({e["part"] for e in secs} & set(peak)):
        n, name, pair = peak[part]
        if n <= ST.HAND.force:
            continue
        hand = ST.Hand(n, ST.HAND.lever, "simulated", f"{name}: {pair}")
        for (p, why), (r, sv, c) in ST.worst_sections(meshes, secs, orient, lambda ns: part in ns, hand).items():
            lv[r["level"]](f"section {p} at s {sv:.2f} ({why}) under {n:.1f} N from «{name}» ({pair}), at "
                           f"{hand.lever:g} mm: {r['stress']:.1f} MPa, allow {r['allow']:.0f}, SF {r['sf']:.1f}")


def _feed(h, x):
    """Add a spec's value to a hash, by its contents (a spec holds numbers, arrays, meshes and small objects)."""
    if isinstance(x, dict):
        for k in sorted(x, key=str):
            h.update(f"{{{k!r}:".encode())
            _feed(h, x[k])
    elif isinstance(x, (list, tuple, set, frozenset)):
        for v in (sorted(x, key=str) if isinstance(x, (set, frozenset)) else x):
            h.update(b"[")
            _feed(h, v)
    elif isinstance(x, np.ndarray):
        h.update(str(x.shape).encode() + np.ascontiguousarray(x, float).tobytes())
    elif isinstance(x, trimesh.Trimesh):
        h.update(np.asarray(x.vertices, float).tobytes() + np.asarray(x.faces, np.int64).tobytes())
    else:                                  # an object with no contents in its repr never matches: simulated again
        h.update(repr(x).encode())


def fingerprint(spec, meshes, spec_dir):
    """Everything a scenario could depend on, as one hash: every part's mesh and pose, the spec's PARTS, SIM, WALK and
    ALLOWED_CONTACT, the sliced plates the masses come from, the text of the project's CAD code and profile, the harness's
    simulation code and the libraries' versions."""
    import hashlib
    from importlib.metadata import version
    from robotics_harness import __version__
    from robotics_harness.cad.verify import poses_at
    libs = " ".join(f"{m} {version(m)}" for m in ("mujoco", "coacd", "trimesh", "manifold3d", "numpy"))
    h = hashlib.sha256(f"{__version__} {libs} {sys.platform}".encode())
    d = os.path.abspath(spec_dir)
    root = os.path.dirname(os.path.dirname(d)) if os.path.basename(os.path.dirname(d)) == "cad" else d
    code = [os.path.join(b, f) for top in (os.path.join(root, "cad"), d) for b, _, fs in os.walk(top) for f in fs
            if f.endswith(".py") and not {"out", "rounds"} & set(os.path.relpath(b, root).split(os.sep))]
    here = os.path.dirname(os.path.abspath(__file__))
    code += [os.path.join(here, f) for f in os.listdir(here) if f.endswith(".py")] + [os.path.join(root, "harness.toml")]
    code += [os.path.join(MX.ROOT, pl) for pl in (getattr(spec, "WALK", None) or {}).get("sliced", [])]
    for f in sorted(set(code)):
        if os.path.exists(f):
            with open(f, "rb") as fh:
                h.update(os.path.relpath(f, root if f.startswith(root) else here).encode() + hashlib.sha256(fh.read()).digest())
    _feed(h, {n: meshes[n] for n in meshes})
    _feed(h, [spec.PARTS, spec.SIM, getattr(spec, "WALK", None), getattr(spec, "ALLOWED_CONTACT", None), MX._MAT])
    _feed(h, [poses_at(spec, t) for t in getattr(spec, "MOTION", [0])])
    return h.hexdigest()


def run_or_reuse(spec, meshes, only, spec_dir):
    """`run`, but a scenario already simulated on exactly these parts, code and simulator gives that result, marked with
    when it ran. Only an evaluated result is kept. The store is `rh verify`'s cache (motion.DISK): --no-cache empties it."""
    import datetime
    from robotics_harness.cad.verify import DISK, NEW
    mark, out = fingerprint(spec, meshes, spec_dir), []
    for sc in spec.SIM["scenarios"]:
        key = ("scenario", sc["name"], mark)
        if key in DISK:
            involved = {sc["name"], *sc.get("free", []), *sc.get("walk", {}).get("release", [])}
            if not only or set(only) & involved:
                out.append({**DISK[key], "reused": True})
            continue
        for r in run(SimpleNamespace(**{**vars(spec), "SIM": {**spec.SIM, "scenarios": [sc]}}), meshes, only,
                     cache=os.path.join(spec_dir, "out", "mjcf", "hulls")):
            r["at"] = datetime.date.today().isoformat()
            if "not_evaluated" not in r:
                NEW[key] = r
            out.append(r)
    return out


def check(spec, meshes, rep, only=None, spec_dir="."):
    """cad_verify check «scenarios»: only for a spec with SIM."""
    if not hasattr(spec, "SIM"):
        return
    rep.head("scenarios")
    errs = validate(spec.SIM, spec.PARTS, getattr(spec, "WALK", None))
    for e in errs:
        rep.fail(e)
    if errs:
        return
    try:
        import mujoco  # noqa: F401
    except ImportError:
        rep.warn("scenarios: mujoco is not installed (uv sync)")
        return
    res = run_or_reuse(spec, meshes, only, spec_dir)
    report(spec, res, rep)
    section_loads(spec, meshes, res, rep)
    os.makedirs(os.path.join(spec_dir, "out"), exist_ok=True)
    with open(os.path.join(spec_dir, "out", "scenarios.json"), "w") as f:
        json.dump(res, f, indent=1, default=float)


def main():
    import argparse
    import robotics_harness.cad.verify as CV
    ap = argparse.ArgumentParser(prog="rh sim", description=__doc__.split("\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--only", default=None, help="scenario names or parts, comma-separated")
    ap.add_argument("--json", default=None, help="also write the results here")
    a = ap.parse_args()
    spec, meshes = MX.load(a.spec)
    if not hasattr(spec, "SIM"):
        print("no SIM in the spec: nothing to simulate (rules/simulation.md «Behaviour scenarios»)")
        sys.exit(2)
    d = os.path.dirname(os.path.abspath(a.spec))
    rep = CV.Report()
    only = a.only.split(",") if a.only else None
    rep.head("scenarios")
    errs = validate(spec.SIM, spec.PARTS, getattr(spec, "WALK", None))
    for e in errs:
        rep.fail(e)
    if not errs:
        res = run(spec, meshes, only, cache=os.path.join(d, "out", "mjcf", "hulls"))
        report(spec, res, rep)
        if a.json:
            with open(a.json, "w") as f:
                json.dump(res, f, indent=1, default=float)
    print("\n".join(rep.lines))
    sys.exit(1 if rep.fails else 0)


if __name__ == "__main__":
    main()
