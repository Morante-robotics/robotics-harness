"""Checks of the parts themselves: integrity, joints, sections, features, seats, keep-in, marks, closed windows, minimums, seat fit, and the strength, walk and scenario gates."""
import hashlib
import os

import numpy as np
import trimesh
from manifold3d import Manifold

from . import settings
from .base import (
    COARSE, EPS_VOL, in_box, in_teeth, involves, mesh_hash, name_dir, overlap, placed, poses_at, rel_key, static_parts,
    to_manifold, wall_exceptions, wall_thickness,
)
from .motion import DISK, NEW


def check_integrity(spec, meshes, rep, quick, only=None):
    rep.head("integrity")
    bed = np.array(getattr(spec, "BED", (256, 256, 256)))
    min_wall = getattr(spec, "MIN_WALL", 0.8)
    orient = getattr(spec, "PRINT_ORIENT", {})
    mn = getattr(spec, "MINIMUMS", None) or {}
    stricter = set(mn.get("parts", [])) if mn.get("wall", 2.0) >= min_wall else set()    # «minimums» measures these walls
    excepted = []                       # (share, part, thinnest): thin where «minimums» is told not to look, one WARN for all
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
        elif degen:   # a sliver on a closed mesh: the slicer drops it (lax on non-critical)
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
        thin = (t < min_wall) & ~in_teeth(pts, gear_teeth(spec, meshes, name))
        if name in stricter:
            thin &= np.any([in_box(pts, e["box"]) for e in wall_exceptions(spec, name)] or [np.zeros(len(pts), bool)], axis=0)
        frac = thin.mean()
        if name in stricter:
            rep.ok(f"{msg}; walls: see minimums")
            if frac > 0.005:
                excepted.append((frac, name, t[thin].min()))
        elif frac > 0.005:
            where = pts[thin][:3].round(1).tolist()
            rep.warn(f"{msg}; {frac:.1%} of the surface is thinner than {min_wall} mm "
                     f"(thinnest {t.min():.2f} mm, e.g. at {where})")
        else:
            rep.ok(f"{msg}; walls ≥ {min_wall} mm")
    if excepted:
        rep.warn(f"walls under {min_wall} mm where MINIMUMS[\"except\"] lets them be thinner than its own minimum: "
                 + ", ".join(f"{n} {f:.1%} of its surface (thinnest {w:.2f})" for f, n, w in sorted(excepted, reverse=True)))

def check_joints(spec, meshes, rep, only=None):
    joints = getattr(spec, "JOINTS", {})
    rep.head("joints")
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
    rep.head("sections")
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
    part (a derived position that left its range) is dropped by the fuse and the part still builds, valid and one solid."""
    ft = getattr(spec, "FEATURES", None)
    if not ft:
        return
    rep.head("features")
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
    along its direction it is stopped at once. If it can move further, it floats above its seat as designed."""
    seats = getattr(spec, "SEATS", {})
    if not seats:
        return
    rep.head("seats")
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

def signed_distance(env, env_key, pts):
    """trimesh's signed distance (positive inside), kept in the disk cache by envelope and points: the points come
    from a part's mesh and pose (seeded sampling), so an unchanged part costs nothing on the next run."""
    key = ("keep-in", env_key, hashlib.md5(np.ascontiguousarray(pts, dtype=np.float64).tobytes()).hexdigest()[:16])
    if key in DISK:
        return DISK[key]
    d = NEW[key] = trimesh.proximity.signed_distance(env, pts)
    return d

def check_keep_in(spec, meshes, rep, only=None):
    """Parts that must stay inside an envelope (a shell inset by its wall) do: sampled surface points, signed
    distance to the reference mesh (positive inside) at least `inset`, except inside named, bounded allowances.
    The parts are placed at MOTION[0] only: a listed part that moves over MOTION gets a WARN (check it in a pose
    of its own). "parts" left out: every part that does not move over MOTION. An allowance with no bound (no
    min_z, max_z or inset) gets a WARN: it lets anything out in its box. An allowance's box is checked over its
    full height, past the entry's "z" range too (a bound above the deck is checked where it applies)."""
    envs = getattr(spec, "KEEP_IN", {})
    if not envs:
        return
    rep.head("keep-in")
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
    rep.head("marks")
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

