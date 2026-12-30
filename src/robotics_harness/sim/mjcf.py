"""MJCF (MuJoCo) model of a crank walker from its cad_verify spec (the WALK block).

    rh mjcf cad/robot/verify.py [--out cad/robot/out/mjcf]
    rh mjcf cad/robot/verify.py --publish sim/mujoco     # the shared model, locally

Writes robot.xml (and nothing else: the collision hulls are inline) and prints the masses. Parts are coloured by
PRINT_COLOUR (bought parts grey). --publish writes the model
that is shared (sim/mujoco/robot.xml): the same physics, the real parts shown (meshes/<part>.stl) and the
collision hulls hidden (group 3) and masses.json. A project's CI can make it on every push and publish it
as a release; it is not kept in git. The mechanism comes from
the spec's WALK dict (the project's verify.py builds it from its own layout and drive modules):

  chassis   every part that never moves (base, body, spine, motor, cells, screws ...): one body on a free joint
  cranks    {part: {"centre": (y, z), "axis": [-1, 0, 0]}}: a hinge each, qpos 0 = crank pose 0, + = walking turn
  gears     {part: {"centre": (y, z), "ratio": r, "with": [parts]}}: a hinge each, tied to the first crank by
            r (the real tooth counts), so the whole train is one degree of freedom
  legs      {part: {"pivot": P, "pin": A0, "crank": part, "pose0": 4x4}}: a crank-pin leg:
            a gimbal at the pivot P (yaw about z, pitch about the level sideways axis), a slide along the leg, and its
            pin point held on the crank pin (MuJoCo «connect»): the leg's line always passes through P and A
  motor     {"part": "pinion", "stall": N mm, "free_rpm": rpm, "rotor": kg m², "gearbox": N}: a geared DC motor as its
            torque-speed line, torque = stall * (1 - speed / free speed), on the pinion's joint; "volt" (optional):
            its supply voltage, for `rh viewer`'s slider
  mass      {part: (grams, source)} for bought parts (cad/cots/, their makers' datasheets); screws are their volume x
            steel density (cots/m3.py DENSITY)
  sliced    the sliced plates (e.g. print/robot/*.3mf): each printed part weighs its volume x the density the slicer gives
            it (grams of walls and infill over the volume sliced; print_report.object_masses)
  measured  optional, after the robot is built (rules/simulation.md «Calibrating»): {key: (value, source)},
            each read on the real robot. Inputs: "mass_g" (the robot weighed: every part's computed mass is scaled
            so the total is this), "friction" (foot on the table). Observations `sim/walk.py` compares with the
            simulation: "speed_mm_s", "stride_mm_per_turn"

Collision: each part's convex hull, or its CoACD decomposition where one hull is too coarse (hull volume over
HULL_RATIO x the part's); decompositions are cached in <out>/hulls by the mesh's hash. In the walking simulation only
the floor collides with the robot (the joints hold the mechanism); `sim/walk.py` turns part-part contacts on to look
for touching parts in motion.

Units in the file are SI (m, kg, s); the robot frame (mm, z up, forward = -Y) scaled by 1e-3. Every number that is
not measured on the real robot is marked «estimated» in the masses table and the report (`sim/walk.py`); a
WALK["measured"] value replaces its estimate and carries its own source.
"""
import hashlib
import os

import numpy as np
import trimesh

from robotics_harness.core import config  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = config.project_root()
from robotics_harness.cad.strength import Value  # noqa: E402

_MAT = config.get("material")
RHO_PLA = Value(float(_MAT.get("density", 1.24)) * 1e-3, "datasheet",
                f"g/mm³, {_MAT.get('name', 'PLA')} solid density (harness.toml [material] density); solid: the "
                "slicer's infill makes the printed part lighter, so this is an upper bound")
MU_TABLE = Value(0.35, "assumed", "PLA foot on a wooden or laminate table, dry (literature 0.3-0.5); not measured")
HULL_RATIO = 1.3          # one hull is enough while its volume is at most this x the part's
# MuJoCo's native convex collision (3.10) at times gives a mesh contact its normal the wrong way round: the force then pulls the
# two parts into each other. The older one (libccd) gave the direction that separates them
CCD = '<flag nativeccd="disable"/>'
SMALL = 300.0             # mm³: parts under this volume always get one hull (screws, LEDs, the shaft)
COACD = dict(threshold=0.1, max_convex_hull=16, preprocess_resolution=30, mcts_iterations=60, mcts_nodes=12,
             mcts_max_depth=2, resolution=500)      # ~4 s a leg, ~30 s the body on the Mac (2026-12-18)
