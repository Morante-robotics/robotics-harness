"""What printing asks: overhangs and support, thin uprights, the nozzle, openings, the bed chamfer."""

import numpy as np
import trimesh

from .base import COARSE, in_box, involves, wall_exceptions, wall_thickness


TIP_AREA = 0.16             # mm²: one 0.4 mm line square; an upright section under it is a surface's tip, not a peg

def check_print(spec, meshes, rep):
    rep.head("print")
    orient = getattr(spec, "PRINT_ORIENT", {})
    on_itself = []                      # (mm², part, where): one WARN for all, the plater measures it in grams
    for name, p in spec.PARTS.items():
        if p.get("hardware"):
            continue
        m = meshes[name].copy()
        if name in orient:
            m.apply_transform(orient[name])
        slender = upright_slender(m)
        for e in wall_exceptions(spec, name):                 # a declared thin wall covers its stubs too
            cs = np.array([[x, y, z] for x in (e["box"][0][0], e["box"][1][0]) for y in (e["box"][0][1], e["box"][1][1]) for z in (e["box"][0][2], e["box"][1][2])], float)
            if name in orient:
                cs = (np.c_[cs, np.ones(len(cs))] @ np.asarray(orient[name]).T)[:, :3]
            lo, hi = cs.min(0), cs.max(0)
            hit = [t for t in slender if lo[0] <= t[2][0] <= hi[0] and lo[1] <= t[2][1] <= hi[1] and t[0] >= lo[2] - 1e-6 and t[1] <= hi[2] + 1e-6]
            for t in hit:
                rep.info(f"{name}: upright feature {t[3]:.1f} mm² at {t[2]} excepted: {e['why']}")
            slender = [t for t in slender if t not in hit]
        tips = [t for t in slender if t[3] < TIP_AREA]
        slender = [t for t in slender if t[3] >= TIP_AREA]
        if tips:
            rep.info(f"{name}: {len(tips)} upright tip(s) under one printed line ({TIP_AREA:g} mm²), not pegs: "
                     f"{', '.join(str(t[2]) for t in tips[:3])}")
        if slender:
            rep.warn(f"{name}: {len(slender)} upright feature(s) thinner than Ø4 break along the layers: "
                     + "; ".join(f"{a_:.1f} mm² at {c}, {z1_ - z0_:.1f} mm tall" for z0_, z1_, c, a_ in slender[:6])
                     + (" …" if len(slender) > 6 else "") + " (print orientation): make each Ø4 or more, lay it down, "
                     "or use a steel pin")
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
        if trapped > 5:
            pts = m.triangles_center[idx[on_part]]
            where = [round(float(v), 1) for v in pts[np.argmax(m.area_faces[idx[on_part]])]]
            rep.info(f"{msg}, {trapped:.0f} mm² of it over the part itself, largest near {where} in print orientation")
            on_itself.append((trapped, name))
        else:
            rep.info(f"{msg}, all of it over the bed")
    if on_itself:
        rep.warn("support over the part itself (standing in a pocket or under a bridge, or printed over air with «On "
                 "build plate only»): " + ", ".join(f"{n} {a:.0f} mm²" for a, n in sorted(on_itself, reverse=True))
                 + ": open it, split the part, or give the reason in the design review")

def upright_slender(m, min_area=np.pi * 2.0 ** 2, min_height=2.0, dz=0.4):
    """Pegs, posts and pins printed upright with a section under Ø4 (in print orientation), standing for at least
    min_height: [(z_from, z_to, [x, y], smallest area)]. They break along the layers."""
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
    rep.head("openings")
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
    rep.head("nozzle")
    import scipy.sparse as sp
    import scipy.sparse.csgraph as cg
    from scipy.spatial import cKDTree
    tmin, amax, skip, dens = nzl.get("min", 0.4), nzl.get("area", 5.0), nzl.get("skip", 0.05), nzl.get("density", 0.25)
    sp_ = dens ** 0.5
    names = nzl.get("parts") or [n for n, p in spec.PARTS.items() if not p.get("hardware") and not p.get("bench")]
    for n in names:
        if n not in spec.PARTS or not involves(only, n):
            continue
        m = meshes[n]
        pts, t = wall_thickness(m, n=int(np.clip(m.area / dens, 2000, 400000)))
        thin = (t >= skip) & (t < tmin)
        for e in wall_exceptions(spec, n):
            thin &= ~in_box(pts, e["box"])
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
    rep.head("bed", f"{size:g} mm; {why}")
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
