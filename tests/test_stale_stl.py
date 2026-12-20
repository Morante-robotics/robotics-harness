"""verify.stale: an exported STL older than its design's build.py or one of the project's shared CAD modules
(cad/*.py, cad/cots/*.py) is stale, and the run fails before any check."""
import os

import robotics_harness.cad.verify as cad_verify  # noqa: E402


def _design(tmp_path):
    d = tmp_path / "cad" / "arm"
    (d / "out").mkdir(parents=True)
    (tmp_path / "cad" / "cots").mkdir()
    stl, build = d / "out" / "a.stl", d / "build.py"
    stl.write_text("solid a\nendsolid a\n")
    build.write_text("# model\n")
    for f in (tmp_path / "cad" / "fits.py", tmp_path / "cad" / "cots" / "m3.py"):
        f.write_text("X = 1\n")
        os.utime(f, (50, 50))
    os.utime(build, (50, 50))
    os.utime(stl, (100, 100))
    return stl, build


def test_stale_after_its_build(tmp_path):
    stl, build = _design(tmp_path)
    assert cad_verify.stale(str(stl)) == []
    os.utime(build, (200, 200))
    assert cad_verify.stale(str(stl)) == ["build.py"]


def test_stale_after_a_shared_module(tmp_path):
    """The shared modules were looked up inside the installed package: a new fit in cad/fits.py never made an old
    STL stale, so the checks measured a part built with the previous clearances."""
    stl, _ = _design(tmp_path)
    os.utime(tmp_path / "cad" / "fits.py", (200, 200))
    assert cad_verify.stale(str(stl)) == [os.path.join("..", "fits.py")]
    os.utime(tmp_path / "cad" / "cots" / "m3.py", (300, 300))
    assert os.path.join("..", "cots", "m3.py") in cad_verify.stale(str(stl))


def test_no_build(tmp_path):
    (tmp_path / "out").mkdir()
    stl = tmp_path / "out" / "a.stl"
    stl.write_text("solid a\nendsolid a\n")
    assert cad_verify.stale(str(stl)) == []


def test_rewritten_unchanged_is_not_stale(tmp_path):
    """Spider-Bot, 2026-12-20: a merge rewrote build.py and the shared modules with the same contents but a new date, and
    every STL counted as stale (an 8-minute rebuild of identical parts). With the export's stamp the contents decide."""
    from robotics_harness.cad import build as B
    stl, build = _design(tmp_path)
    B.stamp(str(stl))
    os.utime(build, (200, 200))
    os.utime(tmp_path / "cad" / "fits.py", (200, 200))
    assert cad_verify.stale(str(stl)) == []


def test_changed_with_a_stamp_is_stale(tmp_path):
    from robotics_harness.cad import build as B
    stl, build = _design(tmp_path)
    B.stamp(str(stl))
    build.write_text("# model, changed\n")
    os.utime(build, (10, 10))                       # even dated before the STL: the contents changed
    assert cad_verify.stale(str(stl)) == ["build.py"]
    (tmp_path / "cad" / "dfm.py").write_text("Y = 2\n")   # a new shared module
    assert os.path.join("..", "dfm.py") in cad_verify.stale(str(stl))


def test_stamp_of_another_stl_falls_back_to_dates(tmp_path):
    """A stamp written for a different STL (the file replaced since) proves nothing: dates decide again."""
    from robotics_harness.cad import build as B
    stl, build = _design(tmp_path)
    B.stamp(str(stl))
    stl.write_text("solid b\nendsolid b\n")
    os.utime(stl, (100, 100))
    os.utime(build, (200, 200))
    assert cad_verify.stale(str(stl)) == ["build.py"]