MEASURED_INPUTS = ("mass_g", "friction")                  # WALK["measured"] keys that change the model
MEASURED_OBSERVED = ("speed_mm_s", "stride_mm_per_turn")   # keys compared with the simulation (sim/walk.py)
AIR_MM = 50.0             # a scenario «in the air» holds the chassis this high: no foot reaches the table
TINY = 1e-5               # kg: the gimbal's two massless links (MuJoCo needs a mass on a moving body)
MM = 1e-3


# Finer decompositions, tried in order where a behaviour scenario needs the contact closer than COACD gives it
# (sim/scenarios.py: the hull's error near a contact over half the allowed play)
REFINE = (dict(COACD, threshold=0.05, max_convex_hull=32), dict(COACD, threshold=0.025, max_convex_hull=64))


def mesh_key(m, params=None):
    h = hashlib.sha1(np.ascontiguousarray(m.vertices, np.float64).tobytes())
    h.update(np.ascontiguousarray(m.faces, np.int64).tobytes())
    h.update(repr(sorted((params or COACD).items())).encode())
    return h.hexdigest()[:16]


def tidy(mesh, tol=1e-3):
    """The mesh with what a cut leaves merged away, nothing moved over `tol` mm: triangles with no height (CoACD aborts the
    whole process on one) and crumbs with no volume (they have no hull). None if nothing solid is left."""
    from manifold3d import Error, Manifold, Mesh
    m = Manifold(Mesh(np.asarray(mesh.vertices, np.float32), np.asarray(mesh.faces, np.uint32)))
    if m.status() != Error.NoError:        # not a closed solid: as it came
        return mesh
    m = m.simplify(tol)
    if m.is_empty():
        return None
    out = m.to_mesh()
    return trimesh.Trimesh(out.vert_properties[:, :3].astype(float), out.tri_verts, process=False)


def hulls(name, mesh, cache=None, params=None):
    """Convex pieces [(V, F)] of a part (mm, its own frame): one hull, or CoACD where one is too coarse. params: a
    finer CoACD setting (REFINE), which always decomposes. A mesh of separate bodies (a test's boxes, a cut patch) is
    split first, each body decomposed on its own."""
    bodies = mesh.split(only_watertight=False) if mesh.body_count > 1 else [mesh]
    if len(bodies) > 1:
        out = []
        for k, b in enumerate(bodies):
            out += hulls(f"{name}.{k}", b, cache, params)
        return out
    h = mesh.convex_hull
    vol = abs(mesh.volume) if mesh.is_volume else h.volume
    if params is None and (vol < SMALL or h.volume <= HULL_RATIO * vol):
        return [(np.asarray(h.vertices), np.asarray(h.faces))]
    f = os.path.join(cache, f"{name}-{mesh_key(mesh, params)}.npz") if cache else None
    if f and os.path.exists(f):
        z = np.load(f)
        return [(z[f"v{i}"], z[f"f{i}"]) for i in range(int(z["n"]))]
    import coacd
    coacd.set_log_level("error")
    clean = tidy(mesh) or mesh
    parts = coacd.run_coacd(coacd.Mesh(np.asarray(clean.vertices), np.asarray(clean.faces)), **(params or COACD))
    out = []
    for v, fc in parts:
        t = trimesh.Trimesh(v, fc).convex_hull
        out.append((np.asarray(t.vertices), np.asarray(t.faces)))
    if f:
        os.makedirs(cache, exist_ok=True)
        np.savez_compressed(f, n=len(out), **{f"v{i}": v for i, (v, _) in enumerate(out)},
                            **{f"f{i}": fc for i, (_, fc) in enumerate(out)})
    return out


_SLICED = {}


def sliced(plates, parts):
    """{part: (printed density g/mm³, sliced volume mm³, plate)} from the sliced plates (print_report.object_masses):
    the grams the slicer lays down for the part (walls and infill, no support) over the volume it sliced. A plate's
    object «leg-3-3» is the part «leg-3» (Bambu adds the copy number) when only the shorter name is a part."""
    key = (tuple(plates), tuple(sorted(parts)))
    if key not in _SLICED:
        import robotics_harness.fab.print_report as print_report
        out = {}
        for pl in plates:
            for o in print_report.object_masses(os.path.join(ROOT, pl)):
                nm = o["name"][:-4] if o["name"].endswith(".stl") else o["name"]
                if nm not in parts and "-" in nm and nm.rsplit("-", 1)[1].isdigit() and nm.rsplit("-", 1)[0] in parts:
                    nm = nm.rsplit("-", 1)[0]
                if nm in parts and o["volume"]:
                    out[nm] = (o["part_g"] / o["volume"], o["volume"], os.path.basename(pl))
        _SLICED[key] = out
    return _SLICED[key]


