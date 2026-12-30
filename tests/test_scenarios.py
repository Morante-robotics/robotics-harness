"""Behaviour scenarios (check «scenarios», sim/scenarios.py): a part held by contact only, loaded as use loads it. Each case is
a question a coupon used to answer (2026-12-16 to 20: coupons c14, c15 and g5 asked whether the body stays on the
base and whether a leg spins), with the design that fails it and the one that passes."""
import types

import numpy as np
import pytest
import trimesh

mujoco = pytest.importorskip("mujoco")
from robotics_harness.cad.verify import Report  # noqa: E402
from robotics_harness.sim import scenarios as S  # noqa: E402

PLAY = 0.3          # mm a side between the block and the cup's walls, and under the lid


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    m = trimesh.creation.box(hi - lo)
    m.apply_translation((lo + hi) / 2)
    return m


def cup(walls=True, lid=False):
    """A 10 mm block on a plate; walls around it and a lid over it, PLAY away (separate convex bodies: exact hulls)."""
    s = 5 + PLAY
    bits = [box((-8, -8, -2), (8, 8, 0))]
    if walls:
        bits += [box((-8, -8, 0), (-s, 8, 11)), box((s, -8, 0), (8, 8, 11)),
                 box((-s, -8, 0), (s, -s, 11)), box((-s, s, 0), (s, 8, 11))]
    parts = {"cup": {"mesh": trimesh.util.concatenate(bits)}, "block": {"mesh": box((-5, -5, 0), (5, 5, 10))}}
    if lid:
        parts["lid"] = {"mesh": box((-8, -8, 10 + PLAY), (8, 8, 12))}
    return parts


def run(parts, **sc):
    sc = {"name": "t", "free": ["block"], "seconds": 0.6, "limit": {"move_mm": 0.5, "turn_deg": 3}, **sc}
    spec = types.SimpleNamespace(PARTS=parts, SIM={"scenarios": [sc], "refine": 0})
    meshes = {n: p["mesh"] for n, p in parts.items()}
    assert S.validate(spec.SIM, spec.PARTS) == []
    res = S.run(spec, meshes)
    rep = Report()
    S.report(spec, res, rep)
    return rep.fails, rep.warns, rep.text(), res[0]


def test_a_block_in_its_cup_stays_when_pushed():
    fails, _, text, r = run(cup(), push=[{"part": "block", "N": [0.5, 0, 0]}])
    assert fails == 0, text
    assert r["loaded"]["block"][0] <= PLAY + 0.15


def test_a_block_on_a_bare_plate_comes_off_when_pushed():
    fails, _, text, _ = run(cup(walls=False), push=[{"part": "block", "N": [0.5, 0, 0]}])
    assert fails >= 1 and "comes off" in text


def test_upside_down_the_lid_holds_the_block():
    fails, _, text, _ = run(cup(lid=True), gravity=[0, 0, 1])
    assert fails == 0, text


def test_upside_down_without_a_lid_the_block_falls_out():
    fails, _, text, _ = run(cup(), gravity=[0, 0, 1])
    assert fails >= 1 and ("comes off" in text or "does not sit" in text)


def test_shaken_in_its_cup_it_rattles_within_its_play():
    fails, _, text, _ = run(cup(lid=True), shake={"axis": [1, 0, 0], "hz": 6, "mm": 0.5})
    assert fails == 0, text


def test_a_contact_too_coarse_to_trust_is_not_evaluated():
    """A pin in a round hole with 0.1 mm of play: one convex hull of the ring fills the hole, so the model cannot
    answer, and says so instead of passing or failing it."""
    ring = trimesh.creation.annulus(r_min=2.1, r_max=6, height=6, sections=48)
    pin = trimesh.creation.cylinder(radius=2.0, height=10, sections=48)
    parts = {"ring": {"mesh": ring}, "pin": {"mesh": pin}}
    fails, warns, text, r = run(parts, free=["pin"], limit={"move_mm": 0.1, "turn_deg": 3})
    assert fails == 0 and warns == 1 and "not evaluated" in text and "not_evaluated" in r