def tooth_zone(e, got):
    """Where a GEAR_GEOM entry's teeth are, for `in_teeth`: (origin, axis, half width, root radius). A tooth's tip is thin
    by design: no wall minimum applies there."""
    ax = np.asarray(e["axis"], float)
    return np.asarray(e["origin"], float), ax / np.linalg.norm(ax), e.get("width", 3.0) / 2 + 0.3, got[2] - 0.3

def gear_teeth(spec, meshes, name):
    """The tooth zones of a part's gears."""
    read = [(e, gear_reading(meshes[name], e["origin"], e["axis"])) for e in getattr(spec, "GEAR_GEOM", [])
            if e["part"] == name]
    return [tooth_zone(e, got) for e, got in read if got is not None and got[0]]

def _mark_mesh(v):
    """A MARK_GEOM value: a mesh, or an STL path relative to the spec."""
    if v is None or isinstance(v, trimesh.Trimesh):
        return v
    return trimesh.load(os.path.join(os.path.dirname(settings.SPEC_PATH or "."), v), force="mesh")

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
    rep.head("closed")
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
    """MINIMUMS: the smallest features a 0.4 mm nozzle prints well, on the parts listed (module
    0.6 teeth print wrong, 1.2 walls snap when touched, Ø0.7 dots cannot be seen). Three readings, all from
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
    rep.head("minimums")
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
        teeth_zone.setdefault(n, []).append(tooth_zone(e, got))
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
    frac_max = mn.get("wall_frac", 0.01)
    for n in parts:
        if spec.PARTS[n].get("hardware"):
            continue
        m = meshes[n]
        pts, t = wall_thickness(m, n=int(np.clip(m.area / 2, 2000, 20000)))
        keep = np.ones(len(pts), bool)
        keep &= ~in_teeth(pts, teeth_zone.get(n, []))
        if n in cutters:
            b = cutters[n].bounds
            keep &= ~in_box(pts, (b[0] - 0.6, b[1] + 0.6))
        for e in wall_exceptions(spec, n):
            inside = in_box(pts, e["box"])
            rep.info(f"{n}: {inside.mean():.1%} of its surface excepted from the wall minimum: {e['why']}")
            keep &= ~inside
        tk = t[keep]
        if not len(tk):
            rep.warn(f"{n}: every wall sample is excepted: no wall minimum checked")
            continue
        # The meshes checked are the coarse STLs (robotics_harness.cad.build.STL_TOL: chord deviation 0.05; fine 0.02): a round wall of exactly w_min
        # reads up to that much thinner from its facets. Samples thinner than w_min by no more than the deviation are the facets' error: said, not counted.
        dev = min(0.05, float(getattr(spec, "CHORD_DEV", 0.05)))
        thin = tk < w_min - dev
        soft = (tk < w_min) & ~thin
        if soft.any():
            rep.info(f"{n}: {soft.mean():.1%} of its surface reads {w_min - tk[soft].min():.2f} mm or less under {w_min:.1f} mm "
                     f"(within the mesh's chord deviation {dev:.2f}: not counted)")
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
    rep.head("seat")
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

def check_strength(spec, meshes, rep, only=None, fea=True):
    """Check 20 (`cad/strength.py`): snaps against their coupons, gear teeth at the motor's stall, a hand on every
    SECTION_MIN plane, FEA of the spec's junctions (skipped by --quick and --smoke). In the main process: gmsh does not
    survive a fork."""
    import robotics_harness.cad.strength as strength
    strength.check(spec, meshes, rep, only, fea=fea, spec_dir=os.path.dirname(settings.SPEC_PATH or "."))

# ---------------------------------------------------------------- pictures

def check_scenarios(spec, meshes, rep, only=None):
    """Check 22 (`sim/scenarios.py`): behaviour scenarios, parts held by contact only. Skipped by --quick and
    --smoke."""
    import robotics_harness.sim.scenarios as scenarios
    scenarios.check(spec, meshes, rep, only, spec_dir=os.path.dirname(settings.SPEC_PATH or "."))

def check_walk(spec, meshes, rep, only=None):
    """Check 21 (`sim/walk.py`): a spec with WALK walks a few seconds on a table in MuJoCo: forward speed and stride,
    tipping, the motor's torque margin, parts on the table besides the feet, parts touching between the sweep's poses.
    Skipped by --quick and --smoke (a sweep of its own, ~45 s on the Mac; GitHub Actions runs it on every push)."""
    import robotics_harness.sim.walk as walk
    walk.check(spec, meshes, rep, only, spec_dir=os.path.dirname(settings.SPEC_PATH or "."))