def measured(w):
    """WALK["measured"] as {key: (value, source)}, checked: known keys, a number and a source each."""
    out = {}
    for k, v in (w.get("measured") or {}).items():
        if k not in MEASURED_INPUTS + MEASURED_OBSERVED:
            raise ValueError(f'WALK["measured"]: unknown key {k!r} (known: {", ".join(MEASURED_INPUTS + MEASURED_OBSERVED)})')
        if not (isinstance(v, (tuple, list)) and len(v) == 2 and str(v[1]).strip()):
            raise ValueError(f'WALK["measured"]["{k}"]: (value, source), e.g. (312, "kitchen scale, 2026-12-22")')
        out[k] = (float(v[0]), str(v[1]))
    return out


def friction(w):
    """(foot friction, source): measured on the robot, else the spec's, else the literature value."""
    m = measured(w)
    if "friction" in m:
        return m["friction"][0], f"measured: {m['friction'][1]}"
    if "friction" in w:
        return float(w["friction"]), "spec WALK[\"friction\"], not measured"
    return MU_TABLE.value, "literature, not measured"


def part_mass(name, mesh, spec):
    """(grams, density g/mm³ or None, source): a bought part from WALK["mass"]; a metal one from WALK["density"]; a
    printed one its volume x its printed density from the sliced plates in WALK["sliced"] (one not on a plate yet:
    the density of the sliced part nearest in volume); with no plates, solid PLA (an upper bound)."""
    w = spec.WALK
    if name in w.get("mass", {}):
        g, src = w["mass"][name]
        return float(g), None, src
    for prefix, (rho, src) in w.get("density", {}).items():
        if name.startswith(prefix):
            return abs(mesh.volume) * rho, rho, src
    vol = abs(mesh.volume)
    sl = sliced(w["sliced"], spec.PARTS) if w.get("sliced") else {}
    if name in sl:
        rho, v0, pl = sl[name]
        same = abs(vol - v0) <= 0.02 * v0
        return vol * rho, rho, (f"sliced: {pl}, walls and infill as printed" if same else
                                f"sliced: {pl} density {rho * 1e3:.2f} g/cm³ x today's volume ({100 * (vol / v0 - 1):+.0f} % "
                                f"since: slice it again for its exact grams)")
    if sl:
        near = min(sl, key=lambda n: abs(np.log(sl[n][1] / vol)))
        rho = sl[near][0]
        return vol * rho, rho, f"not sliced yet: {near}'s printed density {rho * 1e3:.2f} g/cm³ (nearest in volume)"
    return (vol * RHO_PLA.value, RHO_PLA.value,
            f"estimated: volume x {_MAT.get('name', 'PLA')} {RHO_PLA.value * 1e3:.2f} g/cm³ (solid)")


def mass_props(mesh, grams):
    """(mass g, centre mm, inertia g mm² about the centre, robot axes) of a mesh carrying `grams` spread through it."""
    m = mesh.copy()
    if not m.is_volume or abs(m.volume) < 1e-6:     # a non-closed hardware mesh: its hull carries the mass
        m = m.convex_hull
    m.density = grams / abs(m.volume)
    return grams, np.asarray(m.center_mass, float), np.asarray(m.moment_inertia, float)


def combine(props):
    """One (mass, centre, inertia) from several, parallel axes."""
    M = sum(p[0] for p in props)
    c = sum(p[0] * p[1] for p in props) / M
    I = np.zeros((3, 3))
    for m, ci, Ii in props:
        d = ci - c
        I += Ii + m * (np.dot(d, d) * np.eye(3) - np.outer(d, d))
    return M, c, I


def fmt(v, k=7):
    return " ".join(f"{float(x):.{k}g}" for x in np.ravel(v))


