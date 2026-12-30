"""Every check of a 3D-printed mechanism before it is printed.

A design is described by a spec: a Python file next to it that says which parts exist, where each one is at every step
of the motion, and what is allowed. Only PARTS and poses() are required; every other field turns its check on.

    uv run rh rules checks                      # the checks by family, every spec field, the runs, the gotchas
    uv run rh rules checks --section "held"     # one family: its checks and the form of their fields

Runs:
    rh verify path/to/verify.py --smoke --only a,b         # seconds, after every small fix (PARTIAL)
    rh verify path/to/verify.py --quick --only a,b         # a moving part changed (PARTIAL)
    rh verify path/to/verify.py --out verify-result.txt --render images/verify      # full: once, at the end

Prints the verdict, every FAIL, a count per check and the closest gaps; the full report goes to --out, or to
.verify-last.txt next to the spec (grep it for one part). Exit code 0 when every check passes, 1 otherwise.
"""
# ruff: noqa: E402, F401      (this file only sets one variable before numpy loads, and gathers the package's names)
import os

# macOS Accelerate runs BLAS on GCD threads, which do not survive os.fork(): the forked child (the `child` checks)
# dies with SIGSEGV in dispatch_apply on its first matrix product. Single-threaded BLAS keeps GCD out; set
# before numpy loads.
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")

from manifold3d import Manifold, Mesh

from . import settings
from .base import (
    COARSE,
    EPS_VOL,
    Report,
    TOOLS,
    _BASE,
    base_manifold,
    box_span,
    boxes_near,
    coarse_pair,
    directions,
    in_box,
    in_teeth,
    involves,
    mbox,
    mesh_hash,
    move,
    name_dir,
    overlap,
    pair_key,
    placed,
    poses_at,
    rel_key,
    rod,
    rot,
    static_parts,
    steps,
    to_manifold,
    tool,
    wall_exceptions,
    wall_thickness,
)
from .motion import (
    DISK,
    HASH,
    NEW,
    _ENV,
    _W,
    _worker_init,
    _worker_scan,
    check_keep_out,
    check_motion,
    check_retention,
    close_at,
    envelope,
    load_cache,
    pair_wanted,
    pose_key,
    save_cache,
    scan_pairs,
    scan_pairs_parallel,
    scan_radius,
    sweep_pairs,
)
from .assembly import (
    access_step,
    before_step,
    check_access,
    check_assembly,
    check_operate,
    gear_partners,
    move_words,
    path_poses,
    step_label,
    sweep_path,
    sweep_poses,
    tool_hits,
    worked_by_hand,
)
from .printing import (
    BED_CHAMFER_SHARE,
    BED_CHAMFER_SIZE,
    BED_CHAMFER_TOL,
    BED_CHAMFER_Z,
    _section_poly,
    _sphere_dirs,
    bed_inset,
    check_bed_chamfer,
    check_nozzle,
    check_openings,
    check_print,
    upright_slender,
)
from .features import (
    _mark_mesh,
    check_closed,
    check_features,
    check_integrity,
    check_joints,
    check_keep_in,
    check_marks,
    check_min_sections,
    check_minimums,
    check_scenarios,
    check_seat_fit,
    check_seats,
    check_strength,
    check_walk,
    gear_reading,
    gear_teeth,
    signed_distance,
)
from .run import (
    check_function,
    load_meshes,
    load_spec,
    main,
    render,
    run_checks,
    shared,
    stale,
)

