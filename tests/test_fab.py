"""fab: the slicer is never waited out, presets merge their inheritance, part arguments parse, and the print report
adds up a sliced plate's grams per feature and object."""
import json
import sys
import zipfile

import pytest

from robotics_harness.fab import plate, print_report


def test_a_hung_slicer_is_stopped(tmp_path):
    with pytest.raises(SystemExit, match="did not finish"):
        plate.run_slicer([sys.executable, "-c", "import time; time.sleep(30)"], str(tmp_path), limit=0.5)


def test_presets_merge_their_inheritance(tmp_path, monkeypatch):
    (tmp_path / "process").mkdir()
    (tmp_path / "process" / "base.json").write_text(json.dumps({"layer_height": "0.2", "wall_loops": "2"}))
    (tmp_path / "process" / "fine.json").write_text(json.dumps({"inherits": "base", "layer_height": "0.1"}))
    monkeypatch.setattr(plate, "SYSTEM", str(tmp_path))
    assert plate.flat("process", "fine") == {"layer_height": "0.1", "wall_loops": "2"}


def test_part_arguments():
    assert plate.parse("a.stl") == ("a.stl", [0, 0, 0], 1, None)
    assert plate.parse("a.stl@90,0,45x3") == ("a.stl", [90.0, 0.0, 45.0], 3, None)
    assert plate.parse("a.stl@0,0,0:10,20") == ("a.stl", [0.0, 0.0, 0.0], 1, [10.0, 20.0])


GCODE = """; filament_diameter: 1.75
; filament_density: 1.24
; total estimated time: 1h 2m
M83
; start printing object, unique label id: 7
; FEATURE: Outer wall
G1 X1 Y1 E10
G1 E2
G1 X2 Y2 E-1
; FEATURE: Support
G1 X3 Y3 E5
; stop printing object, unique label id: 7
; FEATURE: Support
G1 X4 Y4 E1
"""
SLICE_INFO = '<config><plate><object identify_id="7" name="bracket"/></plate></config>'


def test_print_report_grams(tmp_path):
    """Un-retractions (E with no move) and retractions lay no material; support outside an object is counted apart."""
    path = tmp_path / "plate.3mf"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("Metadata/plate_1.gcode", GCODE)
        z.writestr("Metadata/slice_info.config", SLICE_INFO)
    r = print_report.report(str(path))
    g = 3.14159265 * 0.875 ** 2 * 1.24 / 1000            # grams per mm of 1.75 mm PLA
    assert r["time"] == "1h 2m"
    assert r["features_g"]["Outer wall"] == pytest.approx(10 * g, abs=0.01)
    assert r["support_g"] == pytest.approx(6 * g, abs=0.01)
    assert r["support_outside_objects_g"] == pytest.approx(1 * g, abs=0.01)
    (obj,) = r["objects"]
    assert obj["object"] == "bracket" and obj["support_g"] == pytest.approx(5 * g, abs=0.01)


def test_an_unsliced_project_is_refused(tmp_path):
    path = tmp_path / "plate.3mf"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("3D/3dmodel.model", "")
    with pytest.raises(SystemExit, match="is the project sliced"):
        print_report.report(str(path))