def inertial(M, c, I, origin):
    """<inertial> in SI for mass M g at centre c mm, inertia I g mm², body origin `origin` mm."""
    I = (I + I.T) / 2 * 1e-9
    w = np.linalg.eigvalsh(I)
    if w.min() <= 0:                                  # a thin part: lift it to a valid inertia
        I = I + np.eye(3) * max(1e-14, 1e-6 * w.max())
    return (f'<inertial pos="{fmt((c - origin) * MM)}" mass="{M * 1e-3:.7g}" '
            f'fullinertia="{fmt([I[0, 0], I[1, 1], I[2, 2], I[0, 1], I[0, 2], I[1, 2]], 6)}"/>')


def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class Model:
    """What build() made: the XML and the maps `sim/walk.py` needs."""

    def __init__(self):
        self.xml = ""
        self.body_of = {}        # part -> MuJoCo body name
        self.pose0 = {}          # part -> 4x4 that places its STL at qpos 0 (robot frame, mm)
        self.origin = {}         # body -> its origin at qpos 0 (robot frame, mm)
        self.geom_part = []      # geom index -> part ('' for the floor), in the order written
        self.masses = []         # (part, grams, source)
        self.feet = {}           # leg -> foot point in the leg body's frame (mm)
        self.z0 = 0.0            # chassis drop height (mm): the lowest foot 0.5 mm over the floor at pose 0
        self.mass_computed_g = None  # the computed total, when WALK["measured"] gives the weighed one


