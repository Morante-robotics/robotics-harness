"""The profile in two files: harness.toml (committed) and harness.local.toml (this computer, ignored by git); the
private folder made by `rh new-project --private`; `rh doctor` refuses a local path in the committed file."""
import os
import re
import subprocess
import sys
from pathlib import Path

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


def test_an_empty_brief_warns_and_a_filled_one_does_not(tmp_path):
    """2026-12-20: with no product brief, every design asked the owner again what only the brief could settle."""
    (tmp_path / "harness.toml").write_text('[project]\nname = "x"\n')
    assert "goal" in config.brief_gaps(config.load(str(tmp_path)))
    p = rh("doctor", cwd=tmp_path, path="/usr/bin:/bin")
    assert "WARN  [product] brief has gaps (goal, scale" in p.stdout
    filled = "".join(f'{k} = "a value"\n' for k in config.BRIEF_KEYS)
    (tmp_path / "harness.toml").write_text(f'[project]\nname = "y"\n[product]\n{filled}')
    config._CACHE.clear()
    assert config.brief_gaps(config.load(str(tmp_path))) == []
    p = rh("doctor", cwd=tmp_path, path="/usr/bin:/bin")
    assert "[product] brief has gaps" not in p.stdout


def test_the_example_has_a_full_brief():
    from conftest import EXAMPLE
    assert config.brief_gaps(config.load(EXAMPLE)) == []


def test_an_obsolete_key_warns_and_still_loads(tmp_path):
    """A project made with an older harness keeps its harness.toml working; doctor says what to remove."""
    (tmp_path / "harness.toml").write_text('[project]\nname = "x"\n[owner]\nname = "Ada"\nchat_language = "es"\n')
    assert config.load(str(tmp_path))["owner"]["name"] == "Ada"
    p = rh("doctor", cwd=tmp_path, path="/usr/bin:/bin")
    assert "WARN  [owner] chat_language in harness.toml is no longer read" in p.stdout
    assert "docs_language" not in p.stdout


def test_a_copied_build_log_style_warns_and_an_own_one_does_not(tmp_path):
    """Spider-Bot, 2026-12-21: its build-log/STYLE.md was the harness's style three lines apart (one of them naming a
    harness.toml key that does not exist), and it won over the version the project pinned."""
    from robotics_harness.core import rules
    (tmp_path / "harness.toml").write_text('[project]\nname = "x"\n')
    (tmp_path / "build-log").mkdir()
    lines = Path(rules.path("style")).read_text().splitlines()
    for i in (0, len(lines) // 2, len(lines) - 1):
        lines[i] = "Written in `[owner] docs_language`."
    (tmp_path / "build-log" / "STYLE.md").write_text("\n".join(lines) + "\n")
    p = rh("doctor", cwd=tmp_path, path="/usr/bin:/bin")
    assert re.search(r"WARN  build-log/STYLE.md is 9\d% alike to `rh rules style`", p.stdout), p.stdout
    own = "# Build log style\n\nShort entries, in Spanish, one photo each.\n"
    (tmp_path / "build-log" / "STYLE.md").write_text(own)
    p = rh("doctor", cwd=tmp_path, path="/usr/bin:/bin")
    assert "build-log/STYLE.md" not in p.stdout
