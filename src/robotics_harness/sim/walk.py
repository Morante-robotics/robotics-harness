"""Check 21 «walk»: the robot walks a few seconds on a table in MuJoCo (model: `sim/mjcf.py`).

    rh walk cad/robot/verify.py [--seconds 4] [--json walk.json] [--reverse]
    rh walk cad/robot/verify.py --compare      # after the robot is built: the simulation next to the real robot

What it answers, which the 24-pose kinematic sweep (check «motion») cannot:
  * does it walk forward, how fast (mm/s) and how far per crank turn, against the quasi-static stride of the same
    legs (the body moves by minus the lowest foot) and, when the spec gives one, a reference stride
    (WALK["reference_stride"]: mm per crank turn from the project's own leg model, at the robot's scale);
  * does it tip over (the body's largest tilt; FAIL past TIP_DEG);
  * the motor's torque margin at the worst moment: the motor's stall torque over the peak torque the walk asked of
    it, after the printed train's estimated efficiency (spec WALK["train_efficiency"], not modelled in the sim);
  * which parts touch the table besides the feet (the base dragging, a knee), and which parts touch each other at
    crank angles between the sweep's 24 poses (screened on the convex hulls over one crank turn, then confirmed
    on the real meshes with manifold3d, like check «motion»).

The joints are ideal (no play), so the parts move against each other only as the crank turns: part-part contacts
here are the sweep's question asked at every degree. The inputs are computed, not measured on the robot: the
printed parts weigh what the slicer lays down for them (the plates in print/robot/), the bought parts their makers'
datasheets, the motor's line its sellers' figures; the foot friction and the printed train's efficiency are literature
values. The report says so («computed»); the real robot walking is the comparison.

Calibrating, optional (rules/simulation.md «Calibrating»): once the robot walks, what was read on it goes in
WALK["measured"]. The weighed mass and a measured friction replace their estimates in the model (`sim/mjcf.py`);
the measured speed and stride are compared with the simulation's, within TOL. A larger gap is a WARN here and a
lesson for step-close (which estimate was wrong?); `--compare` prints the table and exits 1 on it.

The mechanism class is a crank walker: one motor, a gear train, cranks, and legs whose pin rides on a crank (see
`sim/mjcf.py`). Other mechanisms (servo legs, wheels, arms) add their own model and gate: rules/simulation.md.
"""
import json
import os
import sys
import time

import numpy as np

from robotics_harness.core import config  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = config.project_root()
import robotics_harness.sim.mjcf as MX  # noqa: E402

TIP_DEG = 45.0          # FAIL: the body tilts past this (it has fallen over)
TILT_WARN = 15.0        # WARN: a wobble this large
MARGIN_FAIL = 1.0       # FAIL under it: the motor stalls in the walk
MARGIN_WARN = 1.5       # WARN under it: an estimate this close is no margin
FOOT_R = 10.0           # mm: a leg's floor contact within this of its foot point is the foot
SCREEN_DEG = 1.0        # part-part screening: one state per degree of crank over one turn
TOL = 0.25              # sim vs real: a measured value further than this (relative) from the model is a lesson
BIN_DEG = 3.0           # hull hits are confirmed on the real meshes once per pair per BIN_DEG of crank


def pose_of(spec, theta):
    """The sweep's crank pose number (0-24, motion.py: crank angle -2 pi k / 24 about +x) of a walking-turn angle."""
    a = float(np.dot(spec.WALK["axis"], [1.0, 0.0, 0.0])) * theta
    return (-a * 24 / (2 * np.pi)) % 24


def _id(model, kind, name):
    import mujoco
    return mujoco.mj_name2id(model, kind, name)


