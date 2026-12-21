"""Design for manufacture: what this project's printer prints (harness.toml [printer] and [material]), one home per
rule.

Printable minimums per feature type, measured on the calibration plate (`uv run rh rules cad`); the numbers that live in
fits.py are imported from it, not repeated.

    from cad import dfm
    part = dfm.bed_chamfer(part, bed_normal=(-1, 0, 0))     # the face printed on the bed is the part's -x face

The bed chamfer: the first layer's flare («elephant's foot») jams gears and journals that sit on the bed; `rh verify`
check 19 «bed chamfer» fails a GEARS part (or one listed in a spec's BED_CHAMFER) whose bed outline is not inset by it.
"""
import numpy as np

from cad import fits as F
from cad.cots import m3

# ---------------- printable minimums (calibration plate) -------------------------------------------------------
MODULE_MIN = F.MODULE_MIN       # gear module that meshes and turns
WALL_MIN = F.WALL_MIN           # wall or plate that takes load
JOURNAL_D_MIN = 4.0             # printed journal turning in a printed bore
JOURNAL_FIT = F.TURN            # its bore: fits.bore(JOURNAL_D_MIN, TURN)
SCREW_D_MIN = m3.D              # M3
SCREW_FIT = F.STEEL             # its clearance hole: m3.HOLE_D
MARK_MIN = 3.0                  # engraved number height
MINIMUMS = {"module": (MODULE_MIN, "assumed", "calibration plate: gear pair at module 1"),
            "wall": (WALL_MIN, "assumed", "calibration plate: loaded wall"),
            "journal": (JOURNAL_D_MIN, "assumed", "calibration plate: journal in a bore with TURN"),
            "screw": (SCREW_D_MIN, "assumed", "calibration plate: M3 with STEEL"),
            "mark": (MARK_MIN, "assumed", "calibration plate: engraved digits")}

# ---------------- the bed ---------------------------------------------------------------------------------------
FIRST_LAYER = F.FIRST_LAYER     # 0.2: first layers come out wider (assumed, fits.py)
BED_CHAMFER = 0.4               # chamfer on the bed face's edges against that flare: two layers, under the 45 deg
                                # overhang limit

# ---------------- support and orientation -----------------------------------------------------------------------
SUPPORT_MAX = 0.30              # most support a part may need, a fraction of its own weight (print-plater: 10 % the target, 30 % at most)
ORIENT_RULE = ("Lay each part on its largest flat face that leaves (1) every turning bore and journal axis vertical "
               "(round, not a layer-stepped oval), (2) the loaded direction across the layers, not along them (pegs, "
               "posts and snap arms lie down), (3) no support inside a pocket, bore or under a bridge nobody can reach, "
               "(4) support under SUPPORT_MAX of the part's weight, and chamfer its bed face's edges BED_CHAMFER "
               "(bed_chamfer) where a fit, a gear or a journal meets the bed.")


def bed_normal(orient):
    """The part-frame outward normal of the face that a PRINT_ORIENT 4x4 lays on the bed (world -z taken back)."""
    R = np.asarray(orient, float)[:3, :3]
    return tuple(float(v) for v in R.T @ np.array([0.0, 0.0, -1.0]))


def bed_chamfer(shape, bed_normal=(0, 0, -1), size=BED_CHAMFER, tol=1e-3):
    """Chamfer `size` (45 deg) every edge of the planar face(s) that lie on the bed: the faces whose outward normal is
    bed_normal (the part's frame) and that lie at the part's extreme along it. Holes in those faces are chamfered too
    (the flare closes them as well). Returns the new solid; raises if no face lies on the bed."""
    from build123d import GeomType
    n = np.asarray(bed_normal, float)
    n = n / np.linalg.norm(n)
    pts, _ = shape.tessellate(0.05)                     # the part's extreme along n (a curved face can reach past every vertex)
    reach = max(float(np.dot(n, (p.X, p.Y, p.Z))) for p in pts)
    faces = []
    for f in shape.faces():
        if f.geom_type != GeomType.PLANE:
            continue
        fn = np.asarray(tuple(f.normal_at()), float)
        if np.dot(fn, n) > 1 - 1e-6 and float(np.dot(n, tuple(f.center()))) > reach - tol:
            faces.append(f)
    if not faces:
        raise ValueError(f"bed_chamfer: no planar face on the bed along {tuple(n)}")
    edges = [e for f in faces for e in f.edges()]
    return shape.chamfer(size, None, edges)
