"""The project's profile: `harness.toml` at the project root, and over it `harness.local.toml` (not committed).

Everything that belongs to one person, one machine or one printer lives here, never in the harness code or its agents:
who owns the project and in which language they are spoken to, the printer and slicer, the material's assumed
strength, the private folder outside the repo, and what the computer can run at once. `rules/configuration.md` is the
reference; `rh new-project` writes a filled-in copy. What belongs to one computer (LOCAL: paths, the private folder,
the slicer's install, the harness clone, compute limits) goes in harness.local.toml, which git ignores, so no local
path reaches the public repo.

    from robotics_harness.core import config
    root = config.project_root()          # the folder holding harness.toml (or the git root, or the cwd)
    cfg = config.load()                   # harness.local.toml over harness.toml over DEFAULTS
    config.get("printer", "bed")          # [220.0, 220.0, 250.0] unless harness.toml says otherwise
"""
import copy
import os
import subprocess
import tomllib

FILE = "harness.toml"
LOCAL_FILE = "harness.local.toml"
# Keys that belong to one computer: harness.local.toml only (section: its keys, or None for every key)
LOCAL = {"private": None, "harness": None, "compute": None, "slicer": ("app", "system_presets")}

DEFAULTS = {
    "project": {
        "name": "",
        "repo": "",
        "branch": "main",             # the repo's default branch: the kit's links to hardware.md
        "robot": "robot",             # the whole robot's design: cad/<robot>/ and its plates print/<robot>/
    },
    "owner": {
        "name": "the owner",          # how agents and documents name the person who decides
        "when_torn": "the fewest changes, prints and tests that still do the job",
    },
    "product": {                      # the product brief, from the owner's interview (skill new-project): what the
        "goal": "",                   # coordinator decides by instead of asking. Empty keys are a gap: `rh doctor`
        "scale": "",                  # WARNs, and a plan question must name the key it fills (`brief_gap`)
        "budget": "",
        "buy_from": "",
        "likeness": "the silhouette seen from a normal viewing angle",
        "hidden_faces_free": True,    # the underside and the inside are free for engineering: no look question
        "visible_hardware": "",
        "max_play": "",
        "max_plate_hours": 0,         # 0: no limit
        "tools": "",
        "service": "",
        "ask_about": [],              # topics the owner wants to be asked about besides the four kinds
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
        "timeout_s": 1800,            # a slice that takes longer is stopped and reported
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
        "budget_s": 0,                # 0: off; seconds: a build stage past it stops, named (core/timebudget.py)
    },
}


# Where Bambu Studio lives when [slicer] does not say (its macOS install)
SLICER_APP = "/Applications/BambuStudio.app/Contents/MacOS/BambuStudio"
SLICER_PRESETS = "~/Library/Application Support/BambuStudio/system/BBL"


# The brief's keys the interview must fill: an empty one is a gap (`rh doctor` WARNs; a plan question names it)
BRIEF_KEYS = ("goal", "scale", "budget", "buy_from", "likeness", "visible_hardware", "max_play", "tools", "service")


def brief_gaps(cfg=None):
    """The [product] keys still empty: what the owner has not told the harness yet."""
    p = (cfg or load()).get("product", {})
    return [k for k in BRIEF_KEYS if not str(p.get(k, "")).strip()]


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
    for p in (path, os.path.join(root, LOCAL_FILE)):
        if os.path.exists(p):
            with open(p, "rb") as f:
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


# Keys a harness version read and this one does not: `rh doctor` says to remove them
OBSOLETE = {
    ("owner", "chat_language"): "the session talks to the owner in the language they write in",
    ("owner", "docs_language"): "the repo, kits and the manual are in English",
}


def obsolete_keys(root=None):
    """[section] key entries of harness.toml this version no longer reads, with why."""
    path = os.path.join(root or project_root(), FILE)
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        data = tomllib.load(f)
    return [(f"[{s}] {k}", why) for (s, k), why in OBSOLETE.items() if k in (data.get(s) or {})]


def committed_local_keys(root=None):
    """LOCAL keys with a value in the committed harness.toml: a local path on its way to the public repo."""
    path = os.path.join(root or project_root(), FILE)
    if not os.path.exists(path):
        return []
    with open(path, "rb") as f:
        data = tomllib.load(f)
    out = []
    for sec, keys in LOCAL.items():
        for k, v in (data.get(sec) or {}).items():
            if (keys is None or k in keys) and v not in ("", None):
                out.append(f"[{sec}] {k}")
    return out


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
