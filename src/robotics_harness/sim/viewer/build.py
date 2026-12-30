"""Live viewer: the robot's MuJoCo model (the one check «walk» walks, `rh mjcf`) running in the browser, every part drawn
from its real STL and the warnings of `rh verify`'s report marked on their parts. It walks, can be pushed, slowed
down, run on another floor or motor voltage, and stopped at any of the 24 crank poses. Needs a spec with WALK.

    rh viewer cad/robot/verify.py [--out DIR] [--model DIR] [--report FILE] [--smoke]

Writes into DIR (default <spec folder>/out/viewer, not committed): robot.xml and meshes/ (the published model,
`rh mjcf --publish`, with timestep 1 ms and the motor's ctrlrange -1..1), viewer.json (what the page needs besides
the physics), index.html (web.html), three.js r147 and MuJoCo's WebAssembly build (mujoco.js, mujoco.wasm: both
downloaded once into the user cache, sha256-checked). --model takes an existing `rh mjcf --publish` folder instead of
building the model again (CI publishes one). --smoke runs smoke.mjs in node on the result: the browser engine
against Python's MuJoCo. The page needs http (python3 -m http.server --directory DIR); a project's CI can publish
DIR on GitHub Pages (the template's viewer.yml).

Everything the page shows comes from the spec and the profile, nothing from a particular robot:
  parts     one entry per visual geom: its LABELS["en"] name (else PARTS label, else the file name), its group and
            its colour (PRINT_COLOUR, as the figures draw it; parts without one get a hue each on the page)
  groups    shells (the printed parts of OPENINGS["parts"]: «See inside» hides them, «See-through» fades them),
            moving (WALK cranks, gears and legs), fixed (every other printed part), bought (hardware)
  motor     WALK["motor"]: stall torque and free speed; its supply voltage "volt" (V) when the spec gives it, else
            the slider is in % of the rated voltage
  forward   WALK["forward"] (default -Y, the model's frame): distance and speed count along it
  crank     qpos at every 1° of crank (rh mjcf's qpos_at), so the pose slider needs no physics; crank pose k is the
            walking-turn angle that `rh walk` calls pose k
  warnings  the FAIL rows of the report and its WARN rows from checks «motion» and «joints», each anchored where
            its two parts come closest at pose 0, in that part's body frame
  title     harness.toml [project] name
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

from robotics_harness.core import config
from robotics_harness.sim import mjcf as MX

HERE = os.path.dirname(os.path.abspath(__file__))
WEB_TIMESTEP = 1e-3        # s: the browser keeps up at 1 ms; check «walk» uses the spec's (default 0.25 ms)
SELFTEST_S = 2.0           # s of walking recorded in viewer.json for smoke.mjs to repeat in the browser engine
MUJOCO_VERSION = "3.10.0"  # the same as the Python pin (pyproject.toml, extra «sim»)
MUJOCO_TGZ = (f"https://registry.npmjs.org/@mujoco/mujoco/-/mujoco-{MUJOCO_VERSION}.tgz",
              "eb244d819def9486f01d319ccdfedaec9038963001887faeabe437ac4695eef5")
THREE = "https://cdn.jsdelivr.net/npm/three@0.147.0/"     # r147: the last with classic scripts (a plain <script src>)
THREE_FILES = [("build/three.min.js", "f34446bf875b5fb0dcd93819ffe1d9e182d46634ee855f5d904c6c4ac7cdbc95"),
               ("examples/js/controls/OrbitControls.js", "b4c6e53f98538535b11fd6655627d47fb5877b3ad972568bff0a7026c4b6d5c4"),
               ("examples/js/environments/RoomEnvironment.js", "251b4e779abb5b432f99a326878fe239747c1fe55f390933085fc3deb20d2cea"),
               ("examples/js/utils/BufferGeometryUtils.js", "4067811f8e298eab9c49c981f3f3b7db322df21ad523b6b2c26488158cc0cb24")]
FIT_CHECKS = ("motion", "joints")     # the report's checks whose WARN rows are fit problems a builder wants to see on the part

WEB_NOTE = """web viewer model: made by rh viewer from the published model (rh mjcf --publish). Two attributes differ, nothing
 else: timestep 1 ms and the motor's ctrlrange -1..1 (it was 0..1). ctrl = supply voltage / rated voltage; a negative
 ctrl is the motor's leads swapped. Exact for a DC motor: stall torque and free speed both scale with the voltage u, and
 the actuator (force = gain*ctrl + biasprm[2]*w, gain = stall, biasprm[2] = -stall/w_free) is that line, linear in u."""


# ---- downloads (once, into the user cache, checked)
def cache_dir():
    d = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "robotics-harness", "viewer")
    os.makedirs(d, exist_ok=True)
    return d


def fetch(url, sha):
    """The bytes at url, which must hash to sha (sha256); kept in the cache by their hash."""
    path = os.path.join(cache_dir(), sha)
    if not os.path.exists(path):
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
        got = hashlib.sha256(data).hexdigest()
        if got != sha:
            sys.exit(f"rh viewer: {url}: sha256 {got}, expected {sha}")
        with open(path + ".part", "wb") as f:
            f.write(data)
        os.replace(path + ".part", path)
    return open(path, "rb").read()


def vendor(out):
    """three-r147.js (the four classic scripts the page uses, concatenated) and mujoco.js / mujoco.wasm into out."""
    with open(os.path.join(out, "three-r147.js"), "wb") as f:
        for name, sha in THREE_FILES:
            f.write(fetch(THREE + name, sha) + b"\n")
    tgz = os.path.join(cache_dir(), MUJOCO_TGZ[1])
    fetch(*MUJOCO_TGZ)
    with tarfile.open(tgz) as t:
        for name in ("mujoco.js", "mujoco.wasm"):
            src = t.extractfile(f"package/{name}")
            with open(os.path.join(out, name), "wb") as f:
                shutil.copyfileobj(src, f)


# ---- what the page shows of each part
def moving_parts(spec):
    w = spec.WALK
    return set(w["cranks"]) | set(w["gears"]) | set(w["legs"]) | {p for g in w["gears"].values() for p in g.get("with", [])}


def group(n, spec, moving):
    p = spec.PARTS[n]
    if p.get("hardware"):
        return "bought"
    if n in (getattr(spec, "OPENINGS", None) or {}).get("parts", []):
        return "shells"
    return "moving" if n in moving else "fixed"


def label(n, spec):
    lab = (getattr(spec, "LABELS", None) or {}).get("en", {}).get(n)
    return lab or spec.PARTS[n].get("label") or n.replace("-", " ")


def colour(n, spec):
    """The part's filament as a hex colour (PRINT_COLOUR, figures' PRINT_HEX), or None: the page gives it a hue."""
    from robotics_harness.core.figures import PRINT_HEX
    c = (getattr(spec, "PRINT_COLOUR", None) or {}).get(n)
    return PRINT_HEX.get(c, c) if c else None


# ---- the report's warnings
def parse_report(path):
    """(head, rows): the «cad_verify:» line of an `rh verify` report and its FAIL/WARN rows as (level, check, text)."""
    from robotics_harness.cad.verify import Report
    if not path or not os.path.exists(path):
        return "", []
    txt = open(path).read().splitlines()
    head = next((ln for ln in txt if ln.startswith("cad_verify:")), "")
    sec, raw = None, []
    for ln in txt:
        if ln.startswith("== "):
            sec = Report.section(ln)
            continue
        m = re.match(r"\s+(FAIL|WARN)\s+(.*)", ln)
        if m:
            raw.append((m.group(1), sec, m.group(2)))
    return head, raw


def select_issues(raw, known, closest):
    """The warnings the page shows. known: the part names; closest(a, b) -> (point mm, distance mm) where the two parts
    come closest at pose 0. Rows naming two parts («a × b: ...») get a marker there; FAIL rows always show, WARN rows
    of FIT_CHECKS only (orientation and wall notes are not about where two parts meet)."""
    issues = []
    for lvl, sec, msg in raw:
        if lvl == "WARN" and sec not in FIT_CHECKS:
            continue
        pair = re.match(r"(\S+) × (\S+?)(?: \(.*?\))?: (.*)", msg)
        if not pair or pair.group(1) not in known or pair.group(2) not in known:
            issues.append(dict(level=lvl.lower(), kind="other", parts=[], at=[], text=msg[:200]))
            continue
        a, b, rest = pair.groups()
        at, dist = closest(a, b)
        kind = ("fail" if lvl == "FAIL" else "unmeasured" if "not measured" in rest
                else "coarse" if "coarse" in rest else "other")
        g = re.search(r"gap ([\d.]+) mm", rest)
        issues.append(dict(level=lvl.lower(), kind=kind, parts=[a, b], at=[at], dist=round(dist, 2),
                           gap=float(g.group(1)) if g else None, text=rest[:200]))
    issues.sort(key=lambda i: i["level"] != "fail")
    return issues


# ---- the model
def patch_xml(xml):
    """The web model's two changes to the published XML (timestep, motor range), and a note saying so."""
    xml, n1 = re.subn(r'(<option [^>]*?timestep=")[^"]*(")', rf"\g<1>{WEB_TIMESTEP:g}\g<2>", xml, count=1)
    xml, n2 = re.subn(r'(<general name="motor"[^>]*?ctrlrange=")0 1(")', r"\g<1>-1 1\g<2>", xml, count=1)
    if n1 != 1 or n2 != 1:
        sys.exit("rh viewer: the model has no <option timestep=...> or no motor with ctrlrange=\"0 1\"")
    head, rest = xml.split("\n", 1)
    return head + "\n<!--\n" + WEB_NOTE.replace("--", "- -") + "\n-->\n" + rest


