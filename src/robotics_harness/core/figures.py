"""House style for the project's diagrams: one look for every figure, made from the CAD meshes.

Every diagram (assembly steps, exploded views, measurement drawings) is drawn with these functions, so they all look
alike: the same colour for the same kind of part in every figure, parts already in place in light grey, the part
that moves in colour with an arrow, black outlines where faces meet (like a hand-drawn assembly sheet), large labels.

Why not matplotlib's 3D axes: they sort each part as one block, so a part behind another is often drawn on top of it
(the «diagram looks wrong» of the gear train test, 2026-11-12). Here every triangle of every part is projected and
sorted by depth together, back faces are dropped, and outlines are drawn only where the camera can see them.

    from robotics_harness.core.figures import assembly_steps, exploded, measure_sheet
    assembly_steps(spec, meshes, "images/assembly-steps.png", lang="en")

Functions:
    draw(ax, items, view)          the renderer: items = [{"mesh": trimesh, "color": c, "alpha": 1}]
    assembly_steps(spec, meshes, out, lang)   one panel per ASSEMBLY step on one sheet, numbered, words for direction
    step_pictures(spec, meshes, outdir, lang) the same, one large picture per step (kits and manual)
    exploded(spec, meshes, out, lang)         every part pulled out along its way in, numbered and named
    measure_sheet(spec, meshes, out, lang)    one panel per MEASURE entry: section, dimension line, nominal ± tol
    robot_render(spec, meshes, out)           the whole robot in its print colours (manual, section 1)
    check_titles(fig, what)                   raises TitleOverflow if any title's text box leaves the picture; every
                                              figure here calls it before saving, titles are wrapped to the width
Spec fields used besides cad_verify's: LABELS = {"es": {"idler1": "engranaje loco 1"}, "en": {...}},
PRINT_COLOUR = {"base": "blue", "body": "red", "crank-1": "yellow"} (the colour of the filament each printed part is
made of: it is drawn in that colour; bought parts are dark grey, parts already in place light grey; without it kinds
get palette colours), SUBASSEMBLY = {("a", "b", ...): {"en": "spine assembly", "how_en": "lower it into the base",
"colour": "yellow"}} (a step that moves several parts: named as one; with "colour" drawn as one part in that colour,
and "steps_from" names the part whose bench steps it gathers), ACCESS[...]["tool_en"] = "2 mm hex key" (named in the
step's title; the translucent tool path is drawn only outside manual mode), WIRING = {"plus": "strip"} (which end of
the cell stack is + : "strip" or "springs"; absent: «check with a multimeter»),
VIEW = (elev, azim), STEP_VIEW = {"part": (elev, azim)}, MEASURE = [{"what": "tongue width", "point": p, "normal": n,
"from": p1, "to": p2, "nominal": 2.0, "tol": 0.1, "tool": "caliper"}], PARTS[...]["label"] = "M3×12 socket head".
"""
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import trimesh  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402

PALETTE = ["#c0392b", "#2e86c1", "#e2b007", "#27ae60", "#8e44ad", "#e67e22", "#16a085", "#d35400", "#7f8c8d"]
PLACED = "#d5d5d5"       # parts already in place
HARDWARE = "#4d4d4d"     # bought parts: screws, motor, cells, springs, strip, LEDs, switch, connector (dark metal grey)
PRINT_HEX = {"blue": "#2f6fd0", "yellow": "#f0c400", "red": "#c9302c", "green": "#2e9e55", "white": "#f2f2f2",
             "black": "#2b2b2b", "orange": "#ee7d1a", "grey": "#9a9a9a"}   # filament colours as drawn
TOOL = (0.85, 0.1, 0.1, 0.25)
FONT = 12                # labels; titles FONT + 2
plt.rcParams.update({"font.size": FONT, "font.family": "DejaVu Sans"})

