"""`rh new-project`, `rh new-design` and harness.toml: a project starts complete and its profile is read."""
import os
import subprocess
import sys

from robotics_harness import __version__
from robotics_harness.core import config


def rh(*args, cwd):
    return subprocess.run([sys.executable, "-m", "robotics_harness.cli", *args], cwd=cwd, capture_output=True,
                          text=True)


def test_new_project_and_design(tmp_path):
    p = rh("new-project", "my-bot", "--dir", str(tmp_path), cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    assert "first step: what study and simulation can settle" in p.stdout and "calibration" not in p.stdout
    root = tmp_path / "my-bot"
    phases = [r for r in (root / "README.md").read_text().splitlines() if r.startswith("| 1 · ")]
    assert len(phases) == 1 and "simulation" in phases[0]        # nothing is printed to start a project
    for f in ("harness.toml", "AGENTS.md", "CLAUDE.md", "pyproject.toml", "hardware.md", "cad/fits.py", "cad/dfm.py",
              "cad/cots/m3.py", "cad/_template/build.py", ".githooks/pre-commit",
              ".github/workflows/tests.yml"):
        assert (root / f).exists(), f
    text = (root / "pyproject.toml").read_text()
    assert f"@v{__version__}" in text and "{{" not in text
    assert 'name = "my-bot"' in (root / "harness.toml").read_text()
    assert os.access(root / ".githooks" / "pre-commit", os.X_OK)
    p = rh("new-design", "gear-train", cwd=root)
    assert p.returncode == 0, p.stderr
    assert (root / "cad" / "gear-train" / "build.py").exists()
    assert not (root / "cad" / "gear-train" / "spec.json").exists()      # written by `rh rounds init`
    assert rh("new-project", "Bad_Name", "--dir", str(tmp_path), cwd=tmp_path).returncode != 0


def test_profile_defaults_and_override(tmp_path):
    (tmp_path / "harness.toml").write_text('[owner]\nname = "Ada"\n[printer]\nbed = [180, 180, 180]\n'
                                           '[private]\ndir = "../private"\n')
    (tmp_path / "sub").mkdir()
    root = config.project_root(str(tmp_path / "sub"))
    assert root == str(tmp_path)
    cfg = config.load(root)
    assert cfg["owner"]["name"] == "Ada" and "chat_language" not in cfg["owner"]
    assert cfg["printer"]["bed"] == [180, 180, 180] and cfg["material"]["strength_mpa"] == 39.0
    assert cfg["private"]["refs"] == os.path.normpath(os.path.join(tmp_path, "..", "private", "references"))
