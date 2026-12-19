"""sim: the walk gate's verdicts (check 21) from a simulation result, and the mass properties MuJoCo is given."""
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
