"""sim: the walk gate's verdicts (check «walk») from a simulation result, and the mass properties MuJoCo is given."""
import numpy as np
import pytest
import trimesh

from robotics_harness.cad.verify import Report
from robotics_harness.sim import mjcf, walk

GOOD = {"quasi_static_mm_per_turn": 20.0, "toy_leg_mm_per_turn": None, "mass_g": 120, "friction": 0.5,
        "stall_Nmm": 30, "free_rpm": 100, "efficiency": 0.6, "speed_mm_s": 10.0, "stride_mm_per_turn": 18.0,
        "crank_rpm": 40, "sideways_mm": 1.0, "turns": 3.0, "tilt_walk_deg": 5.0, "tilt_max_deg": 6.0,
        "margin": 2.0, "torque_peak_Nmm": 9.0, "torque_mean_Nmm": 6.0, "peak_pose": 1.0, "torque_need_Nmm": 15.0,
        "rpm_min": 30, "floor": {}, "seconds": 4.0, "sim_wall_s": 2.0, "pin_err_max_mm": 0.01}


def verdict(**change):
    rep = Report()
    walk.report({**GOOD, **change}, rep)
    return rep.fails, rep.warns, rep.text()


def test_a_robot_that_walks_passes():
    assert verdict()[:2] == (0, 0)


@pytest.mark.parametrize("change, why", [
    ({"turns": 0.1}, "did not turn"),
    ({"stride_mm_per_turn": 2.0}, "does not walk forward"),
    ({"tilt_max_deg": 60.0}, "tips over"),
    ({"margin": 0.8}, "motor torque margin"),
    ({"contacts": {"leg-0 × body": {"overlap_mm3": 0.5, "pose": 2.0}}, "screened_hits": 1, "confirmed_runs": 1},
     "overlap"),
])
def test_each_real_failure_fails(change, why):
    fails, _, text = verdict(**change)
    assert fails >= 1 and why in text


@pytest.mark.parametrize("change, why", [
    ({"stride_mm_per_turn": 10.0}, "feet slip"),
    ({"tilt_walk_deg": 20.0}, "wobbles"),
    ({"margin": 1.2}, "motor torque margin"),
    ({"floor": {"body": {"share": 0.3, "depth_mm": 0.2}}}, "touches the table"),
])
def test_close_calls_warn(change, why):
    fails, warns, text = verdict(**change)
    assert fails == 0 and warns >= 1 and why in text


def test_mass_properties_of_a_box_and_their_sum():
    box = trimesh.creation.box((10, 20, 30))
    m, c, inertia = mjcf.mass_props(box, 6.0)
    assert m == 6.0 and np.allclose(c, 0)
    assert np.allclose(np.diag(inertia), [6 * (20**2 + 30**2) / 12, 6 * (10**2 + 30**2) / 12, 6 * (10**2 + 20**2) / 12])
    M, C, II = mjcf.combine([(m, np.array([-5.0, 0, 0]), inertia), (m, np.array([5.0, 0, 0]), inertia)])
    assert M == 12 and np.allclose(C, 0)
    assert II[0, 0] == pytest.approx(2 * inertia[0, 0]) and II[1, 1] == pytest.approx(2 * (inertia[1, 1] + 6 * 25))


# ---- calibrating (WALK["measured"]): optional, after the robot is built

def test_without_measurements_the_inputs_say_not_measured():
    _, _, text = verdict()
    assert "not measured" in text and "sim vs real" not in text


def test_a_weighed_robot_says_so():
    _, _, text = verdict(measured={"mass_g": [130.0, "kitchen scale"]}, mass_g=130.0, mass_computed_g=120.0)
    assert "weighed: kitchen scale" in text and "computed from the sliced plates" not in text


def test_a_robot_that_walks_as_simulated_matches():
    fails, warns, text = verdict(measured={"speed_mm_s": [9.0, "50 cm in 56 s"], "stride_mm_per_turn": [16.0, "video"]})
    assert (fails, warns) == (0, 0) and "matches the robot" in text


@pytest.mark.parametrize("measured, what", [
    ({"speed_mm_s": [5.0, "50 cm in 100 s"]}, "speed forward"),           # half the simulated speed
    ({"stride_mm_per_turn": [30.0, "video"]}, "stride"),
])
def test_a_robot_far_from_its_model_warns_and_is_a_lesson(measured, what):
    fails, warns, text = verdict(measured=measured)
    assert fails == 0 and warns == 1 and "does not match the robot" in text and what in text
    assert not all(r["ok"] for r in walk.compare({**GOOD, "measured": measured}))


