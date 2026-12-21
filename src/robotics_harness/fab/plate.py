#!/usr/bin/env python3
"""Lay out STL parts on one Bambu Studio plate, slice it, and save a ready-to-print project (.3mf).

Each part is given as  path.stl[@rx,ry,rz][:x,y][xN]: rotated about X, then Y, then Z (degrees) into its print
orientation, dropped onto the bed, and repeated N times. Bambu Studio's CLI then arranges the plate and slices it with
the system presets below, flattened (the CLI does not follow "inherits"), plus the overrides in --set.

With :x,y on every part, nothing is arranged: the corner of each part's bounding box goes to (x, y) mm on the bed.
Use it when the arrange wastes room, e.g. L-shaped parts that nest into each other.

Usage:
    rh plate OUT.3mf part1.stl@90,0,0 part2.stl x2 ... --standard [--set key=value ...]

Needs numpy and trimesh, and Bambu Studio (harness.local.toml [slicer] app).
"""
import argparse
import json
import os
import shutil
import subprocess
import tempfile

import numpy as np
import trimesh

from robotics_harness.core import config  # noqa: E402

# The slicer and its presets come from harness.toml [slicer] (rules/configuration.md); the defaults are Bambu Studio's
# macOS install and must be named for the printer the project uses.
_S = config.get("slicer")
BAMBU = config.slicer_app()
SYSTEM = os.path.expanduser(_S.get("system_presets") or config.SLICER_PRESETS)
MACHINE = _S.get("printer_profile") or "Bambu Lab X1 Carbon 0.4 nozzle"
PROCESS = _S.get("process_profile") or "0.20mm Standard @BBL X1C"
FILAMENT = _S.get("filament_profile") or "Bambu PLA Basic @BBL X1C"
# The standard settings every plate uses (--standard): the measured fits in cad/fits.py hold for these.
# Build-plate-only keeps support out of holes and bores; tree supports come off cleaner.
STANDARD = ["enable_support=1", "support_type=tree(auto)", "support_on_build_plate_only=1",
            f"curr_bed_type={_S.get('bed_type') or 'Textured PEI Plate'}"]


def flat(kind, name):
    """System preset with its whole 'inherits' chain merged in (child wins)."""
    d = json.load(open(os.path.join(SYSTEM, kind, f"{name}.json")))
    parent = d.pop("inherits", None)
    base = flat(kind, parent) if parent else {}
    base.update(d)
    return base


def parse(spec):
    reps = 1
    if "x" in spec.rsplit(".stl", 1)[-1]:
        spec, n = spec.rsplit("x", 1)
        reps = int(n)
    spec, _, at = spec.partition(":")
    path, _, rot = spec.partition("@")
    angles = [float(a) for a in rot.split(",")] if rot else [0, 0, 0]
    pos = [float(v) for v in at.split(",")] if at else None
    return path, angles, reps, pos


def orient(path, angles, out, pos=None):
    m = trimesh.load(path)
    for ax, a in zip(np.eye(3), angles):
        if a:
            m.apply_transform(trimesh.transformations.rotation_matrix(np.radians(a), ax))
    m.apply_translation(-m.bounds[0])                    # corner on the origin, bottom on the bed
    if pos:
        m.apply_translation([pos[0], pos[1], 0])
    m.export(out)
    return m.extents


def run_slicer(cmd, cwd, limit=None):
    """The slicer's command line, stopped after [slicer] timeout_s: a hung slicer is reported, never waited out."""
    limit = float(limit or _S.get("timeout_s") or 1800)
    try:
        return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=limit)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"Bambu Studio did not finish in {limit:.0f} s ([slicer] timeout_s): stopped. A hung slicer "
                         "(a dialog, a missing preset) is the usual cause: run its command by hand once")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out")
    ap.add_argument("parts", nargs="+")
    ap.add_argument("--set", nargs="*", default=[], help="process overrides, key=value")
    ap.add_argument("--standard", action="store_true", help="add the standard settings first (STANDARD); --set "
                                                             "values given too override them")
    a = ap.parse_args()
    if a.standard:
        a.set = STANDARD + a.set

    tmp = tempfile.mkdtemp()
    stls, placed = [], []
    for k, spec in enumerate(a.parts):
        path, angles, reps, pos = parse(spec)
        placed.append(pos is not None)
        name = os.path.splitext(os.path.basename(path))[0]
        dst = os.path.join(tmp, f"{name}-{k}.stl" if pos else f"{name}.stl")
        ext = orient(path, angles, dst, pos)
        print(f"{name:20s} × {reps}  {ext[0]:6.1f} × {ext[1]:6.1f} × {ext[2]:6.1f} mm" + (f"  at {pos}" if pos else ""))
        stls += [dst] * reps
    if any(placed) and not all(placed):
        raise SystemExit("give :x,y to every part or to none")

    machine, process, filament = flat("machine", MACHINE), flat("process", PROCESS), flat("filament", FILAMENT)
    for kv in a.set:
        k, v = kv.split("=", 1)
        process[k] = v
    for d, n in ((machine, MACHINE), (process, PROCESS), (filament, FILAMENT)):
        d["name"], d["from"] = n, "system"
    files = []
    for kind, d in (("machine", machine), ("process", process), ("filament", filament)):
        f = os.path.join(tmp, f"{kind}.json")
        json.dump(d, open(f, "w"), indent=1)
        files.append(f)

    out = os.path.abspath(a.out)
    cmd = [BAMBU, "--arrange", "0" if all(placed) else "1", "--orient", "0", "--load-settings", f"{files[0]};{files[1]}",
           "--load-filaments", files[2], "--slice", "1", "--export-3mf", out, *stls]
    r = run_slicer(cmd, tmp)
    if r.returncode or not os.path.exists(out):
        print(r.stdout[-3000:], r.stderr[-3000:])
        raise SystemExit(f"Bambu Studio failed ({r.returncode})")
    shutil.rmtree(tmp)
    mark_changed(out, [kv.split("=", 1)[0] for kv in a.set])
    print("wrote", out)


def mark_changed(path, keys):
    """List the overridden keys in the project's 'different_settings_to_system', as the GUI does when it saves:
    without it, the GUI opens the project with the plain system process and drops the overrides."""
    import zipfile
    name = "Metadata/project_settings.config"
    with zipfile.ZipFile(path) as z:
        items = {i: z.read(i) for i in z.namelist()}
    cfg = json.loads(items[name])
    diff = cfg.get("different_settings_to_system") or ["", "", ""]
    diff[0] = ";".join(sorted(set(filter(None, diff[0].split(";") + keys))))
    cfg["different_settings_to_system"] = diff
    items[name] = json.dumps(cfg, indent=4).encode()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for i, data in items.items():
            z.writestr(i, data)


if __name__ == "__main__":
    main()
