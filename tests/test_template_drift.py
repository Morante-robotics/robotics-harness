"""The worked example is a project made from the template plus its own design: the files they share stay identical,
so a change to the template that the example does not get (or the reverse) fails here instead of drifting."""
import filecmp
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TEMPLATE = os.path.join(ROOT, "src", "robotics_harness", "templates", "project")
EXAMPLE = os.path.join(ROOT, "examples", "boxed-block")
# The example's own: its name, its profile and pin, its story and its parts
OWN = {"AGENTS.md", "README.md", "build-log.md", "build-log/1-workshop.md", "hardware.md", "harness.toml",
       "pyproject.toml"}
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".venv", "out", "rounds"}


def test_shared_files_are_identical():
    differ, missing = [], []
    for d, dirs, files in os.walk(TEMPLATE):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), TEMPLATE)
            if rel in OWN or f.endswith(".pyc"):
                continue
            other = os.path.join(EXAMPLE, rel)
            if not os.path.exists(other):
                missing.append(rel)
            elif not filecmp.cmp(os.path.join(d, f), other, shallow=False):
                differ.append(rel)
    assert not missing and not differ, f"example lacks {missing}, differs in {differ}"