def build(spec, meshes=None, cache=None, geoms=True, visual=None, release=None, hull_params=None, patches=None):
    """MJCF for the spec's WALK. meshes: {part: trimesh} (cad_verify.load_meshes); geoms=False gives the joints and
    masses only (no collision hulls: for the kinematics tests, which need no CoACD). visual: a dict that gets {part:
    its mesh in its body's frame, mm}, and the model shows those real parts (meshes/<part>.stl, no contacts, group 1)
    with the collision hulls hidden in group 3: the published model (--publish).

    release: {"release": [legs], "guides": [parts] or {leg: [parts]}, "pin_mm": 3, "in_air": False} (a walk
    scenario's "walk") (sim/scenarios.py): those legs lose their ideal
    gimbal and slide and keep only what the print gives them, a hinge on their crank pin (two `connect`s on the crank's
    axis) and contact with the guide parts (explicit contact pairs): whether the guide holds the leg's line through its
    pivot is then the simulation's answer, not the model's assumption. A leg in "pin_tilt" tilts on its pin (a ball). hull_params: {part: CoACD setting} for parts
    whose contact must be finer (mjcf.REFINE). patches: {"hulls": {(part, tag): [(V, F)] in the posed robot frame},
    "pairs": [((part, tag), (part, tag), [(i, j)] optional)]}: contact patches (sim/scenarios.py), fine hulls of the region where two
    parts meet, added to their bodies and touching only their pair; with them a released leg's guides get no
    whole-part pairs."""
    release = release or {}
    coarse_guides = patches is None      # no patches given: a released leg touches its guides' whole-part hulls
    patches = patches or {"hulls": {}, "pairs": []}
    patch_geoms = {}
    for (n, tag), hl in patches["hulls"].items():
        patch_geoms.setdefault(n, []).append((tag, hl))
    loose = set(release.get("release", []))
    hull_params = hull_params or {}
    w = spec.WALK
    mv = set(w["cranks"]) | set(w["gears"]) | set(w["legs"]) | {p for g in w["gears"].values() for p in g.get("with", [])}
    fixed = [n for n in spec.PARTS if n not in mv]
    md = Model()
    lines_asset = []

    def posed(n):
        P = md.pose0.get(n, np.eye(4))
        m = meshes[n].copy()
        m.apply_transform(P)
        return m

    for n in spec.PARTS:
        md.pose0[n] = np.eye(4)
    for n, lg in w["legs"].items():
        md.pose0[n] = np.asarray(lg["pose0"], float)

    def geom_lines(parts, origin, body):
        out = []
        if not geoms:
            return out
        for n in parts:
            m = posed(n)
            hidden = ' group="3"' if visual is not None else ""
            for k, (V, F) in enumerate(hulls(n, m, cache, hull_params.get(n))):
                nm = f"{n}~{k}"
                lines_asset.append(f'<mesh name="{nm}" vertex="{fmt((V - origin) * MM)}" face="{fmt(F)}" '
                                   f'inertia="shell"/>')
                out.append(f'<geom name="{nm}" type="mesh" mesh="{nm}" rgba="{rgba(n, spec)}"{hidden}/>')
                md.geom_part.append(n)
            if visual is not None:
                v = m.copy()
                v.apply_translation(-np.asarray(origin, float))
                visual[n] = v
                lines_asset.append(f'<mesh name="{n}" file="meshes/{n}.stl" scale="{MM} {MM} {MM}" inertia="shell"/>')
                out.append(f'<geom name="{n}" type="mesh" mesh="{n}" rgba="{rgba(n, spec)}" contype="0" conaffinity="0" '
                           f'group="1"/>')
                md.geom_part.append(n)
            for tag, hl in patch_geoms.get(n, []):    # contact patches: their own pairs only, hidden
                for k, (V, F) in enumerate(hl):
                    nm = f"{n}@{tag}~{k}"
                    lines_asset.append(f'<mesh name="{nm}" vertex="{fmt((V - origin) * MM)}" face="{fmt(F)}" '
                                       f'inertia="shell"/>')
                    out.append(f'<geom name="{nm}" type="mesh" mesh="{nm}" contype="0" conaffinity="0" group="3"/>')
                    md.geom_part.append(n)
        return out

    # ---- the robot weighed (WALK["measured"]["mass_g"]): every computed mass scaled to the weighed total
    weighed = measured(w).get("mass_g")
    scale, scale_src = 1.0, ""
    if weighed and meshes is not None:
        md.mass_computed_g = (sum(part_mass(n, meshes[n], spec)[0] for n in spec.PARTS)
                              + sum(float(g) for g, _ in w.get("extra_mass", {}).values()))
        scale = weighed[0] / md.mass_computed_g
        scale_src = f" x {scale:.3f} (robot weighed {weighed[0]:.0f} g: {weighed[1]})"

    def props(parts):
        ps = []
        for n in parts:
            if meshes is None:                        # kinematics only: 1 g at the body's origin
                ps.append((1.0, md.origin.get(md.body_of.get(n), np.zeros(3)), np.eye(3) * 10.0))
                continue
            g, _, src = part_mass(n, meshes[n], spec)
            g, src = g * scale, src + scale_src
            md.masses.append((n, g, src))
            ps.append(mass_props(posed(n), g))
        return combine(ps)

    for extra, (g, src) in w.get("extra_mass", {}).items():
        md.masses.append((extra, float(g) * scale, src + scale_src))

    # ---- chassis
    md.geom_part.append("")                           # the floor is geom 0
    for n in fixed:
        md.body_of[n] = "chassis"
    ch = props(fixed)
    ex = [(float(g) * scale, np.asarray(w["extra_at"], float), np.eye(3) * 1e-3)
          for g, _ in w.get("extra_mass", {}).values()]
    ch = combine([ch] + ex) if ex else ch
    feet_z = [-100.0]
    for n, lg in w["legs"].items():
        md.feet[n] = np.zeros(3)
        if meshes is None:
            continue
        m = posed(n)
        i = int(np.argmin(m.vertices[:, 2]))
        feet_z.append(m.vertices[i, 2])
        md.feet[n] = m.vertices[i] - np.asarray(lg["pivot"], float)
    md.z0 = -min(feet_z) + 0.5 + (AIR_MM if release.get("in_air") else 0.0)
    o0 = np.zeros(3)
    md.origin["chassis"] = o0
    body = [f'<body name="chassis" pos="0 0 {md.z0 * MM:.6g}">', '<freejoint name="root"/>',
            '<camera name="follow" mode="trackcom" pos="0.22 -0.30 0.16" xyaxes="0.81 0.59 0 -0.25 0.34 0.91"/>',
            inertial(*ch, o0), *geom_lines(fixed, o0, "chassis")]

    # ---- cranks and gears: hinges about x through their centres, + = the walking turn
    first = next(iter(w["cranks"]))
    eq, act = [], []
    for n, c in list(w["cranks"].items()) + list(w["gears"].items()):
        o = np.array([0.0, c["centre"][0], c["centre"][1]])
        ratio = float(c.get("ratio", 1.0))
        axis = np.asarray(w["axis"], float) * np.sign(ratio)
        parts = [n] + list(c.get("with", []))
        md.origin[n] = o
        for p in [n] + list(c.get("with", [])):
            md.body_of[p] = n
        arm = w["motor"]["rotor"] * w["motor"]["gearbox"] ** 2 if n == w["motor"]["part"] else 0.0
        body += [f'<body name="{n}" pos="{fmt(o * MM)}">',
                 f'<joint name="{n}" type="hinge" axis="{fmt(axis)}" armature="{arm:.4g}"/>',
                 inertial(*props(parts), o), *geom_lines(parts, o, n)]
        for k, lg in w["legs"].items():
            if lg["crank"] == n:
                body.append(f'<site name="pin-{k}" pos="{fmt((np.asarray(lg["pin"], float) - o) * MM)}" size="0.0008"/>')
        body.append("</body>")
        if n != first:
            eq.append(f'<joint joint1="{n}" joint2="{first}" polycoef="0 {abs(ratio):.9g} 0 0 0"/>')

    # ---- legs: gimbal at the pivot (yaw about z, pitch about the level sideways axis), slide along the leg
    for n, lg in w["legs"].items():
        if n in loose:
            continue
        P, A0 = np.asarray(lg["pivot"], float), np.asarray(lg["pin"], float)
        u0 = unit(P - A0)
        side = unit(np.cross([0, 0, 1.0], u0))
        md.origin[n] = P
        md.body_of[n] = n
        tiny = f'<inertial pos="0 0 0" mass="{TINY}" diaginertia="1e-12 1e-12 1e-12"/>'
        body += [f'<body name="{n}-yaw" pos="{fmt(P * MM)}">', f'<joint name="{n}-yaw" type="hinge" axis="0 0 1"/>', tiny,
                 f'<body name="{n}-pitch">', f'<joint name="{n}-pitch" type="hinge" axis="{fmt(side)}"/>', tiny,
                 f'<body name="{n}">', f'<joint name="{n}-slide" type="slide" axis="{fmt(u0)}"/>',
                 inertial(*props([n]), P), *geom_lines([n], P, n),
                 f'<site name="leg-pin-{n}" pos="{fmt((A0 - P) * MM)}" size="0.0008"/>',
                 f'<site name="foot-{n}" pos="{fmt(md.feet[n] * MM)}" size="0.001"/>',
                 "</body></body></body>"]
        eq.append(f'<connect body1="{n}" body2="{lg["crank"]}" anchor="{fmt((A0 - P) * MM)}"/>')
    body.append("</body>")
    # ---- released legs (behaviour scenarios): a free body on its crank pin, held at the pivot by contact only.
    # After the chassis, so geom_part keeps the order the geoms are written in
    ax = unit(w["axis"])
    for n, lg in w["legs"].items():
        if n not in loose:
            continue
        P, A0 = np.asarray(lg["pivot"], float), np.asarray(lg["pin"], float)
        md.origin[n] = P
        md.body_of[n] = n
        body += [f'<body name="{n}" pos="{fmt((P + [0, 0, md.z0]) * MM)}">', f'<freejoint name="{n}-free"/>',
                 inertial(*props([n]), P), *geom_lines([n], P, n),
                 f'<site name="leg-pin-{n}" pos="{fmt((A0 - P) * MM)}" size="0.0008"/>',
                 f'<site name="foot-{n}" pos="{fmt(md.feet[n] * MM)}" size="0.001"/>', "</body>"]
        # a leg listed in «pin_tilt» tilts on its pin (one point, a ball); the scenario checks the tilt its bore allows
        half = 0.0 if n in release.get("pin_tilt", {}) else float(release.get("pin_mm", 3.0)) / 2
        for sg in ((-1, 1) if half else (1,)):
            eq.append(f'<connect body1="{n}" body2="{lg["crank"]}" anchor="{fmt((A0 - P + sg * half * ax) * MM)}"/>')
    if release.get("in_air"):            # held in the air (test stage 2, «off the table»): the chassis welded in place
        eq.append('<weld body1="chassis"/>')
    pairs = []
    for pr in patches["pairs"]:          # ((part, tag), (part, tag)[, [(i, j)]]): every hull pair, or only these
        (a, ta), (b, tb) = pr[0], pr[1]
        ij = pr[2] if len(pr) > 2 else [(i, j) for i in range(len(patches["hulls"][(a, ta)]))
                                        for j in range(len(patches["hulls"][(b, tb)]))]
        for i, j in ij:
            pairs.append(f'<pair geom1="{a}@{ta}~{i}" geom2="{b}@{tb}~{j}" condim="3"/>')
    if loose and geoms and coarse_guides:   # each released leg touches its guides (nothing else of the robot)
        gname = {}
        for ln in body:
            if ln.startswith('<geom name="') and 'contype="0"' not in ln:
                g = ln.split('name="')[1].split('"')[0]
                gname.setdefault(g.split("~")[0], []).append(g)
        gd = release.get("guides", [])
        for leg in sorted(loose):
            for g in (gd.get(leg, []) if isinstance(gd, dict) else gd):
                for a in gname.get(leg, []):
                    for b in gname.get(g, []):
                        pairs.append(f'<pair geom1="{a}" geom2="{b}" condim="3"/>')

    mo = w["motor"]
    stall = mo["stall"] * 1e-3                         # N m
    wfree = mo["free_rpm"] * 2 * np.pi / 60            # rad/s at the pinion
    act.append(f'<general name="motor" joint="{mo["part"]}" gainprm="{stall:.6g}" biastype="affine" '
               f'biasprm="0 0 {-stall / wfree:.6g}" ctrlrange="0 1"/>')
    mu = friction(w)[0]
    dt = w.get("timestep", 2.5e-4)
    md.xml = "\n".join([
        f'<mujoco model="{w.get("name", "robot")}">',
        '<compiler angle="radian" inertiafromgeom="false" autolimits="true"/>',
        f'<option timestep="{dt}" integrator="implicitfast" cone="elliptic">{CCD}</option>',
        '<default>',
        f'<geom contype="2" conaffinity="1" condim="3" friction="{mu} 0.005 0.0001" solref="0.002 1" '
        'solimp="0.9 0.95 0.001"/>',
        # explicit pairs do not take the geoms' values: without these, MuJoCo's friction 1.0 and a far softer contact. Stiffer
        # than the feet's: a leg weighs grams, and at 0.9-0.95 a guide 0.4 mm too fat presses it with 8 N and lets it through
        f'<pair friction="{mu} {mu} 0.005 0.0001 0.0001" solref="0.002 1" solimp="0.95 0.99 0.0001"/>',
        '<equality solref="0.001 1" solimp="0.95 0.99 0.001"/>',
        '</default>',
        '<visual><global offwidth="1280" offheight="720"/><quality shadowsize="4096"/></visual>',
        '<asset>',
        '<texture type="skybox" builtin="gradient" rgb1="0.92 0.94 0.97" rgb2="0.55 0.62 0.72" width="256" height="256"/>',
        '<texture name="grid" type="2d" builtin="checker" rgb1="0.86 0.86 0.84" rgb2="0.78 0.78 0.76" width="512" '
        'height="512"/>',
        '<material name="grid" texture="grid" texrepeat="40 40" reflectance="0.02"/>',
        *lines_asset, '</asset>',
        '<worldbody>',
        f'<geom name="floor" type="plane" size="1 1 0.01" contype="1" conaffinity="2" friction="{mu} 0.005 0.0001" '
        'material="grid"/>',
        '<light pos="0 -0.3 0.5" dir="0 0.5 -1"/>',
        *body,
        '</worldbody>',
        '<equality>', *eq, '</equality>',
        *(['<contact>', *pairs, '</contact>'] if pairs else []),
        '<actuator>', *act, '</actuator>',
        '<keyframe><key name="walk" ctrl="1"/></keyframe>',      # the viewer's «Load key»: motor on, walking turn
        '</mujoco>'])
    return md