def test_refining_the_contact_lets_the_model_answer():
    """The same pin and ring, judged at 0.6 mm: the ring cut down to where the pin meets it, one hull of that patch
    is 1.5 mm off, the first finer decomposition 0.1 mm, within half the limit: refined, then simulated, on its
    side."""
    ring = trimesh.creation.annulus(r_min=2.1, r_max=6, height=6, sections=48)
    pin = trimesh.creation.cylinder(radius=2.0, height=10, sections=48)
    parts = {"ring": {"mesh": ring}, "pin": {"mesh": pin}}
    sc = {"name": "t", "free": ["pin"], "gravity": [1, 0, 0], "seconds": 0.4, "limit": {"move_mm": 0.6, "turn_deg": 3}}
    spec = types.SimpleNamespace(PARTS=parts, SIM={"scenarios": [sc], "refine": 1})
    r = S.run(spec, {n: p["mesh"] for n, p in parts.items()})[0]
    rep = Report()
    S.report(spec, [r], rep)
    assert "not_evaluated" not in r, rep.text()
    ring = next(c for c in r["contacts"] if c["patch"] == "ring near pin")
    assert ring["refined"] == 1 and ring["error_mm"] <= 0.3, r["contacts"]
    assert rep.fails == 0, rep.text()


def test_the_spec_names_what_it_needs():
    errs = S.validate({"scenarios": [{"name": "a", "free": ["ghost"]}, {"name": "a", "walk": {}}]}, {"x": {}})
    assert any("limit.move_mm" in e for e in errs) and any("'ghost' is not a part" in e for e in errs)
    assert any("unique name" in e for e in errs) and any("needs the spec's WALK" in e for e in errs)


# ---- a walk scenario: the synthetic crank walker of test_viewer, its leg released from the ideal pivot
A0 = np.array([12.0, 0.0, 38.0])        # the crank pin at pose 0 (crank centre y 0, z 30)
P = np.array([12.0, -20.0, 20.0])       # the leg's pivot on the chassis


def rod(a, b, r):
    return trimesh.creation.cylinder(radius=r, segment=[np.asarray(a, float), np.asarray(b, float)], sections=24)


def walker(guide, gap=0.3, aside=0.0):
    """One crank, one leg on its pin; with `guide`, two posts either side of the leg at its pivot (a slot), `gap` mm a
    side. `aside`: the pivot that far out of the crank pin's plane, so the leg tilts on its pin as it walks, and two
    more posts hold it sideways."""
    P = globals()["P"] + [aside, 0, 0]
    u = (P - A0) / np.linalg.norm(P - A0)
    n = np.cross([1.0, 0, 0], u)
    parts = {"chassis": box((-10, -20, 20), (10, 20, 40)), "crank": rod((8, 0, 30), (11, 0, 30), 9),
             "leg": rod(A0, A0 + 2 * (P - A0), 1.5)}
    if guide:
        d = 1.5 + 1.0 + gap
        parts["guide"] = trimesh.util.concatenate([rod(P + s * d * n - [3, 0, 0], P + s * d * n + [3, 0, 0], 1.0)
                                                   for s in (-1, 1)] +
                                                  [rod(P + s * d * np.cross(u, n) - 3 * n, P + s * d * np.cross(u, n) + 3 * n, 1.0)
                                                   for s in (-1, 1) if aside])
    spec = types.SimpleNamespace(
        PARTS={k: {"mesh": m} for k, m in parts.items()},
        WALK={"axis": [-1.0, 0.0, 0.0], "forward": [0.0, -1.0, 0.0],
              "cranks": {"crank": {"centre": (0.0, 30.0)}}, "gears": {},
              "legs": {"leg": {"pivot": P.tolist(), "pin": A0.tolist(), "crank": "crank", "pose0": np.eye(4)}},
              "motor": {"part": "crank", "stall": 30.0, "free_rpm": 100.0, "rotor": 1e-7, "gearbox": 1.0},
              "extra_mass": {"wires": (1.0, "estimated")}, "extra_at": [0.0, 0.0, 30.0]},
        SIM={"scenarios": [{"name": "leg guided", "walk": {"release": ["leg"], "in_air": True,
                                                            "guides": ["guide" if guide else "chassis"]},
                            "seconds": 1.5, "limit": {"turn_deg": 10}}], "refine": 0})
    return spec, parts


@pytest.mark.parametrize("guide", [True, False])
def test_a_released_leg_stays_on_its_pivot_only_with_its_guide(guide):
    """2026-12-15, robot batch 1b: nothing guided the legs and they spun about their crank pins; every check passed,
    because the walk model's ideal pivot held them."""
    spec, meshes = walker(guide)
    assert S.validate(spec.SIM, spec.PARTS, spec.WALK) == []
    res = S.run(spec, meshes)
    rep = Report()
    S.report(spec, res, rep)
    text = rep.text()
    if guide:
        assert rep.fails == 0 and res[0]["legs"]["leg"] < 10, text
    else:
        assert rep.fails >= 1 and "leaves its pivot" in text, text