WORDS = {
    "en": {"in": "in from", "+Z": "above", "-Z": "below", "+X": "the +X side", "-X": "the −X side",
           "+Y": "the +Y side", "-Y": "the −Y side", "first": "start here", "step": "Step",
           "bench": "on the bench", "then": "then", "slide": "slide {n}\u00a0mm {d}", "tool": "tool"},
    "es": {"in": "entra desde", "+Z": "arriba", "-Z": "abajo", "+X": "el lado +X", "-X": "el lado −X",
           "+Y": "el lado +Y", "-Y": "el lado −Y", "first": "pieza de partida", "step": "Paso",
           "bench": "en la mesa", "then": "luego", "slide": "desliza {n}\u00a0mm {d}", "tool": "herramienta"},
}
# Where a part comes from, in the robot's frame (x right, y back, z up, forward = -Y), and where a slide goes
FROM_SIDE = {
    "en": {"+Z": "from above", "-Z": "from below", "+X": "from the right side", "-X": "from the left side",
           "+Y": "from the back", "-Y": "from the front"},
    "es": {"+Z": "desde arriba", "-Z": "desde abajo", "+X": "desde el lado derecho", "-X": "desde el lado izquierdo",
           "+Y": "desde atrás", "-Y": "desde delante"},
}
SLIDE_TO = {  # the direction of a move (not the side it comes from)
    "en": {"+Z": "up", "-Z": "down", "+X": "to the right", "-X": "to the left", "+Y": "back", "-Y": "forward"},
    "es": {"+Z": "hacia arriba", "-Z": "hacia abajo", "+X": "a la derecha", "-X": "a la izquierda", "+Y": "hacia atrás",
           "-Y": "hacia delante"},
}


# ---------------------------------------------------------------- names and colours

def kind(name):
    """'crankshaft3' -> 'crankshaft', 'leg-front-left' -> 'leg': parts of one kind share a colour."""
    return re.sub(r"[-_ ]?\d+$", "", name).split("-")[0]


def label(spec, name, lang):
    return getattr(spec, "LABELS", {}).get(lang, {}).get(name, name)


def colours(spec):
    kinds, out = [], {}
    pc = getattr(spec, "PRINT_COLOUR", {})
    for n, p in spec.PARTS.items():
        if p.get("hardware"):
            out[n] = HARDWARE
            continue
        if n in pc:
            out[n] = PRINT_HEX.get(pc[n], pc[n])
            continue
        k = kind(n)
        if k not in kinds:
            kinds.append(k)
        out[n] = PALETTE[kinds.index(k) % len(PALETTE)]
    return out


def direction_words(d, lang):
    d = np.asarray(d, float)
    i = int(np.argmax(np.abs(d)))
    key = ("+" if d[i] > 0 else "-") + "XYZ"[i]
    w = WORDS[lang]
    return f"{w['in']} {w[key]}"


BENCH_WORDS = {
    "en": {"up": "up", "down": "down", "toward": "towards you", "away": "away from you", "left": "to the left",
           "right": "to the right"},
    "es": {"up": "hacia arriba", "down": "hacia abajo", "toward": "hacia ti", "away": "hacia el fondo",
           "left": "hacia la izquierda", "right": "hacia la derecha"},
}
_OPP = {"up": "down", "down": "up", "toward": "away", "away": "toward", "left": "right", "right": "left"}


def bench_words(d, spec, lang):
    """A bench step's move as seen on the bench, or None (no pose given: use direction_words).
    spec.BENCH_POSE (optional) says where each model axis points on the bench: {"+X": "up", "+Z": "toward", ...} with
    up / down / toward (you) / away / left / right; the opposite axis is derived. A part that comes in from d moves
    along -d, so «in from +X» with +X up reads «hacia abajo»."""
    pose = dict(getattr(spec, "BENCH_POSE", None) or {})
    for k, v in list(pose.items()):
        pose.setdefault(("-" if k[0] == "+" else "+") + k[1:], _OPP[v])
    d = np.asarray(d, float)
    i = int(np.argmax(np.abs(d)))
    move = ("-" if d[i] > 0 else "+") + "XYZ"[i]      # the part moves opposite to the side it comes from
    return BENCH_WORDS[lang][pose[move]] if move in pose else None


def _key(v):
    """'+Z' / '-X' ...: the signed axis a vector mostly points along."""
    v = np.asarray(v, float)
    i = int(np.argmax(np.abs(v)))
    return ("+" if v[i] > 0 else "-") + "XYZ"[i]


def _flip(key):
    return ("-" if key[0] == "+" else "+") + key[1]


def _num(x):
    """At most one decimal: 6.531 -> '6.5', 1.0 -> '1', 30.0167 -> '30'."""
    return f"{x:.1f}".rstrip("0").rstrip(".")


def subassembly(spec, names):
    """The SUBASSEMBLY entry of a step that moves these parts as one body, or None."""
    return dict(getattr(spec, "SUBASSEMBLY", {})).get(tuple(names))


def step_name(st, spec, lang):
    """The part's human name; a sub-assembly has its own (SUBASSEMBLY), else its parts joined with « + »."""
    sub = subassembly(spec, st["names"])
    if sub and sub.get(lang):
        return sub[lang]
    return " + ".join(label(spec, n, lang) for n in st["names"])


