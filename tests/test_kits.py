"""kits: the repo's assembly manual is stamped where `rh fresh` looks for it, and its plates follow [project] robot."""
import os
import zipfile

import robotics_harness.core.fresh as fresh
import robotics_harness.core.kits as kits


def _project(tmp_path, toml=""):
    (tmp_path / "harness.toml").write_text(toml)
    manual = tmp_path / "kits" / "assembly-manual"
    manual.mkdir(parents=True)
    (manual / "notes.json").write_text("{}")
    return manual


def test_the_repo_manual_is_stamped_and_then_current(tmp_path):
    """Built from the tools/ layout, the manual's folder was looked up inside the package: never stamped, so every
    milestone commit of a project with a manual was refused as STALE."""
    manual = _project(tmp_path)
    assert kits.repo_manual_root(str(manual)) == str(tmp_path)
    assert fresh.stale("manual", str(tmp_path)) == ["(never stamped)"]
    fresh.stamp("manual", root=kits.repo_manual_root(str(manual)))
    assert fresh.stale("manual", str(tmp_path)) == []


def test_a_copy_is_never_stamped(tmp_path):
    manual = _project(tmp_path)
    other = tmp_path / "private-copy"
    other.mkdir()
    assert kits.repo_manual_root(str(other)) is None
    assert kits.repo_manual_root(str(manual)) == str(tmp_path)


def test_plates_follow_the_robot_key(tmp_path):
    _project(tmp_path, '[project]\nrobot = "walker"\n')
    spec = tmp_path / "cad" / "walker" / "verify.py"
    spec.parent.mkdir(parents=True)
    spec.write_text("")
    assert kits.print_dir(str(spec)) == os.path.join(str(tmp_path), "print", "walker")


def test_a_plate_with_parts_switched_off_is_seen(tmp_path):
    """2026-12-29, Spider-Bot: the yellow plate was saved with only the five parts the owner lacked."""
    def plate(*on):
        p = tmp_path / "p.3mf"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("3D/3dmodel.model", "<build>" + "".join(f'<item objectid="{i}" printable="{v}"/>' for i, v in enumerate(on)))
        return str(p)
    assert kits.switched_off(plate(1, 0, 0)) == 2
    assert kits.switched_off(plate(1, 1)) == 0


def test_the_hardware_link_follows_repo_and_branch():
    """A project in a subfolder of a repo gave …/tree/main/<folder>/blob/main/hardware.md: a broken link."""
    assert kits.hardware_url("https://github.com/o/r", "main") == "https://github.com/o/r/blob/main/hardware.md"
    assert kits.hardware_url("https://github.com/o/r/", "trunk") == "https://github.com/o/r/blob/trunk/hardware.md"
    assert (kits.hardware_url("https://github.com/o/r/tree/main/examples/x", "main")
            == "https://github.com/o/r/blob/main/examples/x/hardware.md")
    assert kits.hardware_url("", "main") == "../../hardware.md"


def test_glossary_takes_a_dict_or_pairs():
    """The step kit iterated the glossary as pairs and the manual as a dict: the other form crashed each one."""
    assert kits.glossary({"glossary": {"crank": "a turning arm"}}) == {"crank": "a turning arm"}
    assert kits.glossary({"glossary": [["crank", "a turning arm"]]}) == {"crank": "a turning arm"}
    assert kits.glossary({}) == {}