def simulate(spec, meshes, seconds=None, cache=None, reverse=False, record_every=4):
    """Run the walk. Returns (model, data, md, rec): rec has time series (t, chassis position mm, up vector, crank
    angle, motor torque N mm and speed rpm, floor contacts not by a foot) and the qpos per degree of crank over the
    last full turn."""
    import mujoco
    w = spec.WALK
    md = MX.build(spec, meshes, cache=cache)
    model = mujoco.MjModel.from_xml_string(md.xml)
    data = mujoco.MjData(model)
    seconds = float(seconds or w.get("seconds", 4.0))
    settle = float(w.get("settle", 0.4))
    jc = _id(model, mujoco.mjtObj.mjOBJ_JOINT, next(iter(w["cranks"])))
    qa = model.jnt_qposadr[jc]
    jm = _id(model, mujoco.mjtObj.mjOBJ_JOINT, w["motor"]["part"])
    vm = model.jnt_dofadr[jm]
    ich = _id(model, mujoco.mjtObj.mjOBJ_BODY, "chassis")
    feet = {n: _id(model, mujoco.mjtObj.mjOBJ_SITE, f"foot-{n}") for n in w["legs"]}
    pins = [(_id(model, mujoco.mjtObj.mjOBJ_SITE, f"leg-pin-{n}"), _id(model, mujoco.mjtObj.mjOBJ_SITE, f"pin-{n}"))
            for n in w["legs"]]
    leg_body = {_id(model, mujoco.mjtObj.mjOBJ_BODY, n): n for n in w["legs"]}
    rec = {k: [] for k in ("t", "pos", "up", "theta", "torque", "rpm", "pin_err")}
    floor = {}                                       # part -> [steps touching, deepest mm]
    nsteps = int(round(seconds / model.opt.timestep))
    for s in range(nsteps):
        t = data.time
        data.ctrl[0] = (-1.0 if reverse else 1.0) if t >= settle else 0.0
        if reverse:
            model.actuator_ctrlrange[0] = (-1.0, 1.0)
        mujoco.mj_step(model, data)
        if s % record_every:
            continue
        rec["t"].append(data.time)
        rec["pos"].append(data.xpos[ich] / MX.MM)
        rec["up"].append(data.xmat[ich].reshape(3, 3)[:, 2].copy())
        rec["theta"].append(float(data.qpos[qa]))
        rec["torque"].append(float(data.actuator_force[0]) / MX.MM)            # N mm at the pinion
        rec["rpm"].append(float(data.qvel[vm]) * 60 / (2 * np.pi))
        rec["pin_err"].append(max(np.linalg.norm(data.site_xpos[a] - data.site_xpos[b]) for a, b in pins) / MX.MM)
        if data.time > settle:
            for c in data.contact[:data.ncon]:
                g = c.geom2 if c.geom1 == 0 else c.geom1 if c.geom2 == 0 else None
                if g is None:
                    continue
                part = md.geom_part[g]
                b = model.geom_bodyid[g]
                if b in leg_body:
                    fp = data.site_xpos[feet[leg_body[b]]]
                    if np.linalg.norm(c.pos - fp) / MX.MM <= FOOT_R:
                        continue
                    part = f"{part} (not its foot)"
                f = floor.setdefault(part, [0, 0.0])
                f[0] += 1
                f[1] = max(f[1], -c.dist / MX.MM)
    rec = {k: np.asarray(v) for k, v in rec.items()}
    rec["floor"] = floor
    rec["record_dt"] = model.opt.timestep * record_every
    return model, data, md, rec


def turn_states(model, spec, rec, data_qpos_hist=None):
    """qpos at every SCREEN_DEG of crank over one turn: the ideal joint values (mjcf_export.qpos_at; the walk's
    constraint error is reported apart, rec['pin_err'])."""
    return [(a, MX.qpos_at(model, spec, np.radians(a))) for a in np.arange(0.0, 360.0, SCREEN_DEG)]


def quasi_static(model, spec, md, n=360):
    """The legs' own stride, body held level: per crank turn, the body moves by minus the lowest foot (the formula of
    sim/toy_leg_3d.py measure()). Returns (travel per turn mm, forward unit)."""
    import mujoco
    w = spec.WALK
    data = mujoco.MjData(model)
    sites = [_id(model, mujoco.mjtObj.mjOBJ_SITE, f"foot-{k}") for k in w["legs"]]
    F = []
    for a in np.linspace(0, 2 * np.pi, n, endpoint=False):
        data.qpos[:] = MX.qpos_at(model, spec, a)
        mujoco.mj_kinematics(model, data)
        F.append([data.site_xpos[i] / MX.MM for i in sites])
    F = np.transpose(np.asarray(F), (1, 0, 2))                # (legs, n, 3)
    lowest = F[:, :, 2].argmin(axis=0)
    nxt = (np.arange(n) + 1) % n
    dF = F[:, nxt, :2] - F[:, :, :2]
    ref = dF[lowest, np.arange(n)]
    fwd = np.asarray(w["forward"], float)[:2]
    return float(-(ref @ fwd).sum())