def web_model(spec, meshes, out, model_dir=None, cache=None):
    """robot.xml + meshes/ in out: from model_dir (an `rh mjcf --publish` folder) or built from the CAD."""
    mdir = os.path.join(out, "meshes")
    shutil.rmtree(mdir, ignore_errors=True)
    if model_dir:
        xml = open(os.path.join(model_dir, "robot.xml")).read()
        shutil.copytree(os.path.join(model_dir, "meshes"), mdir)
    else:
        visual = {}
        md = MX.build(spec, meshes, cache=cache, visual=visual)
        tmp = os.path.join(out, "_publish")
        xml = open(MX.write_model(md, tmp, visual)).read()
        shutil.move(os.path.join(tmp, "meshes"), mdir)
        shutil.rmtree(tmp)
    with open(os.path.join(out, "robot.xml"), "w") as f:
        f.write(patch_xml(xml))


def motor_line(model):
    """(stall N m, free speed rad/s) of the model's one actuator, checked to be the DC motor's line on -1..1."""
    import numpy as np
    assert model.nu == 1 and model.actuator_biastype[0] == 1 and model.actuator_gaintype[0] == 0
    gain, bias = model.actuator_gainprm[0], model.actuator_biasprm[0]
    assert gain[0] > 0 and bias[0] == 0 and bias[1] == 0 and bias[2] < 0, (gain[:3], bias[:3])
    assert np.allclose(model.actuator_ctrlrange[0], (-1, 1)), model.actuator_ctrlrange[0]
    return float(gain[0]), float(-gain[0] / bias[2])


