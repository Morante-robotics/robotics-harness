"""`rh rounds` (cad/rounds.py): the plan checks catch what a review round used to, and the score arithmetic applies every cap.

Run from the repo root: .venv/bin/python -m pytest
"""
import sys

import numpy as np
from PIL import Image

import robotics_harness.cad.rounds as r  # noqa: E402

SPEC2 = {"design": "t", "level": "N2", "purpose": "p", "gates": [], "judge": {"enabled": False},
         "refine_rounds": 0, "must_have": ["two eyes"]}


def plan2(**kw):
    p = {"summary": "s",
         "parts": [{"name": "frame", "role": "ground", "why_separate": "w", "grams": 3, "print_orient": "flat"},
                   {"name": "block", "role": "r", "why_separate": "w", "grams": 1, "print_orient": "flat"}],
         "joints": [{"name": "j", "a": "block", "b": "frame", "fit": "fits.WINDOW", "in_from": "+z",
                     "apart_by": "lift", "held": {d: "wall" for d in ("+x", "-x", "+y", "-y", "+z", "-z")}}],
         "assembly": [{"part": "frame", "from": None, "tool": "hand", "check": "flat"},
                      {"part": "block", "from": "+z", "tool": "hand", "check": "flush"}],
         "acceptance": [{"id": "a1", "text": "held", "how": "verify", "check": "retention", "priority": "must"}]}
    p.update(kw)
    return p


def test_clean_plan_passes_and_gets_must_have_items():
    p = plan2()
    err, warn, norm = r.check_plan(p, SPEC2)
    assert not err, err
    assert any(x["id"] == "m1" and x["text"] == "two eyes" for x in p["acceptance"])


def test_reworded_must_have_updates_its_item_never_a_twin_id():
    p = plan2()
    r.check_plan(p, SPEC2)
    p["acceptance"][-1].update(how="measure", gate="g")
    err, _, norm = r.check_plan(p, {**SPEC2, "must_have": ["three eyes"]})
    m = [x for x in p["acceptance"] if x["id"] == "m1"]
    assert not err and len(m) == 1 and m[0]["text"] == "three eyes" and m[0]["how"] == "measure", (err, m)
    assert any("updated" in n for n in norm)

def test_gravity_unknown_fit_missing_step_and_placeholder_fail():
    p = plan2()
    p["joints"][0]["held"]["+z"] = "gravity"
    p["joints"][0]["fit"] = "fits.NO_SUCH_FIT"
    p["assembly"].pop()
    p["summary"] = "<one line>"
    err, _, _ = r.check_plan(p, SPEC2)
    text = "\n".join(err)
    assert "held.+z" in text and "NO_SUCH_FIT" in text and "block never goes in" in text and "placeholder" in text


def test_acceptance_needs_a_known_check_and_how():
    p = plan2(acceptance=[{"id": "a1", "text": "x", "how": "verify", "check": "vibes"},
                          {"id": "a2", "text": "y", "how": "guess"}])
    err, _, _ = r.check_plan(p, SPEC2)
    assert any("a cad_verify check" in e for e in err) and any("how" in e for e in err)


GATES_OK = {"gates": [{"name": "cad_verify", "kind": "cad_verify", "verdict": "PASS", "partial": False, "fails": [],
                       "checks": {"retention": {"ok": 3, "warn": 0, "fail": 0}}}]}
RUB = {"pass_threshold": 0.75, "gate_fail_cap": 0.6, "floor_cap": 0.6,
       "criteria": [{"id": "a", "weight": 0.5}, {"id": "b", "weight": 0.5, "floor": 0.3},
                    {"id": "sil", "kind": "measured", "weight": 0.5, "map": {"0.27": 0.1, "0.85": 1.0}}],
       "defects": [{"id": "float", "penalty": 0.1, "cap": 0.6}]}


def judgment(a=0.9, b=0.9, float_=False, acc=True):
    return {"criteria": {"a": {"score": a}, "b": {"score": b}}, "defects": {"float": {"present": float_}},
            "acceptance": {"v1": {"verified": acc}}, "improvement_plan": [{"priority": 1, "target": "x",
                                                                          "instruction": "do y"}]}


PLAN_S = {"acceptance": [{"id": "a1", "text": "held", "how": "verify", "check": "retention", "priority": "must"},
                         {"id": "v1", "text": "eyes", "how": "visual", "priority": "must"},
                         {"id": "p1", "text": "the owner likes it", "how": "owner", "priority": "must"}]}