def walked(spec, meshes, **walk):
    spec.SIM["scenarios"][0]["walk"].update(walk)
    assert S.validate(spec.SIM, spec.PARTS, spec.WALK) == []
    res = S.run(spec, meshes)
    rep = Report()
    S.report(spec, res, rep)
    return rep.fails, rep.text(), res[0]


@pytest.mark.parametrize("gap", [-0.7, -0.4])
def test_a_guide_too_tight_stops_the_crank(gap):
    """2026-12-28, Spider-Bot: posts too fat a side let the legs through, because an explicit contact pair does
    not take the geoms' stiffness and friction, and MuJoCo's own are far softer."""
    spec, meshes = walker(True, gap=gap)
    spec.WALK["motor"]["stall"] = 10.0         # with the right gap this motor walks
    fails, text, r = walked(spec, meshes)
    assert fails >= 1 and "jams them" in text, text
    spec, meshes = walker(True)
    spec.WALK["motor"]["stall"] = 10.0
    assert walked(spec, meshes)[0] == 0


def test_a_guide_drawn_deep_into_the_leg_fails(monkeypatch):
    """The leg jumps out of it or jams; either way a FAIL, never «not evaluated»."""
    monkeypatch.setattr(S, "LOST_MM", 0.0)
    spec, meshes = walker(True, gap=-1.0)
    spec.WALK["motor"]["stall"] = 10.0
    fails, text, r = walked(spec, meshes)
    assert fails >= 1 and "not_evaluated" not in r, text


def test_a_leg_inside_its_guide_is_a_lost_contact_not_a_jam(monkeypatch):
    """2026-12-29, Spider-Bot: a reversed contact normal drew a leg 2 mm into its post at rest, and the check said «jams»."""
    monkeypatch.setattr(S, "LOST_MM", 0.0)
    fails, text, r = walked(*walker(True))
    assert fails == 0 and "lost a contact" in text and "lost" in r["not_evaluated"] and "jams" not in text, text


def test_the_collision_that_reversed_normals_is_off():
    spec, meshes = walker(True)
    md = S.MX.build(spec, meshes, release=spec.SIM["scenarios"][0]["walk"])
    assert mujoco.MjModel.from_xml_string(md.xml).opt.disableflags & int(mujoco.mjtDisableBit.mjDSBL_NATIVECCD)


def test_released_pairs_touch_as_the_rest_of_the_robot():
    spec, meshes = walker(True)
    spec.WALK["friction"] = 0.35
    md = S.MX.build(spec, meshes, release=spec.SIM["scenarios"][0]["walk"])
    m = mujoco.MjModel.from_xml_string(md.xml)
    assert m.npair and np.allclose(m.pair_friction[:, 0], 0.35) and np.allclose(m.pair_solref[:, 0], 0.002)


def test_a_leg_that_tilts_on_its_pin_needs_its_bores_tilt():
    """2026-12-28, Spider-Bot: the hinge jammed legs whose conical bores let them tilt."""
    cone = lambda deg: {"pin_tilt": {"leg": {"axis": [1.0, 0, 0], "deg": deg}}}  # noqa: E731
    fails, text, r = walked(*walker(True, aside=6.0), **cone(60))
    assert fails == 0 and r["turns"] > 0.5 and r["tilt"]["leg"][0] > 2, text
    fails, text, _ = walked(*walker(True, aside=6.0), **cone(1))
    assert fails >= 1 and "bore's edge" in text, text
    spec, _ = walker(True)
    spec.SIM["scenarios"][0]["walk"]["pin_tilt"] = {"leg": {"deg": 5}}
    assert any("pin_tilt" in e for e in S.validate(spec.SIM, spec.PARTS, spec.WALK))


def test_a_section_pressed_harder_than_the_hand_is_checked_at_that_force():
    """A scenario's contact force over the assembly hand's 10 N re-checks the part's SECTION_MIN planes at it."""
    from robotics_harness.cad import strength as ST
    parts = cup()
    spec = types.SimpleNamespace(PARTS=parts, SECTION_MIN=[{"part": "block", "origin": [0, 0, 0], "axis": [0, 0, 1],
                                                            "s0": 2, "s1": 8, "why": "the block's waist"}])
    meshes = {n: p["mesh"] for n, p in parts.items()}
    rep = Report()
    S.section_loads(spec, meshes, [{"name": "pressed", "forces": {"block × cup": 400.0}}], rep)
    assert "under 400.0 N from «pressed» (block × cup)" in rep.text()
    rep = Report()
    S.section_loads(spec, meshes, [{"name": "light", "forces": {"block × cup": ST.HAND.force / 2}}], rep)
    assert "section block" not in rep.text()


