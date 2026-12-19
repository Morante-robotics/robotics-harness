"""fresh: the viewer and the manual are stale as soon as a file they were made from changes."""
import os
import sys

import robotics_harness.core.fresh as fresh  # noqa: E402


def test_stamp_then_change(tmp_path, monkeypatch):
    monkeypatch.setattr(fresh, "TARGETS", {"viewer": {"stamp": "viewer/sources.json", "make": "x",
                                                       "inputs": ["cad/robot/*.py"]}})
    (tmp_path / "cad" / "robot").mkdir(parents=True)
    (tmp_path / "viewer").mkdir()
    part = tmp_path / "cad" / "robot" / "shells.py"
    part.write_text("R = 1\n")
    assert fresh.stale("viewer", str(tmp_path)) == ["(never stamped)"]
    fresh.stamp("viewer", str(tmp_path))
    assert fresh.stale("viewer", str(tmp_path)) == []
    part.write_text("R = 2\n")
    assert fresh.stale("viewer", str(tmp_path)) == ["cad/robot/shells.py"]
    (tmp_path / "cad" / "robot" / "layout.py").write_text("")
    assert fresh.stale("viewer", str(tmp_path)) == ["cad/robot/layout.py", "cad/robot/shells.py"]
    assert fresh.check(str(tmp_path)) == 1


def test_only_a_milestone_commit_needs_them_current():
    """The viewer and the manual are remade per milestone (a plate, a kit, a build-log entry)."""
    assert not fresh.is_milestone(["cad/robot/shells.py", "tools/cad_verify.py"])
    assert fresh.is_milestone(["cad/robot/shells.py", "print/robot/robot-red-1.3mf"])
    assert fresh.is_milestone(["kits/05-c14-joint/kit.html"]) and not fresh.is_milestone(["kits/README.md"])
    assert fresh.is_milestone(["build-log/5-final-assembly.md"]) and fresh.is_milestone(["build-log.md"])


def test_a_printed_kit_or_an_inbox_file_needs_its_entry(tmp_path):
    """2026-12-18: kit 05 and the Inbox of 2026-12-15/16 went two days with no build-log entry and nothing said so."""
    kit = tmp_path / "kits" / "05-c14-joint"
    kit.mkdir(parents=True)
    (kit / "notes.json").write_text("{}")
    (tmp_path / "kits" / "assembly-manual").mkdir()
    (tmp_path / "build-log").mkdir()
    (tmp_path / "build-log" / "STYLE.md").write_text("kits/05-c14-joint")
    inbox = tmp_path / "Inbox"
    inbox.mkdir()
    (inbox / "_para-subir").mkdir()
    photo = inbox / "2026-12-16-c14.jpg"
    photo.write_text("")
    assert fresh.untold(str(tmp_path), str(inbox), days=-1) == ["kit 05-c14-joint", "inbox 2026-12-16-c14.jpg"]
    assert fresh.untold(str(tmp_path), str(inbox), days=3) == []          # fresh: printed, result not back yet
    (tmp_path / "build-log" / "5-final-assembly.md").write_text("[kit 05](../kits/05-c14-joint/kit.html)")
    photo.unlink()
    assert fresh.untold(str(tmp_path), str(inbox), days=-1) == []