def approach_key(st):
    """The side the part first comes from: a path's first move reversed (lowered = from above), else d."""
    if st["d"] is None:
        return None
    return _flip(_key(st["path"][0])) if st.get("path") else _key(st["d"])


def motion_words(st, spec, lang):
    """The motion for a builder, from the robot frame (x right, y back, z up; forward = -Y): «from above», «from the
    left side», «from below, then slide 6.5 mm to the left». An approach distance («down 30 mm») is dropped, the moves
    after it are short slides (under 0.5 mm: left out), numbers have at most 1 decimal."""
    w = WORDS[lang]
    if st["d"] is None:
        return w["first"]
    sub = subassembly(spec, st["names"]) or {}
    path = st.get("path") or []
    if len(path) < 2:
        return sub.get("how_" + lang) or FROM_SIDE[lang][_key(st["d"])]
    head = sub.get("how_" + lang) or FROM_SIDE[lang][approach_key(st)]
    slides = [w["slide"].format(n=_num(float(np.linalg.norm(m))).replace(".", "," if lang == "es" else "."), d=SLIDE_TO[lang][_key(m)])
              for m in path[1:] if np.linalg.norm(m) >= 0.5]
    return (", " + w["then"] + " ").join([head] + slides)


def tool_words(st, spec, lang):
    """The tool a step needs («2 mm hex key»), from the spec's ACCESS "tool_<lang>" of the step's parts; '' if none."""
    out = []
    for a in getattr(spec, "ACCESS", []):
        t = a.get("tool_" + lang)
        at = (a["at"],) if isinstance(a["at"], str) else tuple(a["at"])
        if t and at == tuple(st["names"]) and t not in out:
            out.append(t)
    return ", ".join(out)


def step_title(st, spec, lang):
    """«idler axle 3 (M3×10 button head): from the left side (2 mm hex key)»: name, motion, tool."""
    t = f"{step_name(st, spec, lang)}: {step_words(st, spec, lang)}"
    tw = tool_words(st, spec, lang)
    return f"{t} ({tw})" if tw else t


def step_words(st, spec, lang):
    """How a step reads: first step, or its motion in plain words (a bench step with BENCH_POSE: as seen on the bench)."""
    d = st["d"]
    if d is None:
        return WORDS[lang]["first"]
    if st["bench"] is not None and getattr(spec, "BENCH_POSE", None) and not st.get("path"):
        how = bench_words(d, spec, lang)
        if how:
            return f"{WORDS[lang]['bench']}: {how}"
    return motion_words(st, spec, lang)


# ---------------------------------------------------------------- the renderer

def simplify(mesh, cell=0.2):
    """Lighter mesh for drawing only (vertex clustering on a grid of `cell` mm); never for checks."""
    if len(mesh.faces) < 20000:
        return mesh
    v = np.round(mesh.vertices / cell) * cell
    m = trimesh.Trimesh(v, mesh.faces, process=True)
    m.update_faces(m.nondegenerate_faces())
    m.remove_unreferenced_vertices()
    return m


def camera(elev, azim):
    e, a = np.radians(elev), np.radians(azim)
    toward = np.array([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)])   # from the scene to the eye
    right = np.array([-np.sin(a), np.cos(a), 0.0])
    up = np.cross(toward, right)
    return np.vstack([right, up, toward])


def _smooth_normals(m, edge_angle=30.0, rounds=4):
    """Face normals averaged with their neighbours across edges softer than edge_angle: smooth shading that keeps the
    sharp creases, so a curved surface does not show its triangles."""
    import scipy.sparse as sp
    n, fa = m.face_normals, m.face_adjacency
    soft = m.face_adjacency_angles < np.radians(edge_angle)
    a, b = fa[soft, 0], fa[soft, 1]
    N = len(n)
    A = sp.coo_matrix((np.ones(2 * len(a)), (np.r_[a, b], np.r_[b, a])), shape=(N, N)).tocsr() + sp.identity(N)
    for _ in range(rounds):
        n = A @ n
        n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return n


