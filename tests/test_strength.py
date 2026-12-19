"""Check 20 «strength» (cad/strength.py): each formula fails on a real past failure and passes its fix.

The failures come from the first project worked with this harness (a 3D-printed walking robot, PLA, 0.4 nozzle):
- A first print batch: a drive unit's 1.2 mm plates broke while the support came off (fixed at 2.0); a leg snapped
  at a 1.9 mm2 plane where a Ø3.6 rod only butted a tube's open rim (fixed by a Ø4.7 rod run into a closed tube end,
  17.3 mm2).
- Snap coupon c1, twice: a slit tube would not go over its pin at 0.29 / 0.34 / 0.46 nor at 0.10 / 0.15 / 0.20 mm of
  interference a side; 0.05 went on. Its calibration is project data (cad/fits.py SNAP_CAL); here it is a fixture.
"""
import math
import pytest
from shapely.geometry import Point, box

import robotics_harness.cad.strength as S  # noqa: E402

C1_PIN_R, C1_BORE_R, C1_WALL = 2.1429, 2.4162, 2.0       # the coupon: pin r, tube bore r, wall
C1_R_OUT = C1_BORE_R + C1_WALL


@pytest.fixture(autouse=True)
def c1_calibration(monkeypatch):
    monkeypatch.setitem(S.SNAP_CAL, "c1", S.SnapCal(
        "c-ring", {"r_in": C1_PIN_R - 0.05, "r_out": C1_R_OUT, "interference": 0.05},
        {"r_in": C1_PIN_R - 0.10, "r_out": C1_R_OUT, "interference": 0.10}, 0.0,
        "coupon c1 v2: 0.05 a side snapped on; 0.10 would not go on"))


def c1_tube(interference):
    return {"r_in": C1_PIN_R - interference, "r_out": C1_R_OUT, "interference": interference}


# ---------------------------------------------------------------- snaps: coupon c1


@pytest.mark.parametrize("d", [0.29, 0.34, 0.46])
def test_leg_snap_batch1_fails(d):
    """Coupon c1, batch 1 (2026-12-04): bead inner r 1.68 / 1.80 / 1.85 on the r 2.14 pin; no tube went over."""
    assert S.snap_check("c-ring", "c1", **c1_tube(d))["level"] == "fail"


@pytest.mark.parametrize("d", [0.10, 0.15, 0.20])
def test_leg_snap_c1v2_too_tight_fails(d):
    assert S.snap_check("c-ring", "c1", **c1_tube(d))["level"] == "fail"


def test_leg_snap_c1v2_that_went_on_passes():
    assert S.snap_check("c-ring", "c1", **c1_tube(0.05))["level"] == "ok"


def test_two_percent_rule_alone_misses_c1():
    """Why snaps are calibrated per kind: the general rule (cad-rules §3.2, 2 %) passes the 0.10 tube that did not go
    on. A new snap kind needs its coupon."""
    assert S.cring_strain(**c1_tube(0.10)) < S.SNAP_RULE.value
    assert S.snap_check("c-ring", None, **c1_tube(0.10))["level"] == "warn"     # unmeasured, never ok


def test_snap_across_layers_is_derated():
    """A snap bending across the layers where its coupon bent in them is not ok at the coupon's own strain."""
    assert S.snap_check("c-ring", "c1", cos_up=1.0, **c1_tube(0.05))["level"] != "ok"


# ---------------------------------------------------------------- sections under a hand: batch 1


def test_drive_unit_plate_batch1_fails():
    """Drive unit, batch 1: plates 1.2 mm (3 lines) broke at support removal; DU_W 2.0 held. Strip 5.2 wide (the unit's
    ear, 2 x EAR_HW at 7c37dfb: the plates' own width at the break was not recorded). Printed flat: in the layers."""
    assert S.section_check(box(0, 0, 5.2, 1.2), cos_up=0.0)["level"] == "fail"
    assert S.section_check(box(0, 0, 5.2, 2.0), cos_up=0.0)["level"] == "ok"


def leg3_rim_plane():
    """Leg 3's broken plane, rebuilt from its recorded area: the Ø3.6 rod (r_inner 1.8) offset onto the tube's open rim
    (bore r 1.75 = pin 1.5 + TURN, wall 1.2 at S 0.70), shifted until the overlap is the 1.9 mm2 the section check
    measured (commit 1fb1b20)."""
    from scipy.optimize import brentq
    rim = Point(0, 0).buffer(2.95, 128).difference(Point(0, 0).buffer(1.75, 128))
    d = brentq(lambda x: Point(x, 0).buffer(1.8, 128).intersection(rim).area - 1.9, 2.0, 4.7)
    return Point(d, 0).buffer(1.8, 128).intersection(rim)