def reference_stride(w):
    """The project's own reference stride per crank turn (WALK["reference_stride"], mm, at the robot's scale), or
    None. A number the project computes from its leg model once, so the walk has something to compare with."""
    v = w.get("reference_stride")
    return float(v) if v is not None else None


def screen_parts(model, md, spec, meshes, states, only=None):
    """Part pairs whose hulls interpenetrate at some crank angle, confirmed on the real meshes. Skips pairs on one
    body, the meshing gears (check «gears» reads them finer, GEARS) and each leg with its own crank (the pin in its bore: the
    MuJoCo joint); only: just the pairs with one of these parts. Returns ({pair: (angle, overlap mm³)} confirmed, screened count, confirmations run)."""
    import mujoco
    import robotics_harness.cad.verify as CV
    w = spec.WALK
    gears = {CV.pair_key(*k) for k in getattr(spec, "GEARS", [])}
    skip = gears | {CV.pair_key(n, lg["crank"]) for n, lg in w["legs"].items()}
    m2 = mujoco.MjModel.from_xml_string(md.xml)
    m2.geom_contype[:] = 4
    m2.geom_conaffinity[:] = 4
    m2.geom_contype[0] = m2.geom_conaffinity[0] = 0              # no floor
    m2.body_contype[1:] = m2.body_conaffinity[1:] = 4            # the per-body masks are set at compile time
    m2.geom_margin[:] = 0.0
    m2.opt.disableflags |= mujoco.mjtDisableBit.mjDSBL_FILTERPARENT
    d2 = mujoco.MjData(m2)
    hits = {}                                                    # (pair, bin) -> (depth, angle, qpos)
    for a, q in states:
        d2.qpos[:] = q
        mujoco.mj_kinematics(m2, d2)
        mujoco.mj_collision(m2, d2)
        for c in d2.contact[:d2.ncon]:
            pa, pb = md.geom_part[c.geom1], md.geom_part[c.geom2]
            if pa == pb or not pa or not pb:
                continue
            k = CV.pair_key(pa, pb)
            if k in skip or (only and not (k & set(only))):
                continue
            key = (k, int(a // BIN_DEG))
            if key not in hits or -c.dist > hits[key][0]:
                hits[key] = (-c.dist, a, q)
    # confirm on the real meshes, a pair at a time: part a at every bin it hit, placed in part b's frame, as one
    # envelope of overlapping copies (cad_verify.envelope's trick); one gap query settles a pair that never touches,
    # and only a pair that does is read bin by bin for its overlap
    by_pair = {}
    for (k, _), (_, a, q) in hits.items():
        by_pair.setdefault(k, []).append((a, q))
    found, runs = {}, 0
    mf = {}
    for k, rows in sorted(by_pair.items(), key=lambda kv: sorted(kv[0])):
        na, nb = sorted(k, key=lambda n: len(meshes[n].faces))       # a: the smaller mesh, copied; b kept still
        Ts = []
        for a, q in sorted(rows, key=lambda r: r[0]):
            d2.qpos[:] = q
            mujoco.mj_kinematics(m2, d2)
            T = MX.part_poses(m2, d2, md, (na, nb))
            Ts.append((a, np.linalg.inv(T[nb]) @ T[na]))                 # a in b's STL frame
        if nb not in mf:
            mf[nb] = CV.base_manifold(meshes[nb])
        va, fa = np.asarray(meshes[na].vertices, float), np.asarray(meshes[na].faces, np.int64)
        V = np.vstack([va @ T[:3, :3].T + T[:3, 3] for _, T in Ts])
        F = np.vstack([fa + i * len(va) for i in range(len(Ts))])
        env = CV.Manifold(CV.Mesh(vert_properties=np.ascontiguousarray(V, np.float32),
                                  tri_verts=np.ascontiguousarray(F, np.uint32)))
        runs += 1
        if env.min_gap(mf[nb], 0.05) > 0.0:                             # never closer than 0.05 mm: clear
            continue
        if na not in mf:
            mf[na] = CV.base_manifold(meshes[na])
        for a, T in Ts:
            runs += 1
            v = CV.overlap(mf[na].transform(np.asarray(T, float)[:3, :]), mf[nb])
            key = tuple(sorted(k))
            if v > CV.EPS_VOL and (key not in found or v > found[key][1]):
                found[key] = (float(a), float(v))
    return found, len(hits), runs


def run(spec, meshes, seconds=None, cache=None, reverse=False, screen=True):
    """Everything check «walk» reports, as a dict."""
    w = spec.WALK
    t0 = time.perf_counter()
    model, data, md, rec = simulate(spec, meshes, seconds, cache, reverse)
    t_sim = time.perf_counter() - t0
    settle = float(w.get("settle", 0.4))
    t, pos, th = rec["t"], rec["pos"], rec["theta"]
    fwd = np.asarray(w["forward"], float)
    on = t >= settle + 0.6                                        # spun up
    turns = (th[on][-1] - th[on][0]) / (2 * np.pi) if on.sum() > 2 else 0.0
    dist = float((pos[on][-1] - pos[on][0]) @ fwd) if on.sum() > 2 else 0.0
    dur = float(t[on][-1] - t[on][0]) if on.sum() > 2 else 1.0
    side = float(np.linalg.norm((pos[on][-1] - pos[on][0])[:2] - ((pos[on][-1] - pos[on][0]) @ fwd) * fwd[:2])) if on.sum() > 2 else 0.0
    tilt = np.degrees(np.arccos(np.clip(rec["up"][:, 2], -1, 1)))
    eff = float(w.get("train_efficiency", 1.0))
    stall = float(w["motor"]["stall"])
    tq = np.abs(rec["torque"][on] if on.any() else rec["torque"])     # a reversed motor pushes the other way
    peak = float(tq.max()) if len(tq) else 0.0
    i_pk = int(np.argmax(tq)) if len(tq) else 0
    need = peak / eff
    res = dict(
        seconds=float(t[-1]), sim_wall_s=round(t_sim, 1), mass_g=round(sum(g for _, g, _ in md.masses), 1),
        speed_mm_s=dist / dur, turns=turns, crank_rpm=abs(turns) / dur * 60 if dur else 0.0,
        stride_mm_per_turn=dist / abs(turns) if abs(turns) > 0.05 else 0.0, sideways_mm=side,
        tilt_max_deg=float(tilt.max()), tilt_walk_deg=float(tilt[on].max()) if on.any() else float(tilt.max()),
        torque_peak_Nmm=peak, torque_mean_Nmm=float(tq.mean()) if len(tq) else 0.0,
        torque_need_Nmm=need, stall_Nmm=stall, margin=stall / need if need > 0 else float("inf"),
        peak_pose=pose_of(spec, rec["theta"][on][i_pk]) if on.any() and len(tq) else 0.0,
        rpm_min=float(abs(rec["rpm"][on]).min()) if on.any() else 0.0, free_rpm=float(w["motor"]["free_rpm"]),
        pin_err_max_mm=float(rec["pin_err"][on].max()) if on.any() else 0.0,
        floor={k: {"share": v[0] / max(1, len(t)), "depth_mm": v[1]} for k, v in rec["floor"].items()},
        efficiency=eff, friction=MX.friction(w)[0], friction_source=MX.friction(w)[1],
        mass_computed_g=round(md.mass_computed_g, 1) if md.mass_computed_g else None,
        measured={k: list(v) for k, v in MX.measured(w).items()},
        masses=[(n, round(g, 2), s) for n, g, s in md.masses])
    res["quasi_static_mm_per_turn"] = quasi_static(model, spec, md)
    res["toy_leg_mm_per_turn"] = reference_stride(w)
    if screen:
        t1 = time.perf_counter()
        found, nscr, runs = screen_parts(model, md, spec, meshes, turn_states(model, spec, rec))
        res["contacts"] = {f"{a} x {b}": {"pose": pose_of(spec, np.radians(d)), "overlap_mm3": v}
                           for (a, b), (d, v) in found.items()}
        res["screened_hits"], res["confirmed_runs"] = nscr, runs
        res["screen_s"] = round(time.perf_counter() - t1, 1)
    return res


def compare(res):
    """Rows (what, sim, real, source, relative gap, within TOL) for every WALK["measured"] value that can be set next
    to the model: the weighed mass against the computed one, the measured speed and stride against the simulation's."""
    m = res.get("measured") or {}
    rows = []
    sims = {"mass_g": ("mass (g)", res.get("mass_computed_g")),
            "speed_mm_s": ("speed forward (mm/s)", res["speed_mm_s"]),
            "stride_mm_per_turn": ("stride (mm per crank turn)", res["stride_mm_per_turn"])}
    for k, (what, sim) in sims.items():
        if k in m and sim is not None:
            real, src = m[k]
            gap = (sim - real) / abs(real) if real else float("inf")
            rows.append(dict(key=k, what=what, sim=float(sim), real=float(real), source=src, gap=gap,
                             ok=abs(gap) <= TOL))
    return rows


def compare_lines(rows):
    out = [f"  sim vs real (within {TOL:.0%}):"]
    for r in rows:
        out.append(f"    {r['what']:28s} sim {r['sim']:8.1f}  real {r['real']:8.1f}  {r['gap']:+5.0%}  "
                   f"{'ok' if r['ok'] else 'OFF'}  ({r['source']})")
    return out


def report(res, rep):
    """Check 21 lines into a cad_verify Report."""
    est = "computed"
    q, toy = res["quasi_static_mm_per_turn"], res.get("toy_leg_mm_per_turn")
    m = res.get("measured") or {}
    mass = (f"robot {res['mass_g']:.0f} g (weighed: {m['mass_g'][1]})" if "mass_g" in m else
            f"robot {res['mass_g']:.0f} g (computed from the sliced plates and datasheets, not measured)")
    rep.lines.append(f"  inputs: {mass}, foot friction {res['friction']:.2f} "
                     f"({res.get('friction_source', 'literature, not measured')}), motor stall {res['stall_Nmm']:.0f} N mm "
                     f"and {res['free_rpm']:.0f} rpm free (its sellers' figures), printed train {res['efficiency']:.0%} "
                     f"efficient (literature)")
    walk = (f"{res['speed_mm_s']:.1f} mm/s forward ({est}), {res['stride_mm_per_turn']:.1f} mm per crank turn at "
            f"{res['crank_rpm']:.0f} rpm; the legs' quasi-static stride {q:.1f} mm/turn"
            + (f", reference {toy:.1f} mm/turn" if toy else "")
            + f"; sideways drift {res['sideways_mm']:.1f} mm over {res['turns']:.1f} turns")
    if abs(res["turns"]) < 0.5:
        rep.fail(f"walk: the cranks did not turn ({res['turns']:.2f} turns): the motor stalls ({est} inputs)")
    elif res["stride_mm_per_turn"] <= 0.2 * max(q, 1e-6):
        rep.fail(f"walk: it does not walk forward: {walk}")
    elif res["stride_mm_per_turn"] < 0.6 * q:
        rep.warn(f"walk: its feet slip (stride under 60 % of the legs' own): {walk}")
    else:
        rep.ok(f"walk: {walk}")
    tilt = f"largest body tilt {res['tilt_walk_deg']:.1f}° while walking ({res['tilt_max_deg']:.1f}° overall)"
    if res["tilt_max_deg"] > TIP_DEG:
        rep.fail(f"walk: it tips over: {tilt}")
    elif res["tilt_walk_deg"] > TILT_WARN:
        rep.warn(f"walk: it wobbles: {tilt}")
    else:
        rep.ok(f"walk: does not tip: {tilt}")
    mg = (f"motor torque margin {res['margin']:.2f} ({est}): motor stall {res['stall_Nmm']:.0f} N mm over a peak of "
          f"{res['torque_peak_Nmm']:.1f} N mm (mean {res['torque_mean_Nmm']:.1f}) near crank pose {res['peak_pose']:.1f}, "
          f"/ {res['efficiency']:.0%} train efficiency = {res['torque_need_Nmm']:.1f}; slowest {res['rpm_min']:.0f} of "
          f"{res['free_rpm']:.0f} rpm")
    if res["margin"] < MARGIN_FAIL:
        rep.fail(f"walk: {mg}")
    elif res["margin"] < MARGIN_WARN:
        rep.warn(f"walk: {mg}")
    else:
        rep.ok(f"walk: {mg}")
    fl = {k: v for k, v in res["floor"].items()}
    if fl:
        rep.warn("walk: touches the table besides the feet: " + "; ".join(
            f"{k} {v['share']:.0%} of the time, {v['depth_mm']:.2f} mm deep" for k, v in sorted(fl.items())))
    else:
        rep.ok("walk: only the feet touch the table")
    if "contacts" in res:
        how = (f"hulls over one crank turn every {SCREEN_DEG:g}°, {res['screened_hits']} hull hits, "
               f"settled on the meshes in {res['confirmed_runs']} queries, {res.get('screen_s', 0):.0f} s")
        if res["contacts"]:
            for k, v in sorted(res["contacts"].items()):
                rep.fail(f"walk: {k} overlap {v['overlap_mm3']:.3f} mm³ at crank pose {v['pose']:.1f} (between the "
                         f"sweep's poses; {how})")
        else:
            rep.ok(f"walk: no part touches another between the sweep's poses ({how})")
    rows = compare(res)
    if rows:
        rep.lines.extend(compare_lines(rows))
        off = [r for r in rows if not r["ok"]]
        if off:
            rep.warn("walk: the model does not match the robot: " + "; ".join(
                f"{r['what']} sim {r['sim']:.1f}, real {r['real']:.1f} ({r['gap']:+.0%})" for r in off)
                + ": a lesson for step-close (which estimate was wrong?)")
        else:
            rep.ok(f"walk: the model matches the robot within {TOL:.0%} ({', '.join(r['key'] for r in rows)})")
    rep.lines.append("  not modelled: the batteries. The motor is taken at its rated voltage; cells that sag under load give less "
                     "torque than this margin says")
    rep.lines.append(f"  sim {res['seconds']:.1f} s simulated in {res['sim_wall_s']:.0f} s; pin-to-leg error "
                     f"{res['pin_err_max_mm']:.3f} mm (the joints' softness)")


def check(spec, meshes, rep, only=None, spec_dir="."):
    """cad_verify check «walk»: only for a spec with WALK, and only on a whole-robot run (no --only)."""
    if not hasattr(spec, "WALK"):
        return
    rep.head("walk", "a few seconds; inputs computed: `sim/walk.py`")
    if only:
        rep.lines.append("  skipped: --only (the walk needs the whole robot)")
        return
    try:
        import mujoco  # noqa: F401
    except ImportError:
        rep.warn("walk: mujoco is not installed (uv sync)")
        return
    res = run(spec, meshes, cache=os.path.join(spec_dir, "out", "mjcf", "hulls"))
    report(res, rep)
    with open(os.path.join(spec_dir, "out", "walk.json"), "w") as f:
        json.dump(res, f, indent=1, default=float)


def main():
    import argparse
    import robotics_harness.cad.verify as CV
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--json", default=None)
    ap.add_argument("--reverse", action="store_true", help="motor wired the other way (the check must FAIL)")
    ap.add_argument("--no-screen", action="store_true", help="skip the part-part screening")
    ap.add_argument("--compare", action="store_true",
                    help='only the simulation next to WALK["measured"]: exit 1 when a value is off by more than TOL')
    a = ap.parse_args()
    spec, meshes = MX.load(a.spec)
    d = os.path.dirname(os.path.abspath(a.spec))
    if a.compare and not set(MX.measured(spec.WALK)) & {"mass_g", *MX.MEASURED_OBSERVED}:
        print('nothing to compare: WALK["measured"] has no mass_g, speed_mm_s or stride_mm_per_turn '
              "(rules/simulation.md «Calibrating»)")
        sys.exit(2)
    res = run(spec, meshes, a.seconds, os.path.join(d, "out", "mjcf", "hulls"), a.reverse,
              not (a.no_screen or a.compare))
    if a.compare:
        rows = compare(res)
        print("\n".join(compare_lines(rows)))
        sys.exit(0 if all(r["ok"] for r in rows) else 1)
    rep = CV.Report()
    rep.head("walk")
    report(res, rep)
    print("\n".join(rep.lines))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(res, f, indent=1, default=float)
    sys.exit(1 if rep.fails else 0)


if __name__ == "__main__":
    main()
