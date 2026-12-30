"""Loading a spec and its meshes, the pictures, and the run of every check (`rh verify`)."""
import argparse
import importlib.util
import json
import os
import sys
import time

import numpy as np
import trimesh

from . import settings
from .base import Report, placed
from .motion import check_keep_out, check_motion, check_retention, load_cache, save_cache
from .assembly import check_access, check_assembly, check_operate
from .printing import check_bed_chamfer, check_nozzle, check_openings, check_print
from .features import (
    check_closed, check_features, check_integrity, check_joints, check_keep_in, check_marks, check_min_sections,
    check_minimums, check_scenarios, check_seat_fit, check_seats, check_strength, check_walk,
)


def render(spec, meshes, outdir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    os.makedirs(outdir, exist_ok=True)
    motion = list(getattr(spec, "MOTION", [0]))
    ms = placed(spec, meshes, motion[0])
    tri = {}
    for n, m in ms.items():
        mm = m.to_mesh()
        tri[n] = trimesh.Trimesh(mm.vert_properties[:, :3], mm.tri_verts, process=False)
    # assembly pictures in the house style (`core/figures.py`): correct depth order, outlines, words for directions;
    # the sections use the same colour per part
    import robotics_harness.core.figures as figures
    col = figures.colours(spec)
    figures.exploded(spec, meshes, os.path.join(outdir, "assembly.png"))
    figures.assembly_steps(spec, meshes, os.path.join(outdir, "assembly-steps.png"))
    for i, (o, nrm) in enumerate(getattr(spec, "SECTIONS", [])):
        fig, ax = plt.subplots(figsize=(8, 8))
        nrm = np.asarray(nrm, float) / np.linalg.norm(nrm)
        to2d = trimesh.geometry.plane_transform(origin=o, normal=nrm)
        for n, t in tri.items():
            s = t.section(plane_origin=o, plane_normal=nrm)
            if s is None:
                continue
            s.vertices = s.vertices - np.outer(s.vertices @ nrm - np.dot(o, nrm), nrm)   # snap onto the plane
            p2, _ = s.to_2D(to_2D=to2d)
            for poly in p2.polygons_full:
                xs, ys = poly.exterior.xy
                ax.fill(xs, ys, color=col[n], alpha=0.8, label=n)
                for hole in poly.interiors:
                    hx, hy = hole.xy
                    ax.fill(hx, hy, color="white")
        h, l = ax.get_legend_handles_labels()
        u = dict(zip(l, h))
        ax.legend(u.values(), u.keys(), fontsize=8)
        ax.set_aspect("equal")
        ax.set_title(f"section {i}: point {[round(float(v), 1) for v in o]}, normal {[round(float(v), 2) for v in nrm]}")
        fig.savefig(os.path.join(outdir, f"section-{i}.png"), dpi=110, bbox_inches="tight")
        plt.close(fig)

# ---------------------------------------------------------------- main

def shared(design_dir):
    """The project's shared CAD modules (cad/build.py `shared`)."""
    from robotics_harness.cad import build as B
    return B.shared(design_dir)

def stale(stl):
    """The sources an exported STL is out of date with: its design's build.py (the folder that holds its out/) and the
    project's shared CAD modules. Checks measure the parametric model through its export, so an export older than its
    model would measure a design that no longer exists. With the export's stamp (<name>.sources.json,
    B.export) the contents are compared: a file rewritten unchanged (a checkout, a merge) is not a change. Without
    one, dates."""
    from robotics_harness.cad import build as B
    d = os.path.dirname(os.path.dirname(os.path.abspath(stl)))
    build = os.path.join(d, "build.py")
    if not os.path.exists(build):
        return []
    rec = B.stamped_sources(stl)
    if rec is not None:
        now = B.sources(d)
        return sorted([f for f, h in now.items() if rec.get(f) != h] + [f for f in rec if f not in now])
    t = os.path.getmtime(stl)
    return [os.path.relpath(f, d) for f in [build] + shared(d) if os.path.getmtime(f) > t]

def load_meshes(spec, path):
    """Every part's mesh: the STL its build.py exported (or an in-memory mesh). FAIL, before any check, if an STL is
    missing or older than the model it comes from: rebuild it with build.py."""
    base = os.path.dirname(os.path.abspath(path))
    bad = []
    for name, p in spec.PARTS.items():
        if "mesh" in p:
            continue
        f = os.path.join(base, p["stl"])
        if not os.path.exists(f):
            bad.append(f"{name}: {p['stl']} missing")
        elif stale(f):
            bad.append(f"{name}: {p['stl']} is older than {', '.join(stale(f))}")
    if bad:
        print("FAIL stale or missing STL (run build.py first):\n  " + "\n  ".join(bad))
        sys.exit(1)
    return {name: p["mesh"] if "mesh" in p else trimesh.load(os.path.join(base, p["stl"]), force="mesh")
            for name, p in spec.PARTS.items()}

def load_spec(path):
    path = os.path.abspath(path)
    sys.path.insert(0, os.path.dirname(path))
    s = importlib.util.spec_from_file_location("cad_spec", path)
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod

def main():
    ap = argparse.ArgumentParser(prog="rh verify", description=sys.modules[__package__].__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", help="write the full report here (default: .verify-last.txt next to the spec)")
    ap.add_argument("--full", action="store_true",
                    help="print the full report; by default only a summary is printed (verdict, FAILs, closest gaps)")
    ap.add_argument("--json", metavar="PATH", help="also write the report as data (for `cad/rounds.py`)")
    ap.add_argument("--render", metavar="DIR", help="write assembly.png and section-N.png here")
    ap.add_argument("--quick", action="store_true",
                    help="skip wall thickness, FEA, the walk and the scenarios; retention at the first step only")
    ap.add_argument("--smoke", action="store_true",
                    help="seconds: the rest pose only (first MOTION step, no sweep), no wall thickness, assembly, "
                         "access or print checks; the check after every small fix (always PARTIAL)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1,
                    help="processes for the motion check (default: all cores; 1 to run in one process)")
    ap.add_argument("--only", help="comma-separated parts or GROUPS names from the spec: check only what involves "
                                   "them (while iterating)")
    ap.add_argument("--no-cache", action="store_true",
                    help="ignore and do not write .cad_verify_cache.pkl")
    ap.add_argument("--per-pose", action="store_true",
                    help="no swept envelopes: every pair is computed at every motion step (the old mode)")
    args = ap.parse_args()
    only = set(args.only.split(",")) if args.only else None
    settings.SPEC_PATH, settings.JOBS, settings.SWEEP = os.path.abspath(args.spec), max(1, args.jobs), not args.per_pose
    spec = load_spec(args.spec)
    if args.smoke:
        args.quick = True
        spec.MOTION = list(getattr(spec, "MOTION", [0]))[:1]
        if getattr(spec, "GEAR_MOTION", None) is not None:
            spec.GEAR_MOTION = list(spec.GEAR_MOTION)[:1]
        settings.SWEEP = False
    meshes = load_meshes(spec, args.spec)
    cache_file = None if args.no_cache else load_cache(args.spec, meshes)
    rep = Report()
    groups = getattr(spec, "GROUPS", {})     # {"i7": ["drive-module", "chassis", ...]}: one interface's parts
    if only:
        only = set().union(*({*groups[o]} if o in groups else {o} for o in only))
    if only and only - set(spec.PARTS):
        sys.exit(f"--only: no such parts in the spec: {', '.join(sorted(only - set(spec.PARTS)))}")
    if args.smoke:
        rep.partial = True
        rep.lines.append("PARTIAL CHECK: smoke (rest pose only; no motion sweep, assembly, access or print checks)")
    elif args.quick:                # --quick alone: every part, but retention at the first motion step only
        rep.partial = True
        rep.lines.append("PARTIAL CHECK: quick (no wall thickness, FEA, walk or scenarios; retention at the first "
                         "motion step only)")
    if only:
        rep.partial = True
        rep.lines.append(f"PARTIAL CHECK: only what involves {', '.join(sorted(only))}. Run the full check before "
                         f"returning")
    try:
        run_checks(spec, meshes, rep, args, only)
    finally:
        if cache_file:              # even when a check crashes, keep what was computed
            save_cache(cache_file)
    txt = rep.text()
    full_path = args.out or os.path.join(os.path.dirname(settings.SPEC_PATH), ".verify-last.txt")
    with open(full_path, "w") as f:
        f.write(txt)
    print(txt if args.full else rep.summary(full_path, n_gaps=3 if args.smoke else 5))
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rep.to_dict(), f, indent=1, ensure_ascii=False)
    if args.render:
        render(spec, meshes, args.render)
    sys.exit(1 if rep.fails else 0)

CHILD_SECTIONS = ("retention", "print")       # run in a second process when JOBS > 1 (the other half: assembly, motion...)

def run_checks(spec, meshes, rep, args, only):
    """Every check, in its section order. With JOBS > 1 the CHILD_SECTIONS run in a forked process at the same time
    (each section writes its own report; they are joined in order, so the report is the same as in one process)."""
    smoke = getattr(args, "smoke", False)
    sections = [("integrity", lambda r: check_integrity(spec, meshes, r, args.quick, only)),
                ("motion", lambda r: check_motion(spec, meshes, r, only)),
                ("retention", lambda r: check_retention(spec, meshes, r, args.quick, only)),
                ("assembly", None if smoke else lambda r: check_assembly(spec, meshes, r)),
                ("print", None if smoke else lambda r: check_print(spec, meshes, r)),
                ("keep-out", lambda r: check_keep_out(spec, meshes, r, only)),
                ("access", None if smoke else lambda r: check_access(spec, meshes, r)),
                ("joints", lambda r: (check_joints(spec, meshes, r, only), check_min_sections(spec, meshes, r, only))),
                ("seats", lambda r: check_seats(spec, meshes, r, only)),
                ("keep-in", lambda r: check_keep_in(spec, meshes, r, only)),
                ("marks", lambda r: check_marks(spec, r, only)),
                ("minimums", lambda r: check_minimums(spec, meshes, r, only)),
                ("features", lambda r: check_features(spec, meshes, r, only)),
                ("closed", lambda r: check_closed(spec, meshes, r, only)),
                ("seat-fit", lambda r: check_seat_fit(spec, meshes, r, only)),
                ("openings", lambda r: check_openings(spec, meshes, r, only)),
                ("nozzle", lambda r: check_nozzle(spec, meshes, r, only)),
                ("bed-chamfer", lambda r: check_bed_chamfer(spec, meshes, r, only)),
                ("strength", lambda r: check_strength(spec, meshes, r, only, fea=not args.quick)),
                ("walk", None if args.quick else lambda r: check_walk(spec, meshes, r, only)),
                ("scenarios", None if args.quick else lambda r: check_scenarios(spec, meshes, r, only)),
                ("operate", lambda r: check_operate(spec, meshes, r, only))]
    sections = [(lb, fn) for lb, fn in sections if fn is not None]

    def run(names):
        out = {}
        for lb, fn in sections:
            if lb not in names:
                continue
            r, t0 = Report(), time.perf_counter()
            fn(r)
            out[lb] = (r.lines, r.fails, r.warns)
            print(f"[{lb} {time.perf_counter() - t0:.0f} s]", file=sys.stderr, flush=True)
        return out

    # No fork (Windows): every section in this process, the same report, only slower
    child = ([lb for lb, _ in sections if lb in CHILD_SECTIONS] if settings.JOBS > 1 and not smoke and hasattr(os, "fork")
             else [])
    res, pid, path = {}, None, None
    if child:
        import pickle
        import tempfile
        fd, path = tempfile.mkstemp(suffix=".cad_verify"); os.close(fd)
        pid = os.fork()
        if pid == 0:                                  # the child: its sections, pickled to `path`, then out
            try:
                with open(path, "wb") as f:
                    pickle.dump(run(child), f)
            except BaseException:                     # say why on stderr: the parent only sees an empty file
                import traceback
                traceback.print_exc()
            finally:
                os._exit(0)
    try:
        res.update(run([lb for lb, _ in sections if lb not in child]))
    finally:
        if pid:
            os.waitpid(pid, 0)
            import pickle
            try:
                with open(path, "rb") as f:
                    res.update(pickle.load(f))
            except (OSError, EOFError, pickle.UnpicklingError):
                rep.fail(f"the checks run in a second process ({', '.join(child)}) did not finish: run with --jobs 1")
            os.unlink(path)
    for lb, _ in sections:
        if lb in res and rep is not None:
            lines, fails, warns = res[lb]
            rep.lines += lines; rep.fails += fails; rep.warns += warns
