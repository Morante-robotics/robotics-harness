"""The profile in two files: harness.toml (committed) and harness.local.toml (this computer, ignored by git); the
private folder made by `rh new-project --private`; `rh doctor` refuses a local path in the committed file."""
import os
import subprocess
import sys

from robotics_harness.core import config


def rh(*args, cwd, path=None):
    env = dict(os.environ, PATH=path) if path else None
    return subprocess.run([sys.executable, "-m", "robotics_harness.cli", *args], cwd=cwd, capture_output=True,
                          text=True, env=env)


def test_new_project_with_its_private_folder(tmp_path):
    p = rh("new-project", "bot", "--dir", str(tmp_path), "--private", str(tmp_path / "bot-private"), cwd=tmp_path)
    assert p.returncode == 0, p.stderr
    root, priv = tmp_path / "bot", tmp_path / "bot-private"
    for f in ("plan.md", "tracking.md", "interventions.csv", "references", "inbox"):
        assert (priv / f).exists(), f
    assert "{{" not in (priv / "plan.md").read_text()
    assert (root / "harness.local.toml").exists() and not (root / "harness.local.toml.example").exists()
    assert "harness.local.toml" in (root / ".gitignore").read_text()
    assert (root / "ai-log.md").exists()
    assert config.load(str(root))["private"]["dir"] == str(priv)
    assert config.committed_local_keys(str(root)) == []


def test_a_private_folder_inside_the_project_is_refused(tmp_path):
    p = rh("new-project", "bot", "--dir", str(tmp_path), "--private", str(tmp_path / "bot" / "private"), cwd=tmp_path)
    assert p.returncode != 0 and "inside the project" in (p.stderr + p.stdout)


def test_local_file_wins_and_a_committed_local_path_fails_doctor(tmp_path):
    (tmp_path / "harness.toml").write_text('[project]\nname = "x"\n[private]\ndir = "~/somewhere"\n'
                                           '[slicer]\napp = "/opt/slicer"\nbed_type = "Cool Plate"\n')
    (tmp_path / "harness.local.toml").write_text('[compute]\nthreads = 12\n')
    cfg = config.load(str(tmp_path))
    assert cfg["compute"]["threads"] == 12 and cfg["slicer"]["bed_type"] == "Cool Plate"
    assert config.committed_local_keys(str(tmp_path)) == ["[private] dir", "[slicer] app"]
    p = rh("doctor", cwd=tmp_path, path="/usr/bin:/bin")          # no `claude` on PATH: no plugin query
    assert p.returncode == 1
    assert "FAIL  [private] dir is in harness.toml (committed)" in p.stdout
    assert "FAIL  [slicer] app is in harness.toml (committed)" in p.stdout


def test_doctor_help_does_not_run_doctor(tmp_path):
    p = rh("doctor", "--help", cwd=tmp_path)
    assert p.returncode == 0 and "usage: rh doctor" in p.stdout