def selftest(model, keyframe, forward, crank_joint):
    """SELFTEST_S of walking at ctrl 1 from the keyframe, in Python's MuJoCo: where the chassis got (mm along forward)
    and the crank's angle; smoke.mjs repeats it in the browser's engine."""
    import mujoco
    import numpy as np
    d = mujoco.MjData(model)
    mujoco.mj_resetDataKeyframe(model, d, keyframe)
    d.ctrl[0] = 1.0
    x0 = d.qpos[:2].copy()
    while d.time < SELFTEST_S - 1e-9:
        mujoco.mj_step(model, d)
    qa = model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, crank_joint)]
    return dict(seconds=SELFTEST_S, forward_mm=round(float(np.dot(d.qpos[:2] - x0, forward[:2]) * 1000), 3),
                crank_rad=round(float(d.qpos[qa]), 5))


def build_json(spec, meshes, model, report=None, title=None):
    """viewer.json: everything the page needs besides robot.xml (the module docstring lists it)."""
    import mujoco
    import numpy as np
    import trimesh
    from scipy.spatial import cKDTree
    w = spec.WALK
    O = mujoco.mjtObj
    name = lambda kind, i: mujoco.mj_id2name(model, kind, i)   # noqa: E731
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    moving = moving_parts(spec)

    geoms = []
    for g in range(model.ngeom):
        if model.geom_group[g] != 1:
            continue
        n = name(O.mjOBJ_GEOM, g)
        geoms.append(dict(geom=n, part=n, body=name(O.mjOBJ_BODY, int(model.geom_bodyid[g])), group=group(n, spec, moving),
                          label=label(n, spec), colour=colour(n, spec), moving=n in moving,
                          bought=bool(spec.PARTS[n].get("hardware"))))

    stall, wfree = motor_line(model)
    mo = w["motor"]
    forward = [float(x) for x in w.get("forward", [0.0, -1.0, 0.0])]
    first = next(iter(w["cranks"]))

    # crank table: qpos of every joint but the free one at every 1° of the walking turn
    q0 = model.qpos0.copy()
    joints = [name(O.mjOBJ_JOINT, j) for j in range(1, model.njnt)]
    assert [int(model.jnt_qposadr[j]) for j in range(1, model.njnt)] == list(range(7, model.nq)), "joints are not 1-dof in order"
    table = np.array([MX.qpos_at(model, spec, math.radians(a))[7:] for a in range(360)])
    sign = float(np.dot(w["axis"], [1.0, 0.0, 0.0]))
    pose_deg = [round(math.degrees(-sign * 2 * math.pi * k / 24)) % 360 for k in range(24)]   # rh walk's pose k

    # warnings, anchored in a part's body frame (m): at qpos 0 every body frame is the world's
    from robotics_harness.cad.verify import poses_at
    pose0 = poses_at(spec, list(getattr(spec, "MOTION", [0]))[0])

    def placed(n):
        m = meshes[n].copy()
        m.apply_transform(pose0[n])
        return m

    def closest(a, b):
        A, B = placed(a), placed(b)
        pa = np.vstack([A.vertices, trimesh.sample.sample_surface(A, 3000, seed=0)[0]])
        pb = np.vstack([B.vertices, trimesh.sample.sample_surface(B, 3000, seed=0)[0]])
        d, j = cKDTree(pb).query(pa)
        i = int(np.argmin(d))
        return ((pa[i] + pb[j[i]]) / 2).round(2).tolist(), float(d[i])

    head, raw = parse_report(report)
    issues = select_issues(raw, set(meshes), closest)
    body_of = {g["part"]: g["body"] for g in geoms}
    ich = mujoco.mj_name2id(model, O.mjOBJ_BODY, "chassis")
    for it in issues:
        part = next((p for p in it["parts"] if body_of.get(p) == "chassis"), it["parts"][0] if it["parts"] else None)
        if part is None or part not in body_of:
            it["anchors"] = []
            continue
        body = body_of[part]
        o = data.xpos[mujoco.mj_name2id(model, O.mjOBJ_BODY, body)] - data.xpos[ich]
        it["anchors"] = [dict(part=part, body=body, local=np.round(np.asarray(p) * MX.MM - o, 6).tolist()) for p in it["at"]]
    date = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(report))) if report and os.path.exists(report) else ""
    ifl = mujoco.mj_name2id(model, O.mjOBJ_GEOM, "floor")
    return dict(
        version=1, mujoco=MUJOCO_VERSION, title=title or config.get("project", "name", "") or "Robot",
        model=dict(xml="robot.xml", meshes="meshes/", timestep=model.opt.timestep),
        report=dict(head=head, date=date, n_fail=sum(i["level"] == "fail" for i in issues),
                    n_warn=sum(i["level"] == "warn" for i in issues)),
        geoms=geoms, forward=forward, legs=len(w["legs"]),
        floor=dict(geom="floor", friction=[round(float(x), 6) for x in model.geom_friction[ifl]]),
        motor=dict(actuator=name(O.mjOBJ_ACTUATOR, 0), joint=mo["part"], volt=mo.get("volt"), keyframe=0,
                   keyframe_name=name(O.mjOBJ_KEY, 0), stall_torque_Nmm=round(stall * 1e3, 3),
                   free_rpm=round(wfree * 60 / (2 * math.pi), 3), ctrl_range=[-1, 1]),
        crank=dict(step_deg=1, base_qpos=np.round(q0[:7], 8).tolist(), joints=joints, qpos_first=7, first=first,
                   pose_deg=pose_deg, q=np.round(table, 8).tolist()),
        warnings=issues,
        selftest=selftest(model, 0, forward, first))