def test_clean_round_passes_and_unmeasured_criterion_is_dropped():
    s = r.score_round(SPEC2, PLAN_S, GATES_OK, RUB, judgment(), {})
    assert s["overall"] == 0.9 and s["passed"] and not s["caps"]
    assert any("sil not measured" in n for n in s["notes"])


def test_measured_criterion_counts_when_measured():
    s = r.score_round(SPEC2, PLAN_S, GATES_OK, RUB, judgment(), {"sil": 0.27})
    assert abs(s["overall"] - (0.45 + 0.45 + 0.05) / 1.5) < 1e-3


def test_gate_fail_defect_floor_and_acceptance_cap():
    bad = {"gates": [dict(GATES_OK["gates"][0], verdict="FAIL", fails=["x is not held"],
                          checks={"retention": {"ok": 0, "warn": 0, "fail": 1}})]}
    s = r.score_round(SPEC2, PLAN_S, bad, RUB, judgment(), {})
    assert s["overall"] == 0.6 and not s["passed"] and s["improvement"][0].startswith("[gate/cad_verify]")
    s = r.score_round(SPEC2, PLAN_S, GATES_OK, RUB, judgment(float_=True), {})
    assert s["overall"] == 0.6
    s = r.score_round(SPEC2, PLAN_S, GATES_OK, RUB, judgment(b=0.2), {})
    assert not s["passed"] and any(x.startswith("[floor/b]") for x in s["improvement"])
    s = r.score_round(SPEC2, PLAN_S, GATES_OK, RUB, judgment(acc=False), {})
    assert s["overall"] == 0.8 and any(x.startswith("[acceptance/v1]") for x in s["improvement"])


def test_partial_gate_never_verifies_and_caps_n2():
    part = {"gates": [dict(GATES_OK["gates"][0], partial=True)]}
    s = r.score_round(SPEC2, PLAN_S, part, RUB, judgment(), {})
    assert ("a1", "must", "verify", "pending", "held") in s["acceptance"]
    assert s["overall"] <= 0.85


def test_silhouette_iou_ignores_framing(tmp_path):
    a = np.zeros((100, 100), np.uint8)
    a[20:60, 10:90] = 255
    b = np.zeros((300, 200), np.uint8)
    b[100:180, 20:180] = 255                     # same 2:1 box, other size and place
    c = np.zeros((100, 100), np.uint8)
    c[10:90, 40:60] = 255                        # a tall box
    for name, im in (("a", a), ("b", b), ("c", c)):
        Image.fromarray(im).save(tmp_path / f"{name}.png")
    assert r.silhouette_iou(tmp_path / "a.png", tmp_path / "b.png") > 0.95
    assert r.silhouette_iou(tmp_path / "a.png", tmp_path / "c.png") < 0.4


def test_eval_map():
    m = {"0.27": 0.1, "0.85": 1.0}
    assert r.eval_map(m, 0.1) == 0.1 and r.eval_map(m, 0.9) == 1.0 and abs(r.eval_map(m, 0.56) - 0.55) < 1e-9


def test_exit_code_is_the_verdict(tmp_path):
    """validate/check print FAIL and must also exit non-zero, so `validate WS && ...` stops on a bad plan."""
    import json
    import subprocess
    ws = tmp_path / "t"
    ws.mkdir()

    def run(*args):
        return subprocess.run([sys.executable, "-m", "robotics_harness.cad.rounds", *args, str(ws)],
                              capture_output=True, text=True).returncode

    assert run("validate") == 2  # no spec.json: it could not run
    (ws / "spec.json").write_text(json.dumps({**SPEC2, "level": "N1"}))  # N2 also needs a cad_verify gate
    (ws / "plan.json").write_text(json.dumps(plan2(summary="TODO")))
    assert run("validate") == 1
    (ws / "plan.json").write_text(json.dumps(plan2()))
    assert run("validate") == 0
    assert run("check") == 0  # no gates
    assert run("best") == 2  # no scored round


# ---------------------------------------------------------------- ready to print

READY_SPEC = '''
PARTS = {"frame": {"mesh": None}, "pin": {"mesh": None, "hardware": True, "label": "M3 pin"}}
JOINTS = {("pin", "frame"): {"fit": None}}
MARKS = {}
LABELS = {"en": {"frame": "frame"}}
MEASURE = [("pin bore", 3.3)]
'''


def ready_score(**kw):
    s = {"overall": 0.9, "passed": True, "improvement": [], "caps": [],
         "acceptance": [("a1", "must", "verify", "verified", "held"), ("m1", "must", "owner", "pending", "looks")]}
    s.update(kw)
    return s