def test_a_weighed_mass_far_from_the_computed_one_warns():
    _, warns, text = verdict(measured={"mass_g": [180.0, "kitchen scale"]}, mass_g=180.0, mass_computed_g=120.0)
    assert warns == 1 and "mass (g)" in text


@pytest.mark.parametrize("bad", [{"weight": (100, "scale")}, {"mass_g": 100}, {"mass_g": (100, "")}])
def test_measured_needs_known_keys_and_a_source(bad):
    with pytest.raises(ValueError):
        mjcf.measured({"measured": bad})


def test_measured_friction_replaces_the_estimate():
    assert mjcf.friction({}) == (mjcf.MU_TABLE.value, "literature, not measured")
    mu, src = mjcf.friction({"friction": 0.5, "measured": {"friction": (0.42, "tilt test")}})
    assert mu == 0.42 and "measured: tilt test" in src


def test_the_weighed_mass_scales_every_part():
    from types import SimpleNamespace
    spec = SimpleNamespace(PARTS=["base", "crank"], WALK={
        "axis": [-1, 0, 0], "cranks": {"crank": {"centre": (0.0, 10.0)}}, "gears": {}, "legs": {},
        "motor": {"part": "crank", "stall": 30.0, "free_rpm": 100.0, "rotor": 1e-7, "gearbox": 100},
        "mass": {"base": (80.0, "datasheet"), "crank": (20.0, "datasheet")}})
    meshes = {"base": trimesh.creation.box((40, 40, 10)), "crank": trimesh.creation.box((5, 20, 20))}
    md = mjcf.build(spec, meshes, geoms=False)
    assert sum(g for _, g, _ in md.masses) == pytest.approx(100.0) and md.mass_computed_g is None
    spec.WALK["measured"] = {"mass_g": (150.0, "kitchen scale")}
    md = mjcf.build(spec, meshes, geoms=False)
    assert md.mass_computed_g == pytest.approx(100.0)
    assert sum(g for _, g, _ in md.masses) == pytest.approx(150.0)
    assert all("robot weighed 150 g: kitchen scale" in src for _, _, src in md.masses)


def test_needle_triangles_never_reach_coacd(monkeypatch):
    """2026-12-30, Spider-Bot with manifold3d 4.0: a cut left triangles with no height, CoACD aborted the process and
    `rh verify` ended with no report."""
    import coacd
    box = trimesh.creation.box
    cross = trimesh.boolean.union([box((20, 20, 2)), box((2, 20, 20))], engine="manifold")
    a, b = (int(x) for x in cross.faces[0][:2])
    n = len(cross.vertices)                                   # a corner 1e-8 mm along the edge a-b: two needles at a
    v = np.vstack([cross.vertices, cross.vertices[a] + (cross.vertices[b] - cross.vertices[a]) * 1e-9])
    f = []
    for t in cross.faces.tolist():
        f += [[n if x == b else x for x in t], [n if x == a else x for x in t]] if a in t and b in t else [t]
    bad = trimesh.Trimesh(v, f, process=False)
    assert bad.is_volume and np.degrees(bad.face_angles.min()) < 1e-6
    got = []
    monkeypatch.setattr(coacd, "run_coacd", lambda m, **k: got.append(m) or [(m.vertices, m.indices)])
    mjcf.hulls("part", bad)
    clean = trimesh.Trimesh(got[0].vertices, got[0].indices, process=False)
    assert clean.is_volume and np.degrees(clean.face_angles.min()) > 0.1 and abs(clean.volume - cross.volume) < 0.01


def test_a_crumb_with_no_volume_is_no_part_of_a_cut():
    """The same day: a cell of the leg came with a second body of two points, 1e-7 mm thick, that has no hull."""
    block, crumb = trimesh.creation.box((5, 5, 5)), trimesh.creation.box((1e-7, 1e-7, 0.2))
    assert mjcf.tidy(crumb) is None
    crumb.apply_translation((10, 0, 0))
    both = mjcf.tidy(trimesh.util.concatenate([block, crumb]))
    assert both.body_count == 1 and abs(both.volume - 125) < 1e-3