def test_a_large_patch_is_cut_into_closed_cells_that_fill_it():
    ring = trimesh.creation.annulus(r_min=8, r_max=14, height=6, sections=64)
    cells = [c for _, c in S.tiles(ring, S.TILE_MM)]
    assert len(cells) > 8 and all(c.is_watertight for c in cells)
    assert sum(c.volume for c in cells) == pytest.approx(ring.volume, rel=1e-3)
    assert max(max(c.extents) for c in cells) <= S.TILE_MM + 1e-6


def test_a_scenario_past_its_time_budget_stops_and_says_so():
    """2026-12-20: a scenario ran 48 minutes on Spider-Bot's shells before anyone stopped it; past its budget it stops
    and is «not evaluated (too slow)»."""
    parts = cup(lid=True)
    sc = {"name": "t", "free": ["block"], "seconds": 5.0, "budget_s": 0.0, "limit": {"move_mm": 0.5, "turn_deg": 3}}
    spec = types.SimpleNamespace(PARTS=parts, SIM={"scenarios": [sc], "refine": 0})
    r = S.run(spec, {n: p["mesh"] for n, p in parts.items()})[0]
    rep = Report()
    S.report(spec, [r], rep)
    assert rep.fails == 0 and "too slow" in rep.text() and r["wall_s"] < 5


def test_only_hulls_that_can_meet_are_contact_pairs():
    a = [(box((0, 0, 0), (1, 1, 1)).vertices, None), (box((50, 0, 0), (51, 1, 1)).vertices, None)]
    b = [(box((1.5, 0, 0), (2.5, 1, 1)).vertices, None)]
    still = [(np.eye(3), np.zeros(3))]
    assert S.close_pairs(a, b, still, still, 1.0) == [(0, 0)]
    moved = still + [(np.eye(3), np.array([-48.0, 0, 0]))]      # the far hull passes the other on its way
    assert S.close_pairs(a, b, moved, still, 1.0) == [(0, 0), (1, 0)]


def test_only_the_cells_the_other_part_reaches_are_kept():
    ring = trimesh.creation.annulus(r_min=8, r_max=14, height=6, sections=64)
    near = np.array([[11.0, 0.0, 0.0]])                       # something touches the ring at one place only
    kept = S.tiles(ring, S.TILE_MM, near, reach=1.0)
    assert 0 < len(kept) < len(S.tiles(ring, S.TILE_MM)) / 4


def test_a_part_the_owner_accepts_warns_with_their_reason():
    """2026-12-21: leg 3 leaves its pivot by 10.2° against a 10° limit; the owner keeps the limit and judges it at the
    first walk. Accepted, it WARNs with their reason instead of blocking the print."""
    spec, meshes = walker(False)
    spec.SIM["scenarios"][0]["accepted"] = {"leg": "the owner, 2026-12-21: judged at the first walk"}
    assert S.validate(spec.SIM, spec.PARTS, spec.WALK) == []
    rep = Report()
    S.report(spec, S.run(spec, meshes), rep)
    assert rep.fails == 0 and "accepted by the owner, the owner, 2026-12-21" in rep.text()
    spec.SIM["scenarios"][0]["accepted"] = {"ghost": ""}
    errs = S.validate(spec.SIM, spec.PARTS, spec.WALK)
    assert any("not one of the scenario's" in e for e in errs) and any("owner's reason" in e for e in errs)


def test_a_designed_interference_is_fastened_not_a_preload():
    """2026-12-21, Spider-Bot CI: an M3 in its Ø2.8 pilot overlaps 0.1 mm by design; rigid contact made that 30 N
    of preload, failed four body sections on it and shoved the body 0.31 mm under a 10 N push (0.14 on the Mac).
    Declared in ALLOWED_CONTACT, the pair is fastened where it was designed and its overlap is no load."""
    parts = cup(walls=False)
    parts["peg"] = {"mesh": box((-1, -1, -2), (1, 1, 0.1))}      # 0.1 mm into the block, as a thread in its pilot
    sc = {"name": "t", "free": ["block"], "ground": ["cup", "peg"], "gravity": [0, 0, 1], "seconds": 0.4,
          "limit": {"move_mm": 0.3, "turn_deg": 1}}
    meshes = {n: p["mesh"] for n, p in parts.items()}

    def go(allowed):
        spec = types.SimpleNamespace(PARTS=parts, SIM={"scenarios": [dict(sc)], "refine": 0}, ALLOWED_CONTACT=allowed)
        r = S.run(spec, meshes)[0]
        rep = Report()
        S.report(spec, [r], rep)
        return rep, r
    rep, r = go({("peg", "block"): "a thread in its pilot"})
    assert rep.fails == 0 and [f["pair"] for f in r["fastened"]] == ["block × peg"]
    assert 0.05 < r["fastened"][0]["depth_mm"] < 0.15 and "block × peg" not in r["forces"]
    assert "fastened as designed" in rep.text()
    rep, r = go({})                                               # undeclared: the block falls off its plate
    assert rep.fails >= 1 and r["fastened"] == []