def ready(tmp_path, spec_src=READY_SPEC, rs=None, verify="cad_verify: PASS (0 failures, 1 warnings)\n",
          kit="<p>ok</p>", status=None, coupons=False):
    f = tmp_path / "verify.py"
    f.write_text(spec_src)
    names, unl = r.spec_names(str(f))
    rs = [(0, ready_score(), None)] if rs is None else rs
    return r.ready_items(plan2(), rs, verify, names, unl, status or {"WINDOW": "measured"}, kit, coupons)


def fails(items):
    return [t for st, t in items if st == "FAIL"]


def test_ready_passes_a_complete_design_and_leaves_the_hand_items(tmp_path):
    items = ready(tmp_path)
    assert not fails(items), fails(items)
    assert sum(st == "HAND" for st, _ in items) == 2


def test_ready_fails_partial_verify_missing_kit_and_missing_lines(tmp_path):
    assert any("verify-result" in t for t in fails(ready(tmp_path, verify="cad_verify: PARTIAL PASS (0, 0)\n")))
    assert any("verify-result" in t for t in fails(ready(tmp_path, verify=None)))
    assert any("kit" in t for t in fails(ready(tmp_path, kit=None)))
    assert any("MISSING: 2" in t for t in fails(ready(tmp_path, kit="MISSING: a MISSING: b")))


def test_ready_fails_spec_gaps_unlabelled_hardware_and_assumed_fits(tmp_path):
    src = READY_SPEC.replace(', "label": "M3 pin"', "").replace('MEASURE = [("pin bore", 3.3)]', "MEASURE = []")
    f = fails(ready(tmp_path, spec_src=src.replace('{"en": ', '{"fr": ')))
    assert any("MEASURE empty" in t for t in f) and any("LABELS" in t for t in f)
    assert any("without a label: 1" in t for t in f)
    assert any("WINDOW" in t for t in fails(ready(tmp_path, status={"WINDOW": "assumed"})))
    assert not any("WINDOW" in t for t in fails(ready(tmp_path, status={"WINDOW": "assumed"}, coupons=True)))


def test_ready_fails_when_the_best_round_is_not_the_last_or_has_open_items(tmp_path):
    rs = [(0, ready_score(overall=0.9), None), (1, ready_score(overall=0.8), None)]
    assert any("not the last" in t for t in fails(ready(tmp_path, rs=rs)))
    s = ready_score(improvement=["[gate/cad_verify] x"],
                    acceptance=[("a1", "must", "verify", "failed", "held")])
    f = fails(ready(tmp_path, rs=[(0, s, None)]))
    assert any("gate items in its score: 1" in t for t in f) and any("a1" in t for t in f)


def test_measure_item_with_a_gate_is_decided_by_that_gate_not_the_judge():
    plan = {"acceptance": [{"id": "m1", "text": "no mesh read", "how": "measure", "gate": "source", "priority": "must"},
                           {"id": "m2", "text": "edit ok", "how": "measure", "gate": "edit", "priority": "must"}]}
    gates = {"gates": GATES_OK["gates"] + [
        {"name": "source", "kind": "command", "verdict": "PASS", "partial": False, "fails": [], "checks": {}},
        {"name": "edit", "kind": "command", "verdict": "FAIL", "partial": False, "fails": ["FAIL edit"], "checks": {}}]}
    j = judgment()
    j["acceptance"] = {"m1": {"verified": False}, "m2": {"verified": True}}   # the judge cannot see code: ignored
    s = r.score_round(SPEC2, plan, gates, RUB, j, {})
    rows = {a[0]: a[3] for a in s["acceptance"]}
    assert rows == {"m1": "verified", "m2": "failed"}


def test_init_mesh_writes_the_conversion_gates(tmp_path, monkeypatch):
    import trimesh
    root = tmp_path
    (root / "refs").mkdir()
    trimesh.creation.icosphere(subdivisions=2, radius=8).export(root / "refs" / "eye.stl")
    monkeypatch.setattr(r, "ROOT", str(root))
    ws = root / "cad" / "eyes"

    class A:
        pass
    a = A()
    a.ws, a.level, a.purpose, a.pass_criterion = str(ws), "N1", "eyes from jenscolt's mesh", None
    a.must_have, a.must_not, a.ref, a.rounds = None, None, None, 1
    a.mesh, a.edit, a.view = ["eye=refs/eye.stl"], False, None
    assert r.cmd_init(a) == 0
    spec = r.jload(str(ws / "spec.json"))
    assert [g["name"] for g in spec["gates"]] == ["source", "build", "fidelity-eye"]
    assert "--p95" not in spec["gates"][2]["cmd"] and "--view" not in spec["gates"][2]["cmd"]
    assert spec["judge"]["enabled"]
    assert (ws / "images" / "reference.png").exists()
    err, _ = r.check_spec(spec, str(ws))
    assert not err