def test_leg3_junction_batch1_fails():
    p = leg3_rim_plane()
    assert abs(p.area - 1.9) < 0.01
    assert S.section_check(p, cos_up=0.0)["level"] == "fail"


def test_leg_rod_that_replaced_it_holds_across_layers():
    rod = Point(0, 0).buffer(2.35, 128)                        # shells.JOINT_R at S 0.70 (Ø4.7, 17.3 mm2)
    assert abs(rod.area - 17.3) < 0.1
    assert S.section_check(rod, cos_up=1.0)["level"] == "ok"


# ---------------------------------------------------------------- formulas


def test_section_modulus():
    r = S.section_props(Point(0, 0).buffer(2.0, 256))
    assert r["z_min"] == pytest.approx(math.pi * 4.0 ** 3 / 32, rel=0.01)
    ring = Point(0, 0).buffer(3.0, 256).difference(Point(0, 0).buffer(2.0, 256))
    assert S.section_props(ring)["z_min"] == pytest.approx(math.pi * (6 ** 4 - 4 ** 4) / (32 * 6), rel=0.01)
    rect = S.section_props(box(0, 0, 5.2, 1.2))
    assert rect["area"] == pytest.approx(6.24)
    assert rect["z_min"] <= 5.2 * 1.2 ** 2 / 6 + 1e-9                 # the weakest direction is no stronger than flat


def test_allow_and_print_up():
    assert S.allow(0.0) == S.S_XY.value and S.allow(1.0) == pytest.approx(S.S_Z)
    flip = [[1, 0, 0, 0], [0, -1, 0, 0], [0, 0, -1, 0], [0, 0, 0, 1]]        # the body, roof on the bed
    assert S.cos_to([0, 0, 1], S.print_up(flip)) == pytest.approx(1.0)


def test_gear_train_force_and_lewis():
    """The robot's train (drive.py: pinion 14, transfer 17/13, cranks and idlers 10, module 1) at the N20's 1.2 kg cm:
    the transfer's 13 teeth and everything after them carry the most, 0.934 T / 5 mm (one chain of meshes carries one
    force: 1.214 T / 6.5 = 0.934 T / 5)."""
    T = 1.2 * 98.07
    ratio = {"pinion": -10 / 13 * 17 / 14, "transfer": 10 / 13, "crank-1": 1.0, "idler-1": -1.0}
    train = [{"part": "pinion", "teeth": 14, "module": 1.0, "ratio": ratio["pinion"]},
             {"part": "transfer", "teeth": 17, "module": 1.0, "ratio": ratio["transfer"]},
             {"part": "transfer", "teeth": 13, "module": 1.0, "ratio": ratio["transfer"]},
             {"part": "crank-1", "teeth": 10, "module": 1.0, "ratio": 1.0},
             {"part": "idler-1", "teeth": 10, "module": 1.0, "ratio": -1.0}]
    W, at = S.train_force(T, train, "pinion")
    assert W == pytest.approx(T * 10 / 13 * 17 / 14 / 5.0)
    assert at["teeth"] in (10, 13)
    assert S.lewis_stress(W, 3.0 / 0.7, 1.0, 10) == pytest.approx(W / (3.0 / 0.7 * 0.201))


# ---------------------------------------------------------------- FEA


def test_fea_cantilever_matches_beam(tmp_path):
    """A 4 x 4 bar 20 long, clamped at s 20 and pushed across at s 0: the stress 1 mm off the clamp is the beam's
    F (L - 1) / Z within 25 % (P1 tetrahedra read low)."""
    pytest.importorskip("gmsh")
    pytest.importorskip("skfem")
    import gmsh
    step = str(tmp_path / "bar.step")
    gmsh.initialize(["", "-noenv"])
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.model.occ.addBox(0, -2, -2, 20, 4, 4)
        gmsh.model.occ.synchronize()
        gmsh.write(step)
    finally:
        gmsh.finalize()
    r = S.fea_bend(step, [0, 0, 0], [1, 0, 0], 0.0, 20.0, 5.0, force=10.0, size=0.5)
    beam = 10.0 * 19.0 / (4 * 4 ** 2 / 6)
    assert r["stress"] == pytest.approx(beam, rel=0.25)
    assert r["s"] > 15                                           # at the clamped end, where the moment is largest