def qpos_at(model, spec, theta, base=None):
    """Joint values with every crank at angle `theta` (rad, + = the walking turn; crank pose k is 2 pi k / 24): the
    gears by their ratios, each leg's gimbal and slide so its pin point sits on its crank pin. base: the free joint's
    7 values (default: as compiled)."""
    import mujoco
    w = spec.WALK
    q = model.qpos0.copy()
    if base is not None:
        q[:7] = base

    def put(name, v):
        q[model.jnt_qposadr[mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)]] = v

    for n in w["cranks"]:
        put(n, theta)
    for n, g in w["gears"].items():
        put(n, abs(float(g["ratio"])) * theta)
    ax = np.asarray(w["axis"], float)
    for n, lg in w["legs"].items():
        P, A0 = np.asarray(lg["pivot"], float), np.asarray(lg["pin"], float)
        c = w["cranks"][lg["crank"]]["centre"]
        O = np.array([A0[0], c[0], c[1]])
        A = O + rotate(ax, theta) @ (A0 - O)
        u0, u = unit(P - A0), unit(P - A)
        put(f"{n}-yaw", np.arctan2(u[1], u[0]) - np.arctan2(u0[1], u0[0]))
        put(f"{n}-pitch", np.arcsin(np.clip(u0[2], -1, 1)) - np.arcsin(np.clip(u[2], -1, 1)))
        put(f"{n}-slide", (np.linalg.norm(P - A0) - np.linalg.norm(P - A)) * MM)
    return q