def draw(ax, items, view=(25, -60), edge_angle=30.0, light=(0.3, 0.4, 1.0), smooth=False):
    """Draw meshes with correct depth order and visible outlines. Returns proj(points) -> 2D for annotations."""
    R = camera(*view)
    toward = R[2]
    L = np.asarray(light, float) @ R
    L /= np.linalg.norm(L)
    polys, cols, depth = [], [], []
    for it in items:
        m = it["mesh"]
        alpha = it.get("alpha", 1.0)
        n = m.face_normals
        front = n @ toward > 0
        tri = m.triangles[front]
        p = tri @ R.T
        ns = _smooth_normals(m, edge_angle) if smooth else n
        shade = 0.55 + 0.45 * np.clip((ns[front] @ R.T) @ L, 0, 1)
        rgb = np.array(matplotlib.colors.to_rgb(it["color"]))
        c = np.clip(rgb[None, :] * shade[:, None] + (1 - shade[:, None]) * 0.15, 0, 1)
        polys.append(p[:, :, :2])
        cols.append(np.hstack([c, np.full((len(c), 1), alpha)]))
        depth.append(p[:, :, 2].mean(axis=1))
    # outlines (sharp edges and silhouettes) go into the same depth sort as the faces, a little nearer the eye than
    # the faces they border: faces in front of an edge cover it, so hidden edges vanish without any ray casting
    segs, sdepth = [], []
    for it in items:
        if not it.get("edges", True):
            continue
        m = it["mesh"]
        fa, ea = m.face_adjacency, m.face_adjacency_edges
        f = m.face_normals[fa] @ toward
        keep = (m.face_adjacency_angles > np.radians(edge_angle)) & ((f[:, 0] > 0) | (f[:, 1] > 0))
        keep |= (f[:, 0] > 0) != (f[:, 1] > 0)
        e = m.vertices[ea[keep]] @ R.T
        segs.append(e[:, :, :2])
        sdepth.append(e[:, :, 2].max(axis=1) + 0.3)
    P, C, D = np.concatenate(polys), np.concatenate(cols), np.concatenate(depth)
    n_face = len(P)
    allp = P.reshape(-1, 2)
    shapes = list(P)
    ec, fc, lw = list(C), list(C), [0.9 if smooth else 0.25] * n_face
    if segs:
        S = np.concatenate(segs)
        shapes += list(S)
        D = np.concatenate([D, np.concatenate(sdepth)])
        ec += [(0.1, 0.1, 0.1, 1.0)] * len(S)
        fc += [(0, 0, 0, 0)] * len(S)
        lw += [0.7] * len(S)
    order = np.argsort(D, kind="stable")
    ax.add_collection(PolyCollection([shapes[i] for i in order], facecolors=np.array(fc)[order],
                                     edgecolors=np.array(ec)[order], linewidths=np.array(lw)[order], closed=False))
    lo, hi = allp.min(axis=0), allp.max(axis=0)
    pad = 0.06 * (hi - lo).max()
    ax.set_xlim(lo[0] - pad, hi[0] + pad)
    ax.set_ylim(lo[1] - pad, hi[1] + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()
    return lambda pts: (np.atleast_2d(pts) @ R.T)[:, :2]


def callout(ax, proj, p3, text, dx=30, dy=30, color="#1a1a1a"):
    xy = proj(p3)[0]
    ax.annotate(text, xy=xy, xytext=(dx, dy), textcoords="offset points", fontsize=FONT, color=color,
                bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=color, lw=0.8),
                arrowprops=dict(arrowstyle="-", color=color, lw=0.8))


def side_labels(ax, points, color="#1a1a1a"):
    """Labels in two columns left and right of the drawing, each joined by a leader line (from the label's inner edge)
    to its point. Each column is ordered by its targets' height and every label sits as near its target's height as
    the spacing allows, so the lines run near-horizontal and cross neither a label nor each other where avoidable.
    points = [(xy, text)] in the drawing's 2D coordinates."""
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    w = x1 - x0
    fig = ax.figure
    ax_h_in = fig.get_size_inches()[1] * ax.get_position().height
    step = (FONT * 2.0 / 72) / ax_h_in * (y1 - y0)          # one label's height plus a gap, in data units
    cx = np.median([p[0] for p, _ in points])
    for side, sel in ((-1, [q for q in points if q[0][0] < cx]), (1, [q for q in points if q[0][0] >= cx])):
        sel = sorted(sel, key=lambda q: -q[0][1])
        if not sel:
            continue
        ys = np.array([q[0][1] for q in sel], float)
        for _ in range(60):                                  # push apart labels closer than step, keep the order
            moved = False
            for i in range(1, len(ys)):
                if ys[i - 1] - ys[i] < step - 1e-9:
                    mid = 0.5 * (ys[i - 1] + ys[i])
                    ys[i - 1], ys[i] = mid + step / 2, mid - step / 2
                    moved = True
            if not moved:
                break
        xt = x0 - 0.03 * w if side < 0 else x1 + 0.03 * w
        for (p, text), y in zip(sel, ys):
            ax.annotate(text, xy=p, xytext=(xt, y), textcoords="data", fontsize=FONT, color=color,
                        ha="right" if side < 0 else "left", va="center", annotation_clip=False,
                        bbox=dict(boxstyle="round,pad=0.25", fc="white", ec=color, lw=0.8),
                        arrowprops=dict(arrowstyle="-", color=color, lw=0.7, shrinkA=0, shrinkB=2,
                                        relpos=(1.0, 0.5) if side < 0 else (0.0, 0.5)))
            ax.plot(*p, "o", color=color, ms=3)