def test_init_mesh_view_reaches_every_fidelity_gate_and_survives_an_exception(tmp_path, monkeypatch):
    """mesh-to-cad was told the view is set at init, and init had no --view: the agent came back asking for it."""
    import trimesh
    (tmp_path / "refs").mkdir()
    for n in ("shell", "lid"):
        trimesh.creation.box((20, 10, 5)).export(tmp_path / "refs" / f"{n}.stl")
    monkeypatch.setattr(r, "ROOT", str(tmp_path))
    ws = tmp_path / "cad" / "shell"
    p = r.argparse.Namespace(ws=str(ws), level="N1", purpose="a shell", pass_criterion=None, must_have=None,
                             must_not=None, ref=None, rounds=1, edit=False, view="above",
                             mesh=["shell=refs/shell.stl", "lid=refs/lid.stl"])
    assert r.cmd_init(p) == 0
    spec = r.jload(str(ws / "spec.json"))
    fid = [g for g in spec["gates"] if g["name"].startswith("fidelity-")]
    assert len(fid) == 2 and all(g["cmd"].endswith(" --view above") for g in fid)
    assert r.main(["except", str(ws), "shell", "--reason", "owner: fine", "--p95", "2.0"]) == 0
    g = next(g for g in r.jload(str(ws / "spec.json"))["gates"] if g["name"] == "fidelity-shell")
    assert "--p95 2.0" in g["cmd"] and "--view above" in g["cmd"]
    p.view, p.mesh, p.ws = "above", None, str(tmp_path / "cad" / "plain")
    assert r.cmd_init(p) == 2                     # --view without --mesh compares nothing


def test_a_design_may_have_its_own_pass_threshold():
    j = judgment(a=0.69, b=0.69)
    assert not r.score_round(SPEC2, PLAN_S, GATES_OK, RUB, j, {})["passed"]          # rubric threshold 0.75
    spec = dict(SPEC2, judge={"enabled": True, "rubric": "looks", "pass_threshold": 0.69,
                              "pass_threshold_why": "the owner: fine as it is"})
    assert r.score_round(spec, PLAN_S, GATES_OK, RUB, j, {})["passed"]


def test_exceptions_are_recorded_and_required(tmp_path, monkeypatch):
    import trimesh
    root = tmp_path
    (root / "refs").mkdir()
    trimesh.creation.icosphere(subdivisions=2, radius=8).export(root / "refs" / "eye.stl")
    monkeypatch.setattr(r, "ROOT", str(root))
    ws = root / "cad" / "eyes"

    class A:
        pass
    a = A()
    a.ws, a.level, a.purpose, a.pass_criterion = str(ws), "N1", "eyes", None
    a.must_have, a.must_not, a.ref, a.rounds, a.mesh, a.edit = None, None, None, 1, ["eye=refs/eye.stl"], False
    assert r.cmd_init(a) == 0
    spec = r.jload(str(ws / "spec.json"))
    assert spec["dims"]["eye_fidelity"]["value"] == [1.0, 2.0]          # 16 mm: the floors
    # own limits typed by hand, with no exception: validate refuses them
    spec["gates"][2]["cmd"] += " --max 3.0"
    assert any("without an approved exception" in e for e in r.check_exceptions(spec))
    # through `except`: recorded with the reason, the gate rewritten, validate content
    e = A()
    e.ws, e.part, e.reason, e.p95, e.max, e.judge, e.drop = str(ws), "eye", "«good enough as it is»", None, 1.5, 0.65, ["rim"]
    assert r.cmd_except(e) == 0
    spec = r.jload(str(ws / "spec.json"))
    assert "--max 1.5" in spec["gates"][2]["cmd"] and spec["judge"]["pass_threshold"] == 0.65
    assert [x["kind"] for x in spec["exceptions"]] == ["fidelity", "judge", "drop"]
    assert not r.check_exceptions(spec)
    brief = r.brief_md(spec, {}, {}, r.rubric("looks"), [], {}, 0)
    assert "Left out on purpose (approved): `eye`: rim" in brief