def smoke(out):
    """smoke.mjs on out in node: exit status 0 when the browser engine agrees with Python's."""
    node = shutil.which("node")
    if not node:
        print("rh viewer --smoke: no node on PATH, smoke test not run")
        return 1
    return subprocess.run([node, os.path.join(HERE, "smoke.mjs"), out]).returncode


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec", help="the robot's verify.py (with WALK)")
    ap.add_argument("--out", default=None, help="the page's folder (default <spec folder>/out/viewer)")
    ap.add_argument("--model", default=None, help="an existing `rh mjcf --publish` folder: skips building the model")
    ap.add_argument("--report", default=None, help="the rh verify report whose warnings to mark "
                    "(default <spec folder>/verify-result.txt)")
    ap.add_argument("--smoke", action="store_true", help="then check the page's physics in node (smoke.mjs)")
    a = ap.parse_args()
    t0 = time.time()
    spec_dir = os.path.dirname(os.path.abspath(a.spec))
    out = os.path.abspath(a.out or os.path.join(spec_dir, "out", "viewer"))
    report = os.path.abspath(a.report or os.path.join(spec_dir, "verify-result.txt"))
    os.makedirs(out, exist_ok=True)
    vendor(out)
    spec, meshes = MX.load(a.spec)
    if not getattr(spec, "WALK", None):
        sys.exit(f"rh viewer: {a.spec} has no WALK block: the viewer runs the model `rh mjcf` builds from it")
    web_model(spec, meshes, out, os.path.abspath(a.model) if a.model else None,
              cache=os.path.join(spec_dir, "out", "mjcf", "hulls"))
    import mujoco
    model = mujoco.MjModel.from_xml_path(os.path.join(out, "robot.xml"))
    meta = build_json(spec, meshes, model, report)
    with open(os.path.join(out, "viewer.json"), "w") as f:
        json.dump(meta, f, separators=(",", ":"))
    shutil.copyfile(os.path.join(HERE, "web.html"), os.path.join(out, "index.html"))
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print(f"viewer: {len(meta['geoms'])} parts, {len(meta['warnings'])} warnings, {size / 1e6:.1f} MB in {out} "
          f"({time.time() - t0:.0f} s)\n  open: python3 -m http.server 8766 --bind 127.0.0.1 --directory {out}")
    if a.smoke:
        sys.exit(smoke(out))


if __name__ == "__main__":
    main()
