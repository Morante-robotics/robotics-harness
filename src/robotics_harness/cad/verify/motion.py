"""Checks over the motion: pair scans and their cache, swept envelopes, worker processes, motion, retention, keep-out."""
import hashlib
import itertools
import os

import numpy as np
from manifold3d import Manifold, Mesh

from . import settings
from .base import (
    COARSE, EPS_VOL, base_manifold, boxes_near, coarse_pair, directions, involves, mbox, mesh_hash, name_dir,
    overlap, pair_key, placed, poses_at, rel_key, rot, static_parts, to_manifold,
)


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

_W = {}

def _worker_init(path):
    from .run import load_meshes, load_spec     # run imports this module: load them when a worker starts
    _W["spec"] = load_spec(path)
    _W["meshes"] = load_meshes(_W["spec"], path)
    load_cache(path, _W["meshes"])

def _worker_scan(args):
    NEW.clear()
    rows, n, hits = scan_pairs(_W["spec"], _W["meshes"], *args)
    return rows, n, hits, dict(NEW)

def scan_pairs_parallel(spec, meshes, steps, only, gmax, which="all", skip=frozenset(), disjoint=frozenset()):
    """scan_pairs split over JOBS processes, in contiguous chunks of the motion (so repeats stay in one chunk)."""
    if settings.JOBS <= 1 or settings.SPEC_PATH is None or len(steps) < 60:     # each process spends ~5-10 s loading the spec
        return scan_pairs(spec, meshes, steps, only, gmax, which, skip, disjoint)
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor
    chunks = [list(c) for c in np.array_split(np.arange(len(steps)), settings.JOBS)]
    args = [([steps[i] for i in c], only, gmax, which, skip, disjoint) for c in chunks if len(c)]
    with ProcessPoolExecutor(settings.JOBS, mp_context=multiprocessing.get_context("spawn"), initializer=_worker_init,
                             initargs=(settings.SPEC_PATH,)) as ex:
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
    sweep = settings.SWEEP if sweep is None else sweep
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