def move_arrow(ax, proj, p_from, p_to, color):
    a, b = proj(p_from)[0], proj(p_to)[0]
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="-|>", color=color, lw=2.5, mutation_scale=22))


def badge(ax, n):
    ax.text(0.02, 0.98, str(n), transform=ax.transAxes, fontsize=FONT + 8, fontweight="bold", va="top",
            ha="left", color="white", bbox=dict(boxstyle="circle,pad=0.3", fc="#1a1a1a"))


# ---------------------------------------------------------------- figures from a cad_verify spec

def _placed(spec, meshes, bench=True):
    from robotics_harness.cad.verify import placed
    motion = list(getattr(spec, "MOTION", [0]))
    out = {}
    for n, m in placed(spec, meshes, motion[0], bench=bench).items():
        mm = m.to_mesh()
        out[n] = simplify(trimesh.Trimesh(mm.vert_properties[:, :3], mm.tri_verts, process=True))
    return out


class TitleOverflow(ValueError):
    """A picture's title does not fit inside the picture."""


def _wrap(fig, text, max_px, fontsize, weight="normal"):
    """Break text at spaces so that no line is wider than max_px (measured with the real font)."""
    r = fig.canvas.get_renderer()
    t = fig.text(0, 0, "", fontsize=fontsize, fontweight=weight)
    lines, cur = [], ""
    for w in text.split(" "):
        trial = f"{cur} {w}".strip()
        t.set_text(trial)
        if cur and t.get_window_extent(r).width > max_px:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    lines.append(cur)
    t.remove()
    return "\n".join(lines)


TITLE_TOP_PX = 14      # gap between the picture's top edge and a figure-level title


def put_title(fig, text, fontsize=FONT + 2, ax=None, width_px=None):
    """A title wrapped to the picture's width (or width_px), registered for check_titles. With ax it is the axes'
    title; else it hangs from the top centre of the figure. Returns the Text."""
    wrapped = _wrap(fig, text, 0.94 * (width_px or fig.bbox.width), fontsize)
    if ax is not None:
        t = ax.set_title(wrapped, fontsize=fontsize, pad=4)
    else:
        t = fig.text(0.5, 1 - TITLE_TOP_PX / fig.bbox.height, wrapped, ha="center", va="top", fontsize=fontsize)
    fig.__dict__.setdefault("_titles", []).append(t)
    return t


def title_height(fig, t):
    """The title's height as a fraction of the figure's (to leave room for it above the drawing)."""
    return t.get_window_extent(fig.canvas.get_renderer()).height / fig.bbox.height


def check_titles(fig, what="figure"):
    """Raise TitleOverflow if any registered title's text box leaves the picture."""
    fig.canvas.draw()
    W, H = fig.bbox.width, fig.bbox.height
    for t in fig.__dict__.get("_titles", []):
        bb = t.get_window_extent(fig.canvas.get_renderer())
        if bb.x0 < -0.5 or bb.y0 < -0.5 or bb.x1 > W + 0.5 or bb.y1 > H + 0.5:
            raise TitleOverflow(f"{what}: title leaves the image ({bb.x0:.0f}..{bb.x1:.0f} of {W:.0f} px, "
                                f"{bb.y0:.0f}..{bb.y1:.0f} of {H:.0f}): {t.get_text()!r}")


def _save(fig, out, what=None, tight=False):
    check_titles(fig, what or os.path.basename(out))
    if tight:
        fig.savefig(out, dpi=110, facecolor="white", bbox_inches="tight", pad_inches=0.15)
    else:
        fig.savefig(out, dpi=110, facecolor="white")
    plt.close(fig)


