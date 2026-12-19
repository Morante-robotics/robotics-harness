"""The project's profile: `harness.toml` at the project root.

Everything that belongs to one person, one machine or one printer lives here, never in the harness code or its agents:
who owns the project and in which language they are spoken to, the printer and slicer, the material's assumed
strength, the private folder outside the repo, and what the computer can run at once. `docs/configuration.md` is the
reference; `rh new-project` writes a filled-in copy.

    from robotics_harness.core import config
    root = config.project_root()          # the folder holding harness.toml (or the git root, or the cwd)
    cfg = config.load()                   # harness.toml merged over DEFAULTS
    config.get("printer", "bed")          # [220.0, 220.0, 250.0] unless harness.toml says otherwise
"""
import copy
import os
import subprocess
import tomllib

FILE = "harness.toml"

DEFAULTS = {
    "project": {
        "name": "",
        "repo": "",
        "robot": "robot",             # the whole robot's design: cad/<robot>/ and its plates print/<robot>/
    },
    "owner": {
        "name": "the owner",          # how agents and documents name the person who decides
        "chat_language": "en",        # the language the main session talks to the owner in
        "docs_language": "en",        # the public repo's language (build log, READMEs, the kits and manual in kits/)
        "kit_language": "en",         # the owner's own copy of a kit, in the private folder, when it differs
        "when_torn": "the fewest changes, prints and tests that still do the job",
    },
    "printer": {
        "model": "generic FDM printer",
        "bed": [220.0, 220.0, 250.0],  # mm, x y z
        "nozzle": 0.4,
        "layer": 0.2,
    },
    "slicer": {                       # `rh plate` drives Bambu Studio's command line (the only slicer today)
        "app": "",                    # its executable; empty: SLICER_APP (the macOS install)
        "system_presets": "",         # its system preset folder; empty: SLICER_PRESETS
        "printer_profile": "",        # empty: the presets in fab/plate.py (Bambu Lab X1 Carbon, PLA)
        "process_profile": "",
        "filament_profile": "",
        "bed_type": "",               # empty: Textured PEI Plate
    },
    "material": {
        "name": "PLA",
        "strength_mpa": 39.0,         # along the layers; across them half (assumed until a coupon measures it)
        "density": 1.24,
    },
    "private": {
        "dir": "",                    # outside the repo: plan, tracking sheet, intervention log, reference images
        "refs": "",                   # reference images for the looks judge (default: <dir>/references)
        "inbox": "",                  # photos and videos from the bench, waiting to be documented
    },
    "harness": {
        "clone": "",                  # a local clone of robotics-harness, where harness-lesson puts lessons
    },
    "compute": {
        "threads": 4,
        "heavy_jobs": 1,              # builds and full checks at once
        "budget_s": 60,               # a build or check over this is a bug (core/timebudget.py)
    },
}


# Where Bambu Studio lives when [slicer] does not say (its macOS install)
SLICER_APP = "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"
SLICER_PRESETS = "~/Library/Application Support/BambuStudio/system/BBL"


def slicer_app(root=None):
    """The slicer executable `rh plate` runs: [slicer] app, else SLICER_APP."""
    return get("slicer", "app", "", root) or SLICER_APP


def project_root(start=None):
    """The nearest folder at or above `start` (default: the cwd) holding harness.toml; else the git root; else the
    cwd."""
    d = os.path.abspath(start or os.getcwd())
    probe = d
    while True:
        if os.path.exists(os.path.join(probe, FILE)):
            return probe
        up = os.path.dirname(probe)
        if up == probe:
            break
        probe = up
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=d, capture_output=True, text=True,
                             timeout=5)
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        pass
    return d


def _merge(base, over):
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


_CACHE = {}


def load(root=None):
    """harness.toml merged over DEFAULTS, with `private` paths expanded (~ and relative to the project root)."""
    root = root or project_root()
    if root in _CACHE:
        return _CACHE[root]
    cfg = copy.deepcopy(DEFAULTS)
    path = os.path.join(root, FILE)
    if os.path.exists(path):
        with open(path, "rb") as f:
            _merge(cfg, tomllib.load(f))
    p = cfg["private"]
    for k in ("dir", "refs", "inbox"):
        if p.get(k):
            p[k] = os.path.normpath(os.path.join(root, os.path.expanduser(p[k])))
    if p.get("dir") and not p.get("refs"):
        p["refs"] = os.path.join(p["dir"], "references")
    if p.get("dir") and not p.get("inbox"):
        p["inbox"] = os.path.join(p["dir"], "inbox")
    cfg["_root"] = root
    cfg["_file"] = path if os.path.exists(path) else None
    _CACHE[root] = cfg
    return cfg


def get(section, key=None, default=None, root=None):
    s = load(root).get(section, {})
    if key is None:
        return s
    return s.get(key, default)


def refs_dir(root=None):
    """The private reference folder: $CAD_REFS wins (a one-off run), then [private].refs."""
    return os.environ.get("CAD_REFS") or get("private", "refs", "", root)


def inbox_dir(root=None):
    return os.environ.get("HARNESS_INBOX") or get("private", "inbox", "", root)
