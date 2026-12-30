"""fresh: the viewer and the manual are stale as soon as a file they were made from changes."""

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
    assert fresh.is_milestone(["kits/assembly-manual/manual.html"]) and not fresh.is_milestone(["kits/README.md"])
    assert fresh.is_milestone(["build-log/5-final-assembly.md"]) and fresh.is_milestone(["build-log.md"])


def test_a_step_kit_or_an_inbox_file_left_in_the_private_folder_needs_its_entry(tmp_path):
    """2026-12-18: kit 05 and the Inbox of 2026-12-15/16 went two days with no build-log entry and nothing said so."""
    kits, inbox = tmp_path / "kits", tmp_path / "Inbox"
    (kits / "05-c14-joint").mkdir(parents=True)
    (inbox / "_to-upload").mkdir(parents=True)
    photo = inbox / "2026-12-16-c14.jpg"
    photo.write_text("")
    assert fresh.untold(str(inbox), str(kits), days=-1) == ["kit 05-c14-joint", "inbox 2026-12-16-c14.jpg"]
    assert fresh.untold(str(inbox), str(kits), days=3) == []              # fresh: printed, result not back yet
    (kits / "05-c14-joint").rmdir()                                       # its entry is written: both are emptied
    photo.unlink()
    assert fresh.untold(str(inbox), str(kits), days=-1) == [] and fresh.untold(None, None, days=-1) == []


def _datasheet(section0):
    """The template's datasheet with section0 in place of its empty §0 table body."""
    from test_prompts import TEMPLATE
    text = (TEMPLATE / "cad" / "_template" / "datasheet.md").read_text()
    head = "| Date | Decided | The owner's words | What follows |\n|---|---|---|---|\n"
    assert head in text
    return text.replace(head, head + section0, 1)


def test_the_template_datasheet_section0_is_found_and_empty():
    """Its opening paragraph says what §0 is, and the table header is not a decision."""
    assert fresh.section0_entries(_datasheet("")) == 0
    assert fresh.section0_entries("# x\n\n## 1. Parts\n\n- a\n") is None


def test_a_datasheet_section0_grown_into_a_journal_warns(tmp_path, monkeypatch, capsys):
    """Spider-Bot, 2026-12-21: a robot datasheet's §0 «Decided, not planned yet» had grown to ~60 lines of session notes
    (decisions long planned and built, closed sections) and buried the one open decision."""
    monkeypatch.setattr(fresh, "TARGETS", {})
    design = tmp_path / "cad" / "arm"
    design.mkdir(parents=True)
    (tmp_path / "cad" / "_template").mkdir()
    rows = [f"| 2026-12-{d:02d} | decision {d} | «yes» | plan it |\n" for d in range(1, 14)]
    sheet = design / "datasheet.md"

    sheet.write_text(_datasheet("".join(rows[:12])))       # twelve open decisions: still a list of decisions
    assert fresh.check(str(tmp_path), inbox="") == 0
    assert "§0" not in capsys.readouterr().out

    sheet.write_text(_datasheet("".join(rows)))            # thirteen: WARN, and the check still passes
    assert fresh.check(str(tmp_path), inbox="") == 0
    assert "WARN  cad/arm/datasheet.md §0 holds 13 entries (> 12)" in capsys.readouterr().out

    notes = "".join(f"- 2026-12-{d:02d}: modelled and checked,\n  see the plan\n" for d in range(1, 21))
    sheet.write_text(_datasheet(f"\n{notes}\nThe leg guide is closed.\n"))
    assert fresh.section0_entries(sheet.read_text()) == 21  # a list item's second line is not an entry
    assert fresh.journals(str(tmp_path)) == [("cad/arm/datasheet.md", 21)]
    sheet.write_text(_datasheet("").replace("## Status", f"## 1. Notes\n\n{notes}\n## Status"))
    assert fresh.journals(str(tmp_path)) == []


def test_a_build_log_entry_that_grew_too_long_warns(tmp_path, monkeypatch, capsys):
    """Spider-Bot, 2026-12-30: a file of the build log had grown to 6,500 words and nothing said so. Only what a reader
    sees counts: not link targets, tags, code or folded details."""
    monkeypatch.setattr(fresh, "TARGETS", {})
    log = tmp_path / "build-log"
    log.mkdir()
    unseen = ("<details><summary>Data</summary>\n\n" + "row " * 500 + "\n</details>\n```\n" + "cmd " * 500 + "\n```\n"
              + '<img src="a.jpg" alt="' + "alt " * 500 + '">\n')
    entry = log / "2-arm.md"
    entry.write_text("# Arm\n\n## Arm\n\n" + "story " * 1000 + "\n\n### Short\n\n" + "word " * 900 + unseen
                     + "\n### Long\n\n#### Steps\n\n" + "word " * 901)
    (log / "STYLE.md").write_text("### Own style\n\n" + "word " * 1000)
    assert fresh.long_entries(str(tmp_path)) == [("build-log/2-arm.md", "Long", 902)]      # «Steps» is a word too
    assert fresh.check(str(tmp_path)) == 0                                                 # it does not fail
    assert "WARN  build-log/2-arm.md «Long» is 902 words long (> 900)" in capsys.readouterr().out
    entry.write_text("### Long\n\n" + "word " * 300)
    assert fresh.long_entries(str(tmp_path)) == []
