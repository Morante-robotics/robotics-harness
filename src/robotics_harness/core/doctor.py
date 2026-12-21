"""Is this machine and this project ready for the harness? One line per item: ok, WARN or FAIL.

    rh doctor            # from the project root; exit 1 on any FAIL

Checks the installed harness against the version the project pins, the profile (harness.toml), the private folder,
the slicer, the optional libraries (FEA, simulation), a build-log style copied from the harness's and the Claude Code
plugin. Paste its output in a bug report.
"""
import argparse
import difflib
import importlib.util
import json
import os
import platform
import re
import shutil
import subprocess
import sys

from robotics_harness import __version__
from robotics_harness.core import config, rules


def _line(level, text):
    print(f"{level:5s} {text}")
    return level


STYLE_COPY = 0.9         # a project build-log/STYLE.md this alike to rules/style.md is a copy, not a choice


def style_copy(root):
    """How alike (0..1) the project's build-log/STYLE.md is to `rh rules style`; None when it has none."""
    style = os.path.join(root, "build-log", "STYLE.md")
    if not os.path.exists(style):
        return None
    with open(style, encoding="utf-8") as mine, open(rules.path("style"), encoding="utf-8") as theirs:
        return difflib.SequenceMatcher(None, mine.read().splitlines(), theirs.read().splitlines()).ratio()


def main():
    argparse.ArgumentParser(prog="rh doctor", description=__doc__,
                            formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    out = []
    root = config.project_root()
    cfg = config.load(root)
    out.append(_line("ok", f"robotics-harness {__version__}, Python {platform.python_version()}, {platform.system()} "
                           f"{platform.machine()}"))
    out.append(_line("ok", f"project root {root}"))

    if not cfg["_file"]:
        out.append(_line("FAIL", "no harness.toml here or above: run from the project root, or `rh new-project`"))
    else:
        out.append(_line("ok", f"profile {os.path.relpath(cfg['_file'], root)}: project «{cfg['project']['name']}», "
                               f"owner «{cfg['owner']['name']}», printer {cfg['printer']['model']}"))
        for k, why in config.obsolete_keys(root):
            out.append(_line("WARN", f"{k} in harness.toml is no longer read ({why}): remove it"))
        for k in config.committed_local_keys(root):
            out.append(_line("FAIL", f"{k} is in harness.toml (committed): move it to {config.LOCAL_FILE} (git ignores it)"))
        if cfg["owner"]["name"] == "the owner":
            out.append(_line("WARN", "[owner] name is the default «the owner»"))
        gaps = config.brief_gaps(cfg)
        if gaps:
            out.append(_line("WARN", f"[product] brief has gaps ({', '.join(gaps)}): the coordinator interviews the "
                                     "owner once (skill new-project, step 1b) instead of asking design by design"))

    pyproject = os.path.join(root, "pyproject.toml")
    if os.path.exists(pyproject):
        m = re.search(r"robotics-harness[^\n]*@v(\d+\.\d+\.\d+)", open(pyproject, encoding="utf-8").read())
        if m and m.group(1) != __version__:
            out.append(_line("WARN", f"pyproject pins v{m.group(1)}, installed {__version__}: uv sync"))
        elif m:
            out.append(_line("ok", f"pyproject pins v{m.group(1)}"))

    priv = cfg["private"]
    if not priv.get("dir"):
        out.append(_line("WARN", "[private] dir not set: plan, tracking, intervention log and references have no home"))
    elif not os.path.isdir(priv["dir"]):
        out.append(_line("FAIL", f"[private] dir {priv['dir']} does not exist"))
    else:
        out.append(_line("ok", f"private folder {priv['dir']}"))
        for k in ("refs", "inbox"):
            if priv.get(k) and not os.path.isdir(priv[k]):
                out.append(_line("WARN", f"[private] {k} {priv[k]} does not exist yet"))
        if os.path.commonpath([os.path.abspath(priv["dir"]), root]) == root:
            out.append(_line("FAIL", "[private] dir is inside the repo: it must stay out of git"))

    app = config.slicer_app(root)
    where = "[slicer] app" if cfg["slicer"].get("app") else "default (Bambu Studio on macOS)"
    if not (os.path.exists(app) or shutil.which(app)):
        out.append(_line("WARN", f"slicer not found at {app} ({where}): `rh plate` cannot slice; set [slicer] app"))
    else:
        out.append(_line("ok", f"slicer {app} ({where})"))

    for mod, extra in (("build123d", "core"), ("manifold3d", "core"), ("skfem", "fea"), ("gmsh", "fea"),
                       ("mujoco", "sim"), ("coacd", "sim")):
        if importlib.util.find_spec(mod) is None:
            out.append(_line("FAIL" if extra == "core" else "WARN",
                             f"{mod} missing ({'reinstall' if extra == 'core' else f'robotics-harness[{extra}]'})"))
    if importlib.util.find_spec("mujoco") and importlib.util.find_spec("skfem"):
        out.append(_line("ok", "FEA and simulation libraries"))

    cad = os.path.join(root, "cad")
    for f in ("__init__.py", "fits.py", "dfm.py", os.path.join("cots", "__init__.py")):
        if not os.path.exists(os.path.join(cad, f)):
            out.append(_line("WARN", f"cad/{f} missing (the project template has it)"))

    same = style_copy(root)
    if same is not None and same >= STYLE_COPY:
        out.append(_line("WARN", f"build-log/STYLE.md is {same:.0%} alike to `rh rules style`: a copy drifts from the "
                                 "version the project pins and still wins over it; delete it, or keep only what "
                                 "differs on purpose"))

    claude = shutil.which("claude")
    if claude:
        try:
            p = subprocess.run([claude, "plugin", "list", "--json"], capture_output=True, text=True, timeout=30)
            try:
                plugins = json.loads(p.stdout)
            except ValueError:
                plugins = []
            mine = [x for x in plugins if str(x.get("id", "")).startswith("robotics-harness@")]
            if mine:
                v = mine[0].get("version", "?")
                if v != __version__:
                    out.append(_line("WARN", f"Claude Code plugin robotics-harness {v}, Python tools {__version__}: "
                                             "agents and tools from different versions (/plugin update, or the pin)"))
                else:
                    out.append(_line("ok", f"Claude Code plugin robotics-harness {v}"))
            else:
                out.append(_line("WARN", "Claude Code plugin not installed: /plugin marketplace add "
                                         "Morante-robotics/robotics-harness, /plugin install robotics-harness@morante-robotics"))
        except (OSError, subprocess.SubprocessError):
            out.append(_line("WARN", "could not ask Claude Code for its plugins"))
    else:
        out.append(_line("WARN", "claude not on PATH: the agents and skills need Claude Code"))

    fails = sum(1 for x in out if x == "FAIL")
    print(f"{'FAIL' if fails else 'PASS'} doctor: {fails} FAIL, {sum(1 for x in out if x == 'WARN')} WARN")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
