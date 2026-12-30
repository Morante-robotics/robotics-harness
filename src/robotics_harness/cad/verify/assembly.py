"""Assembly steps, their paths, the access of tools and fingers, and what is worked by hand once closed."""
import re

import numpy as np
import trimesh

from .base import (
    EPS_VOL, box_span, boxes_near, involves, mbox, name_dir, overlap, placed, poses_at, rot, steps, to_manifold,
)
from .printing import _sphere_dirs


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

OPERATE_REACH = 2.0        # mm: a finger that ends farther than this from the part (a switch's travel) does not work it
HAND_WORDS = {"switch", "switches", "button", "buttons", "pushbutton", "knob", "knobs", "usb", "jack", "potentiometer"}
NOT_HAND_WORDS = {"cell", "cells", "battery", "screw", "screws", "bolt", "bolts", "head"}     # a button cell, a button-head screw

def worked_by_hand(name):
    """Does the part's name say a person works it (a switch, a button, a charging port)?"""
    words = set(re.split(r"[^a-z]+", name.lower()))
    return bool(words & HAND_WORDS) and not words & NOT_HAND_WORDS

def check_operate(spec, meshes, rep, only=None):
    """OPERATE: whatever a person works once the machine is closed (switch, button, charging port) is reached from outside.
    ACCESS asks it while assembling: a switch pushed home by a finger inside the open shell passes there, and its lever
    can still end in a slot no finger enters. Every part is at MOTION[0]; each entry's tool (one, or a list that makes
    one hand: nail and fingertip) must hit no part, end within OPERATE_REACH of its part, and come from outside: its
    far end is not in a cavity (80 % of the directions from it meet a part, as in check 17)."""
    ops = getattr(spec, "OPERATE", [])
    parts = getattr(spec, "PARTS", {})
    told = {o["at"] for o in ops}
    silent = [n for n in parts if worked_by_hand(n) and n not in told and not parts[n].get("bench") and involves(only, n)]
    ops = [o for o in ops if involves(only, o["at"])]
    if not ops and not silent:
        return
    rep.head("23 operate: is what a person works reached from outside, with everything closed?")
    for n in silent:
        rep.warn(f"{n}: worked by hand? No OPERATE entry: add the finger that works it from outside, or "
                 f"\"tool\": None and why nobody does")
    if not any(o.get("tool") is not None for o in ops):
        for o in ops:
            _operate_without_tool(o, parts, rep)
        return
    t = list(getattr(spec, "MOTION", [0]))[0]
    ms, pose = placed(spec, meshes, t), poses_at(spec, t)
    for o in ops:
        at, why = o["at"], o.get("why", "")
        if o.get("tool") is None or at not in ms:
            _operate_without_tool(o, ms, rep)
            continue
        tools = o["tool"] if isinstance(o["tool"], (list, tuple)) else [o["tool"]]
        closed = [n for n in ms if n not in {at, *o.get("except", [])}]
        hits, short = {}, np.inf
        for tl in tools:
            tm = to_manifold(tl)
            short = min(short, tm.min_gap(ms[at], 50.0))
            for n in closed:
                if boxes_near(mbox(tm), mbox(ms[n]), 0.5):
                    v = overlap(tm, ms[n])
                    if v > EPS_VOL:
                        hits[n] = hits.get(n, 0.0) + v
        if hits:
            rep.fail(f"{at}: the finger or tool ({why}) hits {', '.join(f'{n} ({v:.1f} mm³)' for n, v in hits.items())}")
        elif short > OPERATE_REACH:
            rep.fail(f"{at}: the finger or tool ({why}) ends {short:.1f} mm short of it")
        elif closed and _in_cavity(_far_end(tools, meshes[at], pose[at]), [(meshes[n], pose[n]) for n in closed]):
            rep.fail(f"{at}: the finger or tool ({why}) is inside the closed machine: it must come from outside")
        else:
            rep.ok(f"{at}: worked from outside ({why})")

def _operate_without_tool(o, parts, rep):
    if o["at"] not in parts:
        rep.fail(f"OPERATE for {o['at']}: no such part")
    elif o.get("why"):
        rep.info(f"{o['at']}: not worked by hand ({o['why']})")
    else:
        rep.fail(f"OPERATE for {o['at']}: \"tool\": None needs its \"why\"")

def _far_end(tools, part, pose):
    """The point of the tools farthest from the part: where the hand comes from."""
    c = trimesh.transform_points([part.bounds.mean(axis=0)], pose)[0]
    v = np.vstack([np.asarray(tl.vertices) for tl in tools])
    d = np.linalg.norm(v - c, axis=1)
    return v[d > d.max() - 0.5].mean(axis=0)

def _in_cavity(p, placed_meshes, rays=400):
    whole = trimesh.util.concatenate([trimesh.Trimesh(trimesh.transform_points(m.vertices, M), m.faces, process=False)
                                      for m, M in placed_meshes])
    if np.any(p < whole.bounds[0]) or np.any(p > whole.bounds[1]):
        return False
    dirs = _sphere_dirs(rays)
    return whole.ray.intersects_any(np.tile(p, (rays, 1)), dirs).mean() >= 0.8