def rotate(axis, a):
    """3x3 rotation by a about the unit axis."""
    x, y, z = unit(axis)
    K = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def part_poses(model, data, md, parts):
    """{part: 4x4} placing each part's STL (its own frame, mm) where the MuJoCo state has it, in the chassis frame
    (robot frame, mm): the body's move from qpos 0, then md.pose0 (a leg's crank pose 0)."""
    import mujoco
    ic = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "chassis")
    Rc, pc = data.xmat[ic].reshape(3, 3), data.xpos[ic]
    out = {}
    for n in parts:
        b = md.body_of[n]
        ib = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, b)
        R = Rc.T @ data.xmat[ib].reshape(3, 3)
        t = Rc.T @ (data.xpos[ib] - pc) / MM                     # body origin in the chassis frame, mm
        T = np.eye(4)
        T[:3, :3] = R
        T[:3, 3] = t - R @ md.origin[b]
        out[n] = T @ md.pose0[n]
    return out


def rgba(n, spec):
    """A part's colour in the model: its filament (PRINT_COLOUR, as the figures draw it), a bought part grey, any other
    printed part a neutral yellow."""
    from robotics_harness.core.figures import PRINT_HEX
    c = getattr(spec, "PRINT_COLOUR", {}).get(n)
    if c:
        h = PRINT_HEX.get(c, c).lstrip("#")
        return " ".join(f"{int(h[i:i + 2], 16) / 255:.3g}" for i in (0, 2, 4)) + " 1"
    if spec.PARTS.get(n, {}).get("hardware"):
        return "0.6 0.6 0.6 1"
    return "0.9 0.8 0.2 1"