def test_bought_part_needs_a_live_listing_or_owned():
    """2026-12-01: the N10 07 the design used was sold by no shop, and the drive was redesigned around the N20."""
    p = plan2()
    p["parts"].append({"name": "n10-motor", "role": "gear motor", "hardware": True})
    p["assembly"].append({"part": "n10-motor", "from": "+x", "tool": "hand", "check": "seated"})
    err, _, _ = r.check_plan(p, SPEC2)
    assert any("n10-motor" in e and ".source" in e for e in err)
    for ok in ("https://www.amazon.es/dp/B0CC923KT1", "owned: Arduino kit"):
        p["parts"][-1]["source"] = ok
        err, _, _ = r.check_plan(p, SPEC2)
        assert not any(".source" in e for e in err), ok
    p["parts"][-1]["source"] = "AliExpress, somewhere"
    err, _, _ = r.check_plan(p, SPEC2)
    assert any(".source" in e for e in err)


def test_an_engineering_question_is_decided_not_asked():
    """2026-12-15: the owner was asked the screw length, the flange shape and the play limit of the leg guide, one by
    one; engineering goes to the plan's alternatives, only the owner's four kinds stay as questions."""
    q = {"q": "M3x20 or M3x25?", "options": ["M3x20", "M3x25"], "default": "M3x25"}
    err, _, _ = r.check_plan(plan2(open_questions=[{**q, "kind": "engineering"}]), SPEC2)
    assert any("engineering is decided" in e for e in err)
    err, _, _ = r.check_plan(plan2(open_questions=[q]), SPEC2)
    assert any("open_questions[0].kind" in e for e in err)


def test_an_owner_question_names_the_brief_key_it_fills():
    q = {"q": "Screw heads under the base: flush or proud?", "options": ["proud 1.2 mm", "flush"],
         "default": "proud 1.2 mm", "kind": "looks"}
    err, _, _ = r.check_plan(plan2(open_questions=[q]), SPEC2)
    assert any("brief_gap" in e for e in err)
    err, _, _ = r.check_plan(plan2(open_questions=[{**q, "brief_gap": "visible_hardware"}]), SPEC2)
    assert not any("open_questions" in e for e in err)
    res = {"q": "Which row did the pin go in without play?", "options": ["20", "25"], "default": "20",
           "kind": "result"}
    err, _, _ = r.check_plan(plan2(open_questions=[res]), SPEC2)
    assert not any("open_questions" in e for e in err)


def test_a_coupon_tests_only_what_depends_on_the_print():
    """2026-12-20: coupons c14, c15 and g5 tested whether a leg spins and whether the body stays on the base under a
    push: behaviour a simulation shows. A coupon needs the print-dependent reason it exists for."""
    item = {"id": "c1", "text": "the leg stub stops within ±10°", "how": "print", "priority": "must"}
    p = plan2()
    p["acceptance"].append(item)
    err, _, _ = r.check_plan(p, SPEC2)
    assert any("why_print" in e and "scenarios" in e for e in err)
    item["why_print"] = "fit"
    err, _, _ = r.check_plan(p, SPEC2)
    assert not any("why_print" in e for e in err)
    p["acceptance"].append({"id": "s1", "text": "the leg turns under ±10° while walking", "how": "verify",
                            "check": "scenarios", "priority": "must"})
    err, _, _ = r.check_plan(p, SPEC2)
    assert not any("acceptance" in e for e in err)


def test_ready_for_coupons_fails_a_coupon_test_without_its_print_reason():
    p = plan2()
    p["acceptance"].append({"id": "c1", "text": "slides free", "how": "print", "priority": "must"})
    items = r.ready_items(p, [], None, {}, [], {}, None, coupons=True)
    assert ("FAIL", "coupon tests without a print reason (why_print): c1") in items
    p["acceptance"][-1]["why_print"] = "friction"
    items = r.ready_items(p, [], None, {}, [], {}, None, coupons=True)
    assert ("PASS", "coupon tests without a print reason (why_print): none") in items


def test_a_plan_can_name_every_check_rh_verify_runs():
    """2026-12-28, Spider-Bot: features, closed, seat and openings could not be named, so five musts went to the
    image judge, who cannot see them, and stayed unverified. The names are the ones the gates' json carries."""
    import glob
    import os
    import re
    from robotics_harness.cad.verify import Report
    src = os.path.dirname(os.path.dirname(os.path.abspath(r.__file__)))
    heads = [h for f in glob.glob(os.path.join(src, "**", "*.py"), recursive=True)
             for h in re.findall(r'rep\.head\(f?"([^"]+)"', open(f, encoding="utf-8").read())]
    rep = Report()
    for h in heads:
        rep.head(h)
    names = {k for k in rep.to_dict()["checks"] if not re.match(r"\d", k)}
    assert len(names) > 18 and names <= set(r.VERIFY_CHECKS), names - set(r.VERIFY_CHECKS)