def _context(spec, meshes, manual=False):
    from robotics_harness.cad.verify import access_step, steps
    tri, col = _placed(spec, meshes), colours(spec)
    seq = steps(spec)
    tools = {}
    for a in ([] if manual else getattr(spec, "ACCESS", [])):   # the translucent tool path: for the bench kit only
        k = access_step(seq, a["at"])
        if k is not None:
            tools.setdefault(k, []).append(a["tool"])
    lo = np.min([t.bounds[0] for t in tri.values()], axis=0)
    hi = np.max([t.bounds[1] for t in tri.values()], axis=0)
    return dict(tri=tri, col=col, tools=tools, seq=seq, lift=max(15.0, 0.25 * float((hi - lo).max())))


def step_view(spec, st):
    """The camera for a step: the spec's STEP_VIEW, else VIEW; a step whose part comes from below is seen from below."""
    names = st["names"]
    views = getattr(spec, "STEP_VIEW", {})
    for key in (names, names[0], *names):
        if key in views:
            return views[key]
    elev, azim = getattr(spec, "VIEW", (25, -60))
    return (-abs(elev), azim) if approach_key(st) == "-Z" else (elev, azim)


def _see_through(spec, st):
    """The spec's SEE_THROUGH = {part or parts of a step: [placed parts drawn translucent in it]}."""
    names, tab = st["names"], getattr(spec, "SEE_THROUGH", {})
    for key in (names, names[0], *names):
        if key in tab:
            return tuple(tab[key])
    return ()


def _subassembly_mesh(spec, tri, names):
    """A SUBASSEMBLY's parts as one mesh and its one colour."""
    sub = subassembly(spec, names)
    return trimesh.util.concatenate([tri[n] for n in names]), PRINT_HEX.get(sub["colour"], sub["colour"])


def _step_panel(ax, spec, ctx, k, lang, number=True):
    """Step k: on the bench, only its bench parts (grey) and the moving body; in the machine, every part placed by
    the machine steps before it. A tuple of parts moves as one body, each in its colour, one arrow; a SUBASSEMBLY with a
    "colour" is one part in that colour. Returns the step's title (name, motion, tool)."""
    from robotics_harness.cad.verify import before_step
    seq = ctx["seq"]
    st = seq[k]
    names, d = st["names"], st["d"]
    tri, col = ctx["tri"], ctx["col"]
    view = step_view(spec, st)
    there = before_step(spec, seq, k)
    ghost = _see_through(spec, st)           # placed parts drawn translucent: they hide the part going in
    items = [{"mesh": tri[p], "color": PLACED, **({"alpha": 0.22, "edges": False} if p in ghost else {})} for p in there]
    lift = ctx["lift"]
    if st["bench"] is not None:          # a small sub-assembly: lift it by its own size
        b = [tri[p].bounds for p in list(there) + list(names)]
        lift = max(8.0, 0.6 * float((np.max([x[1] for x in b], axis=0) - np.min([x[0] for x in b], axis=0)).max()))
    sub = subassembly(spec, names)
    bodies = [_subassembly_mesh(spec, tri, names)] if sub and sub.get("colour") else [(tri[n], col[n]) for n in names]
    moving = []
    for m0, c in bodies:
        m = m0.copy()
        if d is not None:
            m.apply_translation(_lift_vec(st) * lift)
        moving.append(m)
        items.append({"mesh": m, "color": c})
    for tm in ctx["tools"].get(k, []):
        items.append({"mesh": tm, "color": TOOL[:3], "alpha": TOOL[3], "edges": False})
    proj = draw(ax, items, view)
    if d is not None:
        c0 = np.mean([m.bounds.mean(axis=0) for m in moving], axis=0)
        move_arrow(ax, proj, c0, c0 - _lift_vec(st) * lift * 0.8, bodies[0][1])   # a path: only its approach is drawn
    if number:
        badge(ax, k + 1)
    return step_title(st, spec, lang)


def _lift_vec(st):
    """Which way the moving part is drawn pulled out: the side its approach comes from."""
    k = approach_key(st)
    v = np.zeros(3)
    v["XYZ".index(k[1])] = 1.0 if k[0] == "+" else -1.0
    return st["d"] if st["d"] is not None and not st.get("path") else v


