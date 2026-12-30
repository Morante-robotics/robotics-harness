""".github/versions.py puts the libraries and the actions at their newest version (the workflow `versions`)."""
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / ".github" / "versions.py"
spec = importlib.util.spec_from_file_location("versions", SCRIPT)
versions = importlib.util.module_from_spec(spec)
spec.loader.exec_module(versions)

PROJECT = """[project]
dependencies = [
    "numpy>=2.5",
    "stuck>=1.0",
    "waits==3.0; sys_platform != 'linux'",
]
[tool.versions.hold]
waits = "4.0 turns contacts round"
"""


def test_a_version_goes_up_only_for_its_own_library():
    t = versions.raise_to('"numpy>=2.5",\n"numpy-stl>=1.0",\n"gmsh>=5.0.0; sys_platform"', "numpy", "2.6.0")
    assert t == '"numpy>=2.6.0",\n"numpy-stl>=1.0",\n"gmsh>=5.0.0; sys_platform"'
    assert '"gmsh>=6.1; sys_platform"' in versions.raise_to(t, "gmsh", "6.1")


@pytest.fixture
def project(tmp_path, monkeypatch):
    """A project with three libraries behind, and a uv that cannot fit the newest `stuck`."""
    (tmp_path / "pyproject.toml").write_text(PROJECT)
    lock = {"numpy": "2.5.0", "stuck": "1.0", "waits": "3.0", "under": "1.0"}

    def write_lock():
        (tmp_path / "uv.lock").write_text("".join(f"[[package]]\nname = {json.dumps(n)}\nversion = {json.dumps(v)}\n"
                                                  for n, v in lock.items()))
    write_lock()

    def uv(root, *args):
        err = ""
        if args[0] == "tree":
            out = "\n".join(f"├── {n} v{lock[n]} (latest: v{v})" for n, v in (("numpy", "2.6.0"), ("stuck", "2.0"), ("waits", "4.0")))
            return subprocess.CompletedProcess(args, 0, out, "")
        text = (tmp_path / "pyproject.toml").read_text()
        if "stuck>=2.0" in text:
            err = "Using CPython 3.12\n  × No solution found:\n  ╰─▶ friend depends on stuck<2"
        elif "numpy>=2.6.0" in text:
            lock.update({"numpy": "2.6.0", "under": "1.1"} if "--upgrade" in args else {"numpy": "2.6.0"})
            write_lock()
        return subprocess.CompletedProcess(args, 1 if err else 0, "", err)
    monkeypatch.setattr(versions, "uv", uv)
    return tmp_path


def test_what_fits_goes_up_and_the_rest_says_why(project):
    ours, stay, others = versions.libraries(str(project))
    assert ours == [("numpy", "2.5.0", "2.6.0")] and others == 1
    assert stay == [("stuck", "2.0", "No solution found: friend depends on stuck<2"), ("waits", "4.0", "4.0 turns contacts round")]
    text = (project / "pyproject.toml").read_text()
    assert '"numpy>=2.6.0"' in text and '"stuck>=1.0"' in text and '"waits==3.0;' in text


def test_actions_go_up_in_the_workflows_of_the_repo_and_of_the_template(tmp_path):
    for g in versions.FLOWS:
        f = tmp_path / g.replace("*", "ci")
        f.parent.mkdir(parents=True)
        f.write_text("      - uses: actions/checkout@v4        # why\n      - uses: a/b/sub@v2.1.0\n")
    newest = {"actions/checkout": "v7", "a/b": "v2.1.0"}
    assert versions.actions(str(tmp_path), newest.get) == [("actions/checkout", "v4", "v7")]
    for g in versions.FLOWS:
        assert (tmp_path / g.replace("*", "ci")).read_text() == "      - uses: actions/checkout@v7        # why\n      - uses: a/b/sub@v2.1.0\n"