def load(spec_path):
    """(spec, meshes) as cad_verify loads them (FAIL and exit on a stale or missing STL)."""
    import robotics_harness.cad.verify as CV
    spec = CV.load_spec(spec_path)
    return spec, CV.load_meshes(spec, spec_path)


def write_model(md, out, visual=None):
    """Write build()'s model into folder `out` and return the XML's path, robot.xml. With `visual` (the --publish model,
    from build(..., visual=...)) the real parts go to meshes/<part>.stl and stale ones are removed. `rh viewer` writes
    its model through this too."""
    os.makedirs(out, exist_ok=True)
    xml = os.path.join(out, "robot.xml")
    if visual is not None:
        mdir = os.path.join(out, "meshes")
        os.makedirs(mdir, exist_ok=True)
        for f in os.listdir(mdir):
            if f.endswith(".stl") and f[:-4] not in visual:
                os.remove(os.path.join(mdir, f))
        for n, v in visual.items():
            v.export(os.path.join(mdir, f"{n}.stl"))
    with open(xml, "w") as f:
        f.write(md.xml)
    return xml


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec")
    ap.add_argument("--out", default=None, help="folder for robot.xml (default: <spec folder>/out/mjcf)")
    ap.add_argument("--publish", default=None, metavar="DIR",
                    help="the published model instead: DIR/robot.xml with the real parts in DIR/meshes/ (sim/mujoco)")
    a = ap.parse_args()
    spec_out = os.path.join(os.path.dirname(os.path.abspath(a.spec)), "out", "mjcf")
    out = a.publish or a.out or spec_out
    spec, meshes = load(a.spec)
    visual = {} if a.publish else None
    md = build(spec, meshes, cache=os.path.join(a.out or spec_out, "hulls"), visual=visual)
    xml = write_model(md, out, visual)
    import mujoco
    m = mujoco.MjModel.from_xml_path(xml)
    print(f"robot.xml: {m.nbody} bodies, {m.ngeom} geoms, {m.njnt} joints, {m.neq} equalities")
    tot = sum(g for _, g, _ in md.masses)
    print(f"mass {tot:.1f} g " + (f"(weighed; computed {md.mass_computed_g:.1f} g, every part scaled)"
                                   if md.mass_computed_g else "(computed: sliced plates and datasheets; nothing weighed)"))
    for n, g, src in sorted(md.masses, key=lambda r: -r[1]):
        print(f"  {n:16s} {g:7.2f} g  {src}")
    if a.publish:
        import json
        with open(os.path.join(out, "masses.json"), "w") as f:
            json.dump({"total_g": round(tot, 1), "parts": [{"part": n, "g": round(g, 2), "source": src}
                                                          for n, g, src in sorted(md.masses, key=lambda r: -r[1])]},
                      f, indent=1)
            f.write("\n")


if __name__ == "__main__":
    main()
