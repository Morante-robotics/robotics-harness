"""The worked example (examples/boxed-block) goes through the whole chain: build, every check, the plan, the gates.
It is the harness's end-to-end test: a change that breaks a real design breaks here first."""
import os
import subprocess
import sys

import pytest

EXAMPLE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "boxed-block"))
DESIGN = os.path.join(EXAMPLE, "cad", "boxed-block")


def run(args, cwd=EXAMPLE):
    env = dict(os.environ, CAD_BUDGET="0", MPLBACKEND="Agg")
    return subprocess.run([sys.executable, *args], cwd=cwd, capture_output=True, text=True, env=env, timeout=900)


@pytest.fixture(scope="module")
def built():
    p = run(["build.py"], cwd=DESIGN)
    assert p.returncode == 0, p.stdout + p.stderr
    return p


def test_full_verify_passes(built, tmp_path):
    out = tmp_path / "verify.txt"
    p = run(["-m", "robotics_harness.cli", "verify", "cad/boxed-block/verify.py", "--out", str(out)])
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    assert out.read_text().splitlines()[0].startswith("cad_verify: PASS")


def test_plan_validates_and_gates_pass(built):
    p = run(["-m", "robotics_harness.cli", "rounds", "validate", "cad/boxed-block"])
    assert p.returncode == 0 and "PASS plan" in p.stdout, p.stdout + p.stderr
    p = run(["-m", "robotics_harness.cli", "rounds", "check", "cad/boxed-block"])
    assert p.returncode == 0 and "PASS gates" in p.stdout, p.stdout + p.stderr


def test_example_bought_parts():
    p = run(["-m", "pytest", "-q", "tests"])
    assert p.returncode == 0, p.stdout + p.stderr


def test_figures_and_kit_of_the_example(built, tmp_path):
    """The example's MEASURE has no section geometry: rh figures and rh kit crashed on it (KeyError 'point'), found
    by a real install. Both now run, and a measurement without geometry still reaches the sheet and the kit."""
    p = run(["-m", "robotics_harness.cli", "figures", "cad/boxed-block/verify.py", str(tmp_path / "fig")])
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    assert {"assembly-steps.png", "exploded.png", "measure.png"} <= set(os.listdir(tmp_path / "fig"))
    notes = tmp_path / "notes.json"
    notes.write_text('{"glossary": [["window", "the frame\'s square opening"]]}')
    p = run(["-m", "robotics_harness.cli", "kit", "cad/boxed-block/verify.py", str(tmp_path / "kit"),
             "--notes", str(notes)])
    # exit 1 = the kit was written with MISSING lines (the example has no notes): expected here, a crash is not
    assert p.returncode in (0, 1) and "Traceback" not in p.stderr and "MISSING" in p.stdout, p.stdout + p.stderr
    html = (tmp_path / "kit" / "kit.html").read_text()
    assert "block in its window: side gap" in html and "the frame&#x27;s square opening" in html
