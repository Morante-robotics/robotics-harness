"""rh viewer: the page's data from a synthetic crank walker (a box chassis, one crank, one leg, a bought screw). Nothing
of a real robot: groups, names, colours, motor, forward and the crank table all come from the spec. The browser part
(smoke.mjs) runs when node and the network are there."""
import json
import math
import os
import shutil
import subprocess
import types

import numpy as np
import pytest
import trimesh

mujoco = pytest.importorskip("mujoco")
from robotics_harness.sim.viewer import build as V  # noqa: E402

A0 = np.array([12.0, 0.0, 38.0])        # the crank pin at pose 0 (crank centre y 0, z 30)
P = np.array([12.0, -20.0, 20.0])       # the leg's pivot on the chassis


def rod(a, b, r):
    a, b = np.asarray(a, float), np.asarray(b, float)
    m = trimesh.creation.cylinder(radius=r, segment=[a, b], sections=24)
    return m


def walker():
    chassis = trimesh.creation.box((20, 40, 20))
    chassis.apply_translation((0, 0, 30))
    crank = rod((8, 0, 30), (11, 0, 30), 9)
    leg = rod(A0, A0 + 2 * (P - A0), 1.5)
    screw = rod((-3, 0, 40), (3, 0, 40), 1.0)
    parts = {"chassis": {"mesh": chassis}, "crank": {"mesh": crank}, "leg": {"mesh": leg},
             "screw": {"mesh": screw, "hardware": True, "label": "M2 screw"}}
    spec = types.SimpleNamespace(
        PARTS=parts, MOTION=[0],
        LABELS={"en": {"chassis": "body shell"}}, PRINT_COLOUR={"chassis": "red"}, OPENINGS={"parts": ["chassis"]},
        WALK={"axis": [-1.0, 0.0, 0.0], "forward": [0.0, -1.0, 0.0],
              "cranks": {"crank": {"centre": (0.0, 30.0)}}, "gears": {},
              "legs": {"leg": {"pivot": P.tolist(), "pin": A0.tolist(), "crank": "crank", "pose0": np.eye(4)}},
              "motor": {"part": "crank", "stall": 30.0, "free_rpm": 100.0, "rotor": 1e-7, "gearbox": 1.0, "volt": 3.0},
              "mass": {"screw": (0.5, "datasheet")}})
    return spec, {n: p["mesh"] for n, p in parts.items()}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    spec, meshes = walker()
    out = str(tmp_path_factory.mktemp("viewer"))
    V.web_model(spec, meshes, out)
    model = mujoco.MjModel.from_xml_path(os.path.join(out, "robot.xml"))
    report = os.path.join(out, "verify-result.txt")
    with open(report, "w") as f:
        f.write("cad_verify: FAIL (1 failures, 2 warnings)\n\n== 2 motion\n"
                "  FAIL  chassis × leg: overlap 3.0 mm³ (at 0)\n"
                "  WARN  chassis × crank: gap 0.10 mm < 0.2 (at 0): coarse, fixed parts with no fit\n"
                "== 6 print orientation\n  WARN  leg: lies on its side\n")
    meta = V.build_json(spec, meshes, model, report, title="Test walker")
    json.dumps(meta)
    return spec, out, model, meta


def test_web_model_changes_only_timestep_and_motor_range(built):
    _, out, model, meta = built
    assert model.opt.timestep == V.WEB_TIMESTEP and tuple(model.actuator_ctrlrange[0]) == (-1.0, 1.0)
    assert sorted(os.listdir(os.path.join(out, "meshes"))) == ["chassis.stl", "crank.stl", "leg.stl", "screw.stl"]
    stall, wfree = V.motor_line(model)
    assert stall == pytest.approx(0.03) and wfree * 60 / (2 * math.pi) == pytest.approx(100.0)
    assert meta["motor"]["volt"] == 3.0 and meta["motor"]["joint"] == "crank"


def test_parts_take_group_name_and_colour_from_the_spec(built):
    _, _, _, meta = built
    g = {e["part"]: e for e in meta["geoms"]}
    assert set(g) == {"chassis", "crank", "leg", "screw"}
    assert (g["chassis"]["group"], g["crank"]["group"], g["leg"]["group"], g["screw"]["group"]) == \
        ("shells", "moving", "moving", "bought")
    assert g["chassis"]["label"] == "body shell" and g["screw"]["label"] == "M2 screw" and g["crank"]["label"] == "crank"
    assert g["chassis"]["colour"].startswith("#") and g["crank"]["colour"] is None
    assert meta["title"] == "Test walker" and meta["legs"] == 1 and meta["forward"] == [0.0, -1.0, 0.0]


def test_crank_table_holds_the_leg_on_its_pin(built):
    """Every degree of the table satisfies the model's constraints, and pose k is the angle rh walk calls pose k."""
    spec, _, model, meta = built
    c = meta["crank"]
    assert len(c["q"]) == 360 and c["first"] == "crank" and len(c["pose_deg"]) == 24
    d = mujoco.MjData(model)
    for deg in (0, 45, 90, 200, 330):
        d.qpos[:7] = c["base_qpos"]
        d.qpos[7:] = c["q"][deg]
        mujoco.mj_fwdPosition(model, d)
        assert np.abs(d.efc_pos[:d.ne]).max() < 1e-6, deg
    from robotics_harness.sim.walk import pose_of
    for k in (0, 5, 13):
        assert pose_of(spec, math.radians(c["pose_deg"][k])) == pytest.approx(k, abs=0.05)


def test_warnings_fail_rows_and_fit_warnings_only(built):
    _, _, model, meta = built
    w = meta["warnings"]
    assert [i["level"] for i in w] == ["fail", "warn"] and w[1]["kind"] == "coarse" and w[1]["gap"] == 0.10
    assert meta["report"]["n_fail"] == 1 and meta["report"]["n_warn"] == 1
    for i in w:
        assert i["anchors"] and i["anchors"][0]["body"] == "chassis"    # the marker follows the part that stays put
        assert mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, i["anchors"][0]["body"]) >= 0


def test_selftest_walk_is_repeatable(built):
    _, _, model, meta = built
    st = meta["selftest"]
    again = V.selftest(model, 0, meta["forward"], meta["crank"]["first"])
    assert again == st and abs(st["crank_rad"]) > 1.0          # the motor turned the crank


def test_patch_xml_refuses_a_model_it_does_not_know():
    with pytest.raises(SystemExit):
        V.patch_xml('<mujoco>\n<option timestep="0.00025"/>\n</mujoco>')


@pytest.mark.skipif(not shutil.which("node"), reason="no node")
def test_the_browser_engine_agrees(built, tmp_path):
    """smoke.mjs on the page's folder: MuJoCo's WebAssembly build repeats Python's walk (needs the network once)."""
    _, out, _, meta = built
    try:
        V.vendor(out)
    except Exception as e:                                   # noqa: BLE001  (offline: the Python checks above stand)
        pytest.skip(f"downloads unavailable: {e}")
    with open(os.path.join(out, "viewer.json"), "w") as f:
        json.dump(meta, f)
    r = subprocess.run(["node", os.path.join(V.HERE, "smoke.mjs"), out], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
