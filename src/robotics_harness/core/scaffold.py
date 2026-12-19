"""Start a project, or a design inside one, from the harness's templates.

    rh new-project NAME [--dir PARENT]   # PARENT/NAME: harness.toml, AGENTS.md (+ CLAUDE.md), cad/ (fits, dfm, cots, _template),
                                         # build log, kits/, print/, sim/, CI and the pre-commit hook
    rh new-design NAME                   # cad/NAME from the project's own cad/_template (run from the project root)

The project template pins this harness version in its pyproject.toml; `uv sync` there installs it.
"""
import argparse
import os
import re
import shutil
import sys

from robotics_harness import __version__
from robotics_harness.core import config

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "project")
KEBAB = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
TEXT = (".md", ".toml", ".py", ".json", ".yml", ".csv", ".txt", "")


def _fill(path, name):
    if not path.endswith(TEXT) and os.path.basename(path) not in (".gitignore", "pre-commit"):
        return
    with open(path, encoding="utf-8") as f:
        s = f.read()
    t = s.replace("{{name}}", name).replace("{{version}}", __version__)
    if t != s:
        with open(path, "w", encoding="utf-8") as f:
            f.write(t)


def new_project(name, parent):
    if not KEBAB.match(name):
        sys.exit(f"ERROR project name {name!r}: kebab-case (my-robot)")
    dest = os.path.abspath(os.path.join(parent, name))
    if os.path.exists(dest) and os.listdir(dest):
        sys.exit(f"ERROR {dest} exists and is not empty")
    shutil.copytree(TEMPLATE, dest, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", "out", "rounds", ".cad_verify_cache.pkl"))
    for d, _, files in os.walk(dest):
        for f in files:
            _fill(os.path.join(d, f), name)
    os.chmod(os.path.join(dest, ".githooks", "pre-commit"), 0o755)
    print(f"PASS project {name} in {dest}")
    print("  next:\n"
          f"    cd {dest} && git init && git config core.hooksPath .githooks\n"
          "    edit harness.toml (owner, languages, printer, slicer, private folder)\n"
          "    uv sync && uv run rh doctor\n"
          "    commit uv.lock with the project (its CI runs uv sync --locked)\n"
          "    in Claude Code: /plugin marketplace add Morante-robotics/robotics-harness\n"
          "                    /plugin install robotics-harness@morante-robotics\n"
          "    first step: the calibration plate (docs/method/cad.md)")
    return 0


def new_design(name):
    if not KEBAB.match(name):
        sys.exit(f"ERROR design name {name!r}: kebab-case (gear-train)")
    root = config.project_root()
    src = os.path.join(root, "cad", "_template")
    if not os.path.isdir(src):
        src = os.path.join(TEMPLATE, "cad", "_template")
    dest = os.path.join(root, "cad", name)
    if os.path.exists(dest):
        sys.exit(f"ERROR {dest} exists")
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "out", "rounds", "images",
                                                            ".cad_verify_cache.pkl", ".verify-last.txt",
                                                            "verify-result.txt", "design-plan.md",
                                                            "spec.json", "plan.json"))
    print(f"PASS design cad/{name}\n  next: uv run rh rounds init cad/{name} --level N2 --purpose \"...\" (writes spec.json),"
          f" then plan.json (example: cad/_template/plan.json) and uv run rh rounds validate cad/{name}")
    return 0


def main():
    if os.environ.get("RH_COMMAND") == "new-design":
        ap = argparse.ArgumentParser(prog="rh new-design", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
        ap.add_argument("name")
        return new_design(ap.parse_args().name)
    ap = argparse.ArgumentParser(prog="rh new-project", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--dir", default=".", help="parent folder (default: the current one)")
    a = ap.parse_args()
    return new_project(a.name, a.dir)


if __name__ == "__main__":
    sys.exit(main())