# ---------------------------------------------------------------- reuse of an identical simulation

@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project with one design, and `S.run` counted instead of simulated."""
    from robotics_harness.cad import verify as cv
    d = tmp_path / "cad" / "arm"
    d.mkdir(parents=True)
    (tmp_path / "cad" / "fits.py").write_text("TURN = 0.25\n")
    (d / "build.py").write_text("L = 10\n")
    ran = []

    def fake(spec, meshes, only=None, cache=None):
        sc = spec.SIM["scenarios"][0]
        ran.append(sc["name"])
        extra = {"not_evaluated": {"too_slow": "x", "budget_s": 1}} if sc["name"] == "slow" else {}
        return [{"name": sc["name"], "why": "", "kind": "hold", "limit": sc["limit"], "tol_mm": 0.2, "wall_s": 500.0,
                 "seat": {"block": (0, 0)}, "loaded": {"block": (0, 0)}, **extra}]
    monkeypatch.setattr(S, "run", fake)

    def spec(**sim):
        sc = {"name": "t", "free": ["block"], "limit": {"move_mm": 0.5, "turn_deg": 3}, **sim.pop("sc", {})}
        return types.SimpleNamespace(PARTS=cup(), SIM={"scenarios": [sc], **sim}, MOTION=[0])

    def verify(sp, meshes=None, keep=True):
        """One `rh verify` run: the cache read, the check, the cache written. Returns (scenarios simulated, report)."""
        meshes = meshes or {n: p["mesh"] for n, p in sp.PARTS.items()}
        ran.clear()
        cv.DISK.clear(), cv.NEW.clear()
        f = cv.load_cache(str(d / "verify.py"), meshes) if keep else None
        rep = Report()
        S.check(sp, meshes, rep, spec_dir=str(d))
        if f:
            cv.save_cache(f)
        return len(ran), rep.text()
    yield types.SimpleNamespace(dir=d, spec=spec, verify=verify)
    cv.DISK.clear(), cv.NEW.clear()


def test_an_identical_simulation_is_reused_and_says_so(project):
    """Spider-Bot, 2026-12-30: 19 of the full check's 26 minutes simulated the same legs again, nothing changed."""
    assert project.verify(project.spec())[0] == 1
    n, text = project.verify(project.spec())
    assert n == 0 and "reused, nothing it depends on changed; simulated 20" in text and "block stays within" in text
    assert project.verify(project.spec(), keep=False)[0] == 1          # --no-cache simulates again


@pytest.mark.parametrize("change", ["part", "sim", "limit", "code", "shared", "walk", "plate", "simulator"])
def test_any_change_simulates_again(project, change, monkeypatch):
    sp = project.spec()
    if change == "plate":                                 # the parts' masses are read from it
        plate = project.dir / "plate.3mf"
        plate.write_text("0.2 mm")
        sp.WALK = {"sliced": [str(plate)]}
    project.verify(sp)
    assert project.verify(sp)[0] == 0
    if change == "part":
        sp.PARTS["cup"]["mesh"].apply_translation([0.01, 0, 0])
    elif change == "sim":
        sp = project.spec(friction=0.2)
    elif change == "limit":
        sp = project.spec(sc={"limit": {"move_mm": 0.4, "turn_deg": 3}})
    elif change == "code":
        (project.dir / "build.py").write_text("L = 11\n")
    elif change == "shared":
        (project.dir.parent / "fits.py").write_text("TURN = 0.30\n")
    elif change == "walk":
        sp.WALK = {"motor": {"stall": 30.0}}
    elif change == "plate":
        plate.write_text("0.28 mm")
    else:
        import importlib.metadata as im
        real = im.version
        monkeypatch.setattr(im, "version", lambda m: "0.0.0" if m == "mujoco" else real(m))
    assert project.verify(sp)[0] == 1


def test_a_scenario_not_evaluated_is_never_reused(project):
    slow = {"sc": {"name": "slow"}}
    assert project.verify(project.spec(**slow))[0] == 1 and project.verify(project.spec(**slow))[0] == 1
