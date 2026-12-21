"""build123d helpers every design's build.py uses: placement, simple solids, index marks, and the export of each part
as STEP and STL with its size, within [compute] budget_s when one is set.

    from robotics_harness.cad import build as B
    PARTS = {"frame": frame, "block": block}
    def main():
        args = B.part_args(__doc__, PARTS)      # --part NAME (repeatable), --fine, and the time-budget watchdog
        for name in args.part or PARTS:
            B.export(name, PARTS[name](), OUT, fine=args.fine)

build123d is imported inside the helpers that use it (a check that never builds does not pay its import).
"""
import os

import numpy as np

# --- index marks -------------------------------------------------------------------------------------------------
MARK_D, MARK_DEPTH = 1.2, 0.5      # index dots: Ø and depth (cad-rules §3.8: sunk marks >= 0.4 deep)


# --- build123d helpers -------------------------------------------------------------------------------------------
def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def bar(a, b, w, h, wdir):
    """Box from point a to b (local coordinates), w across along wdir, h in the remaining direction."""
    from build123d import Box, Plane
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = unit(b - a)
    wd = unit(np.asarray(wdir, float) - np.dot(wdir, d) * d)
    hd = np.cross(d, wd)
    pl = Plane(origin=tuple((a + b) / 2), x_dir=tuple(d), z_dir=tuple(hd))
    return pl.location * Box(np.linalg.norm(b - a), w, h)


def cyl(c, axis, r, length):
    """Cylinder centred on c along axis."""
    from build123d import Cylinder, Plane
    ax = unit(axis)
    x = unit(np.cross(ax, [0, 0, 1]) if abs(ax[2]) < 0.9 else np.cross(ax, [1, 0, 0]))
    return Plane(origin=tuple(np.asarray(c, float)), x_dir=tuple(x), z_dir=tuple(ax)).location * Cylinder(r, length)


def hexagon(af, h, corner_dir):
    """Hexagonal prism (nut pocket) across flats af, height h (z from 0), with a corner pointing along corner_dir (2D)."""
    from build123d import Polygon, extrude
    a0 = np.arctan2(corner_dir[1], corner_dir[0])
    r = af / np.sqrt(3)
    pts = [(r * np.cos(a0 + j * np.pi / 3), r * np.sin(a0 + j * np.pi / 3)) for j in range(6)]
    return extrude(Polygon(*pts, align=None), amount=h)


def dice(n, pitch=1.3):
    """Dot positions (u, v) of a dice face showing n (1-4)."""
    c = {1: [(0, 0)], 2: [(-1, -1), (1, 1)], 3: [(-1, -1), (0, 0), (1, 1)], 4: [(-1, -1), (-1, 1), (1, -1), (1, 1)]}
    return [(pitch * u, pitch * v) for u, v in c[n]]


def marks(n, x, yc, zc, sx=1):
    """Index dots (dice face n) sunk into a face at x whose outward normal is sx·X, centred on (yc, zc)."""
    from build123d import Pos, Sphere
    out = None
    for u, v in dice(n):
        s = Pos(x, yc + u, zc + v) * Sphere(MARK_D / 2 + 0.1)
        s = s.translate((sx * (MARK_D / 2 + 0.1 - MARK_DEPTH), 0, 0))
        out = s if out is None else out + s
    return out


# --- placement ----------------------------------------------------------------------------------------------------
def place(shape, R, t):
    """Shape moved by rotation matrix R (right-handed) and translation t."""
    from build123d import Plane
    pl = Plane(origin=tuple(t), x_dir=tuple(R[:, 0]), z_dir=tuple(R[:, 2]))
    return pl.location * shape


def rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def rot_z(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def mirror_x(shape, cx=0.0):
    """Mirror about the plane x = cx (left and right as one model and a mirror)."""
    from build123d import Plane, mirror
    return mirror(shape, Plane(origin=(cx, 0, 0), z_dir=(1, 0, 0)))


# --- output -------------------------------------------------------------------------------------------------------
def watertight(stl):
    """OpenCascade leaves an occasional hairline gap where a sphere meets a box; close it so the STL is a solid."""
    import trimesh
    m = trimesh.load(stl)
    if m.is_volume:
        return
    m.merge_vertices(digits_vertex=3)
    m.update_faces(m.nondegenerate_faces())
    trimesh.repair.fill_holes(m)
    m.fix_normals()
    if not m.is_volume:
        raise RuntimeError(f"{stl}: could not make it watertight")
    m.export(stl)


# STL resolution: coarse while iterating (a third of the triangles, enough for every check), fine for the STL that is
# printed. The fine export is chosen with `build.py --fine` or CAD_FINE=1; the plater only takes fine STLs.
FINE = os.environ.get("CAD_FINE") == "1"
STL_TOL = {True: (0.02, 0.15), False: (0.05, 0.3)}


# --- what an export was made from --------------------------------------------------------------------------------
# Next to each STL, export() writes <name>.sources.json: the sha256 of the STL and of the files it was built from (the
# design's build.py and the project's shared CAD modules). verify.stale() compares contents through it, so a checkout,
# a merge or a copy that rewrites a file without changing it does not make every STL stale.
def shared(design_dir):
    """The project's shared CAD modules a design's build.py may import: cad/*.py (fits, dfm, a motion module…) and
    cad/cots/*.py, cad/ being the design folder's parent (the same files `rh fresh` hashes)."""
    import glob
    cad = os.path.dirname(os.path.abspath(design_dir))
    return sorted(glob.glob(os.path.join(cad, "*.py")) + glob.glob(os.path.join(cad, "cots", "*.py")))


def _sha(path):
    import hashlib
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def sources(design_dir):
    """{path relative to the design folder: sha256} of its build.py and the shared modules, as they stand now."""
    d = os.path.abspath(design_dir)
    build = os.path.join(d, "build.py")
    files = ([build] if os.path.exists(build) else []) + shared(d)
    return {os.path.relpath(f, d): _sha(f) for f in files}


def stamp_path(stl):
    return os.path.splitext(stl)[0] + ".sources.json"


def stamp(stl):
    """Record what the STL (in <design>/out/) was made from."""
    import json
    d = os.path.dirname(os.path.dirname(os.path.abspath(stl)))
    with open(stamp_path(stl), "w") as f:
        json.dump({"stl": _sha(stl), "sources": sources(d)}, f, indent=1, sort_keys=True)


def stamped_sources(stl):
    """The sources recorded for this very STL, or None (no stamp, or the stamp belongs to another STL file)."""
    import json
    try:
        with open(stamp_path(stl)) as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return None
    return rec.get("sources") if rec.get("stl") == _sha(stl) else None


def export(name, p, out, fine=None):
    """STEP (Onshape) and STL (printing) of part p into folder out, and its size."""
    from build123d import export_step, export_stl
    fine = FINE if fine is None else fine
    os.makedirs(out, exist_ok=True)
    export_step(p, os.path.join(out, f"{name}.step"))
    stl = os.path.join(out, f"{name}.stl")
    tol, ang = STL_TOL[fine]
    export_stl(p, stl, tolerance=tol, angular_tolerance=ang)
    watertight(stl)
    stamp(stl)
    bb = p.bounding_box()
    print(f"{name:22s} {bb.size.X:6.1f} × {bb.size.Y:6.1f} × {bb.size.Z:6.1f} mm  volume {p.volume / 1000:5.2f} cm³  {'fine' if fine else 'coarse'}")


def build_parts(parts, names, out):
    """Build and export the named parts: parts maps a name to a function that builds it."""
    for name in names:
        export(name, parts[name](), out)


def part_args(doc, parts, extra=None):
    """Command line of every build.py: --part <name> (repeatable) rebuilds only those parts."""
    import argparse
    ap = argparse.ArgumentParser(description=doc, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--part", action="append", choices=sorted(parts), help="build only this part (repeatable)")
    ap.add_argument("--fine", action="store_true", help="fine STL (the one that is printed); default coarse")
    if extra:
        extra(ap)
    args = ap.parse_args()
    global FINE
    from robotics_harness.core import timebudget
    timebudget.start()
    FINE = FINE or args.fine
    return args