def assembly_steps(spec, meshes, out, lang="en", cols=3, panel=5.0):
    """One panel per ASSEMBLY step: what is already in place (grey), the part going in (colour, lifted out along its
    direction, arrow), the finger or tool that reaches it (red), and a title in words."""
    from robotics_harness.cad.verify import steps
    seq = steps(spec)
    if not seq:
        return None
    ctx = _context(spec, meshes)
    rows = -(-len(seq) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(panel * cols, panel * rows), squeeze=False)
    for k in range(len(seq)):
        ax = axes[k // cols][k % cols]
        put_title(fig, _step_panel(ax, spec, ctx, k, lang), ax=ax, width_px=fig.bbox.width / cols)
    for k in range(len(seq), rows * cols):
        axes[k // cols][k % cols].set_axis_off()
    fig.tight_layout()
    _save(fig, out)
    return out


def step_pictures(spec, meshes, outdir, lang="en", size=6.5, prefix="step", manual=False):
    """One large picture per ASSEMBLY step (kits and manual): <outdir>/<prefix>-01.png, ... Titles are wrapped to the
    picture and checked (TitleOverflow). manual=True leaves out the translucent tool paths (the title names the tool)."""
    from robotics_harness.cad.verify import steps
    seq = steps(spec)
    if not seq:
        return []
    ctx, paths = _context(spec, meshes, manual), []
    for k in range(len(seq)):
        fig, ax = plt.subplots(figsize=(size, size))
        title = _step_panel(ax, spec, ctx, k, lang)
        t = put_title(fig, title)
        fig.tight_layout(rect=(0, 0, 1, 1 - title_height(fig, t) - (TITLE_TOP_PX + 6) / fig.bbox.height))
        p = os.path.join(outdir, f"{prefix}-{k + 1:02d}.png")
        _save(fig, p)
        paths.append(p)
    return paths


def _letters(j):
    """a, b, ... z, then aa, ab ...: a sub-assembly's member letters (the chassis module group has 23 members)."""
    s = ""
    j += 1
    while j:
        j, r = divmod(j - 1, 26)
        s = chr(97 + r) + s
    return s


def exploded_steps(seq):
    """The machine steps of steps(spec) for the exploded view: [(k, names, d, numbers)], k counting the machine steps
    from 0 (the pull-out distance), numbers the step numbers as in assembly-steps.png (bench steps keep theirs, so
    the numbers skip them), a sub-assembly's members as 22a, 22b..."""
    out = []
    for i, st in enumerate(seq):
        if st["bench"] is not None:
            continue
        names = st["names"]
        nums = [f"{i + 1}" if len(names) == 1 else f"{i + 1}{_letters(j)}" for j in range(len(names))]
        out.append((len(out), names, st["d"], nums))
    return out


def exploded(spec, meshes, out, lang="en", view=None, size=(11, 8)):
    """Every part pulled out along the direction it goes in, by its step number, each named with a callout. Bench
    steps are left out (their jigs are not in the machine) but keep their numbers; a sub-assembly moves as one body,
    its members numbered 22a, 22b..."""
    from robotics_harness.cad.verify import steps
    seq = exploded_steps(steps(spec))
    tri, col = _placed(spec, meshes, bench=False), colours(spec)
    lo = np.min([t.bounds[0] for t in tri.values()], axis=0)
    hi = np.max([t.bounds[1] for t in tri.values()], axis=0)
    gap = 0.2 * float((hi - lo).max())
    items, anchors = [], []
    for k, names, d, nums in seq:
        sub = subassembly(spec, names)
        one = sub and sub.get("colour")          # a coloured SUBASSEMBLY is one part, numbered as its step
        members = [(_subassembly_mesh(spec, tri, names), nums[0].rstrip("abcdefghijklmnopqrstuvwxyz"), names[0])] \
            if one else [((tri[n], col[n]), num, n) for n, num in zip(names, nums)]
        for (m0, c), num, n in members:
            m = m0.copy()
            if d is not None:
                m.apply_translation(d * gap * (1 + 0.1 * k))
            items.append({"mesh": m, "color": c})
            anchors.append((num, n if not one else names, m.bounds.mean(axis=0)))
    view = view or getattr(spec, "VIEW", (25, -60))
    fig0, ax0 = plt.subplots()                       # a first pass only measures the drawing's extent
    draw(ax0, items, view)
    (bx0, bx1), (by0, by1) = ax0.get_xlim(), ax0.get_ylim()
    plt.close(fig0)
    aspect = (bx1 - bx0) / (by1 - by0)
    fig = plt.figure(figsize=(size[1] * aspect, size[1]))   # the axes are exactly the drawing; labels hang outside it
    ax = fig.add_axes([0, 0, 1, 1])
    proj = draw(ax, items, view)
    side_labels(ax, [(proj(p)[0], f"{num}  {step_name({'names': (n,) if isinstance(n, str) else tuple(n)}, spec, lang)}")
                     for num, n, p in anchors])
    _save(fig, out, tight=True)
    return out


def robot_render(spec, meshes, out, view=None, size=(9, 7)):
    """The whole robot as built, every printed part in its print colour (section 1 of the manual)."""
    tri, col = _placed(spec, meshes, bench=False), colours(spec)
    fig, ax = plt.subplots(figsize=size)
    draw(ax, [{"mesh": tri[n], "color": col[n]} for n in tri], view or getattr(spec, "VIEW", (25, -60)), smooth=True)
    fig.tight_layout()
    _save(fig, out)
    return out


def measure_sheet(spec, meshes, out, lang="en", cols=2):
    """One panel per MEASURE entry: the section through the part, a red dimension line, nominal ± tolerance."""
    items = getattr(spec, "MEASURE", [])
    if not items:
        return None
    tri, col = _placed(spec, meshes), colours(spec)
    cols = min(cols, len(items))
    rows = -(-len(items) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(6.5 * cols, 6.5 * rows), squeeze=False)
    txt = {"en": ("expected", "with the"), "es": ("debe dar", "con el")}[lang]
    tools = {"en": {}, "es": {"caliper": "calibre", "ruler": "regla"}}[lang]
    for k, mz in enumerate(items):
        ax = axes[k // cols][k % cols]
        o, nrm = np.asarray(mz["point"], float), np.asarray(mz["normal"], float)
        nrm /= np.linalg.norm(nrm)
        to2d = trimesh.geometry.plane_transform(origin=o, normal=nrm)
        for n, t in tri.items():
            s = t.section(plane_origin=o, plane_normal=nrm)
            if s is None:
                continue
            p2, _ = s.to_2D(to_2D=to2d)
            for poly in p2.polygons_full:
                ax.fill(*poly.exterior.xy, color=col[n], alpha=0.85, ec="#1a1a1a", lw=0.6)
                for h in poly.interiors:
                    ax.fill(*h.xy, color="white", ec="#1a1a1a", lw=0.6)
        a, b = (trimesh.transform_points([np.asarray(mz[q], float)], to2d)[0][:2] for q in ("from", "to"))
        # zoom on the measured feature, with enough around it to recognise where it is
        mid, span = (a + b) / 2, float(np.linalg.norm(b - a))
        half = max(3.0 * span, 10.0)
        ax.set_xlim(mid[0] - half, mid[0] + half)
        ax.set_ylim(mid[1] - half, mid[1] + half)
        # dimension line drawn beside the feature (extension lines), value written past its end
        u = (b - a) / max(span, 1e-9)
        nrm2 = np.array([-u[1], u[0]])
        off = nrm2 * 0.35 * half
        ax.plot(*np.array([a, a + off * 1.1]).T, color="#c0392b", lw=0.8)
        ax.plot(*np.array([b, b + off * 1.1]).T, color="#c0392b", lw=0.8)
        ax.annotate("", xy=b + off, xytext=a + off,
                    arrowprops=dict(arrowstyle="<|-|>", color="#c0392b", lw=2, mutation_scale=18, shrinkA=0, shrinkB=0))
        tool = tools.get(mz.get("tool", "caliper"), mz.get("tool", "caliper"))
        ax.annotate(f"{mz['nominal']:g} ± {mz.get('tol', 0.1):g} mm", xy=mid + off, xytext=mid + off * 1.6,
                    color="#c0392b", fontsize=FONT + 4, fontweight="bold", ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#c0392b", lw=1))
        ax.set_title(f"{k + 1}. {mz.get('what_' + lang, mz['what'])}\n{txt[0]} {mz['nominal']:g} mm, {txt[1]} {tool}",
                     fontsize=FONT + 1)
        ax.set_aspect("equal")
        ax.set_axis_off()
    for k in range(len(items), rows * cols):
        axes[k // cols][k % cols].set_axis_off()
    fig.tight_layout()
    fig.savefig(out, dpi=110, facecolor="white")
    plt.close(fig)
    return out


if __name__ == "__main__":
    import argparse
    import sys
    from robotics_harness.cad.verify import load_meshes, load_spec
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("outdir")
    ap.add_argument("--lang", default="en", choices=sorted(WORDS))
    args = ap.parse_args()
    spec = load_spec(args.spec)
    meshes = load_meshes(spec, args.spec)
    os.makedirs(args.outdir, exist_ok=True)
    sfx = "" if args.lang == "en" else f"-{args.lang}"
    for f in (assembly_steps(spec, meshes, os.path.join(args.outdir, f"assembly-steps{sfx}.png"), args.lang),
              exploded(spec, meshes, os.path.join(args.outdir, f"exploded{sfx}.png"), args.lang),
              measure_sheet(spec, meshes, os.path.join(args.outdir, f"measure{sfx}.png"), args.lang)):
        if f:
            print(f)
