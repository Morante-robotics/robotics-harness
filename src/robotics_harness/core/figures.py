"""House style for the project's diagrams: one look for every figure, made from the CAD meshes.

Every diagram (assembly steps, exploded views, measurement drawings) is drawn with these functions, so they all look
alike: the same colour for the same kind of part in every figure, parts already in place in light grey, the part
that moves in colour with an arrow, black outlines where faces meet (like a hand-drawn assembly sheet), large labels.

Why not matplotlib's 3D axes: they sort each part as one block, so a part behind another is often drawn on top of it. Here every triangle of every part is projected and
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
Labels are English (the kits and the manual are). Spec fields used besides cad_verify's:
LABELS = {"en": {"idler1": "idler 1"}},
PRINT_COLOUR = {"base": "blue", "body": "red", "crank-1": "yellow"} (the colour of the filament each printed part is
made of: it is drawn in that colour; bought parts are dark grey, parts already in place light grey; without it kinds
get palette colours), SUBASSEMBLY = {("a", "b", ...): {"en": "spine assembly", "how_en": "lower it into the base",
"colour": "yellow"}} (a step that moves several parts: named as one; with "colour" drawn as one part in that colour,
and "steps_from" names the part whose bench steps it gathers), ACCESS[...]["tool_en"] = "2 mm hex key" (named in the
step's title; the translucent tool path is drawn only outside manual mode), WIRING = {"plus": "strip"} (which end of
the cell stack is + : "strip" or "springs"; absent: «check with a multimeter»),
VIEW = (elev, azim), STEP_VIEW = {"part": (elev, azim)}, MEASURE = [{"what": "tongue width", "point": p, "normal": n,
"from": p1, "to": p2, "nominal": 2.0, "tol": 0.1, "tool": "caliper"}] ("point", "normal", "from", "to" draw the section
and its dimension line; without them the panel names what to measure and its value only), PARTS[...]["label"] =
"M3×12 socket head".
"""
import os
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import trimesh  # noqa: E402
from matplotlib import patheffects  # noqa: E402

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
}
# Where a part comes from, in the robot's frame (x right, y back, z up, forward = -Y), and where a slide goes
FROM_SIDE = {
    "en": {"+Z": "from above", "-Z": "from below", "+X": "from the right side", "-X": "from the left side",
           "+Y": "from the back", "-Y": "from the front"},
}
SLIDE_TO = {  # the direction of a move (not the side it comes from)
    "en": {"+Z": "up", "-Z": "down", "+X": "to the right", "-X": "to the left", "+Y": "back", "-Y": "forward"},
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
}
_OPP = {"up": "down", "down": "up", "toward": "away", "away": "toward", "left": "right", "right": "left"}


def bench_words(d, spec, lang):
    """A bench step's move as seen on the bench, or None (no pose given: use direction_words).
    spec.BENCH_POSE (optional) says where each model axis points on the bench: {"+X": "up", "+Z": "toward", ...} with
    up / down / toward (you) / away / left / right; the opposite axis is derived. A part that comes in from d moves
    along -d, so «in from +X» with +X up reads «down»."""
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
    slides = [w["slide"].format(n=_num(float(np.linalg.norm(m))), d=SLIDE_TO[lang][_key(m)])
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


def rasterize(tri, rgb, ids, z, col, idb, gx, gy):
    """Z-buffer for screen triangles. tri (n, 3, 3): x, y in pixels, depth (larger = nearer the eye); rgb (n, 3), ids (n,).
    z (h*w), col (h*w, 3), idb (h*w) are updated in place; a pixel takes a triangle only where its centre is inside."""
    if not len(tri):
        return
    x, y = tri[:, :, 0], tri[:, :, 1]
    x0 = np.clip(np.ceil(x.min(1) - 0.5), 0, gx).astype(np.int64)
    x1 = np.clip(np.floor(x.max(1) - 0.5), -1, gx - 1).astype(np.int64)
    y0 = np.clip(np.ceil(y.min(1) - 0.5), 0, gy).astype(np.int64)
    y1 = np.clip(np.floor(y.max(1) - 0.5), -1, gy - 1).astype(np.int64)
    area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
    keep = (x1 >= x0) & (y1 >= y0) & (np.abs(area) > 1e-9)
    sel = np.nonzero(keep)[0]
    w = (x1 - x0 + 1)[sel]
    count = w * (y1 - y0 + 1)[sel]
    start = 0
    total = np.cumsum(count)
    while start < len(sel):                       # in chunks, so memory stays flat
        done = total[start - 1] if start else 0
        end = max(start + 1, int(np.searchsorted(total, done + 1_500_000, side="right")))
        t, n, ww = sel[start:end], count[start:end], w[start:end]
        owner = np.repeat(np.arange(len(t)), n)
        k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
        px = x0[t][owner] + k % ww[owner]
        py = y0[t][owner] + k // ww[owner]
        i = t[owner]
        cx, cy = px + 0.5, py + 0.5
        w1 = ((cx - x[i, 0]) * (y[i, 2] - y[i, 0]) - (x[i, 2] - x[i, 0]) * (cy - y[i, 0])) / area[i]
        w2 = ((x[i, 1] - x[i, 0]) * (cy - y[i, 0]) - (cx - x[i, 0]) * (y[i, 1] - y[i, 0])) / area[i]
        inside = (w1 >= -1e-6) & (w2 >= -1e-6) & (w1 + w2 <= 1 + 1e-6)
        i, px, py, w1, w2 = i[inside], px[inside], py[inside], w1[inside], w2[inside]
        d = tri[i, 0, 2] * (1 - w1 - w2) + tri[i, 1, 2] * w1 + tri[i, 2, 2] * w2
        pix = py * gx + px
        np.maximum.at(z, pix, d)
        win = d >= z[pix]
        col[pix[win]] = rgb[i[win]]
        idb[pix[win]] = ids[i[win]]
        start = end


class Frame:
    """The pixel grid of a picture: screen coordinates (mm) of the window -> pixels, row 0 at the bottom."""

    def __init__(self, window, px):
        self.window = window
        x0, x1, y0, y1 = window
        self.s = px / max(x1 - x0, y1 - y0)
        self.w, self.h = max(1, int(round((x1 - x0) * self.s))), max(1, int(round((y1 - y0) * self.s)))

    def buffers(self):
        n = self.w * self.h
        return np.full(n, -np.inf), np.ones((n, 3)), np.full(n, -1)

    def add(self, buf, items, R, light, edge_angle=30.0, smooth=False):
        """Rasterize items' front faces into buffers (ids = index in items)."""
        L = np.asarray(light, float) @ R
        L /= np.linalg.norm(L)
        for j, it in enumerate(items):
            m = it["mesh"]
            front = m.face_normals @ R[2] > 0
            p = m.triangles[front] @ R.T
            p[:, :, 0] = (p[:, :, 0] - self.window[0]) * self.s
            p[:, :, 1] = (p[:, :, 1] - self.window[2]) * self.s
            ns = _smooth_normals(m, edge_angle) if smooth else m.face_normals
            shade = 0.55 + 0.45 * np.clip((ns[front] @ R.T) @ L, 0, 1)
            rgb = np.array(matplotlib.colors.to_rgb(it["color"]))
            c = np.clip(rgb[None, :] * shade[:, None] + (1 - shade[:, None]) * 0.15, 0, 1)
            rasterize(p, c, np.full(len(c), j), *buf, self.w, self.h)

    def edges(self, buf, m, R, edge_angle=30.0, grey=0.1, width=1, behind=None):
        """Sharp edges and silhouettes of a mesh, drawn where nothing is in front of them."""
        z, col, _ = buf
        fa, ea = m.face_adjacency, m.face_adjacency_edges
        f = m.face_normals[fa] @ R[2]
        keep = (m.face_adjacency_angles > np.radians(edge_angle)) & ((f[:, 0] > 0) | (f[:, 1] > 0))
        keep |= (f[:, 0] > 0) != (f[:, 1] > 0)
        e = m.vertices[ea[keep]] @ R.T
        if not len(e):
            return
        e[:, :, 0] = (e[:, :, 0] - self.window[0]) * self.s
        e[:, :, 1] = (e[:, :, 1] - self.window[2]) * self.s
        n = np.ceil(np.hypot(*(e[:, 1, :2] - e[:, 0, :2]).T) * 1.5).astype(np.int64) + 1
        owner = np.repeat(np.arange(len(e)), n)
        t = (np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)) / np.maximum(n - 1, 1)[owner]
        p = e[owner, 0] * (1 - t[:, None]) + e[owner, 1] * t[:, None]
        slack = 1.5 / self.s + 0.15                      # mm: an edge lies on the faces it borders
        for dx in range(width + 1):
            for dy in range(width + 1):
                px, py = np.floor(p[:, 0] - 0.5 + dx * 0.9).astype(int), np.floor(p[:, 1] - 0.5 + dy * 0.9).astype(int)
                ok = (px >= 0) & (px < self.w) & (py >= 0) & (py < self.h)
                pix = py[ok] * self.w + px[ok]
                vis = p[ok, 2] + slack >= (z if behind is None else behind)[pix]
                col[pix[vis]] = grey

    def show(self, ax, col):
        ax.imshow(col.reshape(self.h, self.w, 3), extent=self.window, origin="lower", interpolation="antialiased",
                  zorder=0)
        ax.set_xlim(self.window[0], self.window[1])
        ax.set_ylim(self.window[2], self.window[3])
        ax.set_aspect("equal")
        ax.set_axis_off()


def window_of(items, R, pad=0.06):
    pts = np.concatenate([it["mesh"].vertices @ R.T[:, :2] for it in items])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    p = pad * (hi - lo).max()
    return (lo[0] - p, hi[0] + p, lo[1] - p, hi[1] + p)


def draw(ax, items, view=(25, -60), edge_angle=30.0, light=(0.3, 0.4, 1.0), smooth=False, window=None, px=1400):
    """Draw meshes with per-pixel depth (nothing shows through anything) and visible outlines. An item with alpha < 1
    is a see-through part: its nearest face is blended over what is behind it, its outline drawn pale. Returns
    proj(points) -> 2D for annotations."""
    R = camera(*view)
    f = Frame(window or window_of(items, R), px)
    solid = [it for it in items if it.get("alpha", 1.0) >= 1]
    ghost = [it for it in items if it.get("alpha", 1.0) < 1]
    buf = f.buffers()
    f.add(buf, solid, R, light, edge_angle, smooth)
    for it in solid:
        if it.get("edges", True):
            f.edges(buf, it["mesh"], R, edge_angle)
    for it in ghost:
        over = f.buffers()
        f.add(over, [it], R, light, edge_angle, smooth)
        on = (over[2] >= 0) & (over[0] >= buf[0])
        a = it.get("alpha", 1.0)
        buf[1][on] = buf[1][on] * (1 - a) + over[1][on] * a
        if it.get("edges", True):
            f.edges(buf, it["mesh"], R, edge_angle, grey=0.62, width=0, behind=buf[0])
    f.show(ax, buf[1])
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


GO = "#009e3d"          # the arrow and the place where the new part ends: no printed part has this colour
HALO = [patheffects.withStroke(linewidth=4, foreground="white")]
COMPASS = {"en": (("FRONT", (0, -1, 0)), ("RIGHT", (1, 0, 0)), ("UP", (0, 0, 1)))}
LEGEND = {"en": "green shape: where it ends · green arrow: its way in"}


def _waypoints(st, size):
    """Offsets from the final place that the moving body is drawn along, start first, last (0,0,0). The first leg is
    stretched so the part is drawn clear of its place; a leg under 0.5 mm is left out, a short one drawn longer."""
    lift, least = size
    if st.get("moves"):                                    # a rotation path: drawn as its main approach
        return [_lift_vec(st) * lift, np.zeros(3)]
    path = st.get("path")
    if not path:
        return [_lift_vec(st) * lift, np.zeros(3)]
    legs = [np.asarray(m, float) for m in path if np.linalg.norm(m) >= 0.5] or [path[-1]]
    out = [np.zeros(3)]
    for i in range(len(legs) - 1, -1, -1):
        m = legs[i]
        n = float(np.linalg.norm(m))
        drawn = max(n, lift if i == 0 else least)
        out.insert(0, out[0] - m / n * drawn)
    return out


def _clusters(meshes, leg):
    """The separate places a moving body goes to (two screws, two LEDs): [(centre, half its length along leg)]. Its
    connected pieces are grouped when their boxes are under 3 mm apart; more than three groups, or one: one arrow."""
    u = leg / max(float(np.linalg.norm(leg)), 1e-9)
    boxes = []
    for m in meshes:
        for c in (m.split(only_watertight=False) if len(m.faces) < 20000 else [m]):
            box = c.bounds.copy()
            for other in [b for b in boxes if np.all(box[0] - b[1] < 3.0) and np.all(b[0] - box[1] < 3.0)]:
                box = np.array([np.minimum(box[0], other[0]), np.maximum(box[1], other[1])])
                boxes = [b for b in boxes if b is not other]
            boxes.append(box)
    if not 2 <= len(boxes) <= 3:
        lo = np.min([m.bounds[0] for m in meshes], axis=0)
        hi = np.max([m.bounds[1] for m in meshes], axis=0)
        boxes = [np.array([lo, hi])]
    return [(b.mean(axis=0), u * 0.5 * float(np.abs(u) @ (b[1] - b[0]))) for b in boxes]


def _visible(spec, view, approach, target, there, tri, px=260):
    """How much of the moving body's final place the camera sees: (share seen, {placed part: share it hides})."""
    R = camera(*view)
    items = [{"mesh": tri[p], "color": PLACED} for p in there]
    f = Frame(window_of([{"mesh": m} for m in target], R, pad=0.1), px)
    t = f.buffers()
    f.add(t, [{"mesh": m, "color": GO} for m in target], R, (0, 0, 1))
    b = f.buffers()
    f.add(b, items, R, (0, 0, 1))
    on = t[2] >= 0
    n = max(1, int(on.sum()))
    hid = on & (b[0] > t[0] + 0.6)
    who = np.bincount(b[2][hid], minlength=len(there)) / n
    return 1 - hid.sum() / n, {p: float(who[i]) for i, p in enumerate(there)}


def _choose_view(spec, st, approach, target, there, tri):
    """The step's camera: the spec's STEP_VIEW when given; else the usual one unless the place the part goes to is
    hidden or its way in comes from the far side; then the candidate that shows most of both."""
    names = st["names"]
    views = getattr(spec, "STEP_VIEW", {})
    for key in (names, names[0], *names):
        if key in views:
            return views[key]
    base = step_view(spec, st)
    if not there or st["d"] is None:
        return base
    face = lambda v: float(camera(*v)[2] @ approach)  # noqa: E731
    seen = _visible(spec, base, approach, target, there, tri)[0]
    if seen >= 0.6 and face(base) >= 0.15:
        return base
    elevs = (base[0], -55, -35) if base[0] < 0 else (base[0], 45, 65)
    best = (seen + 0.5 * face(base), base)
    for e in elevs:
        for a in (-60, -120, -30, -150, 30, 150, 60, 120):
            if face((e, a)) < 0.15:
                continue
            turn = abs((a - base[1] + 180) % 360 - 180) / 180 + abs(e - base[0]) / 90
            score = _visible(spec, (e, a), approach, target, there, tri)[0] + 0.5 * face((e, a)) - 0.15 * turn
            if score > best[0] + 0.05:
                best = (score, (e, a))
    return best[1]


def _step_panel(ax, spec, ctx, k, lang, number=True, key_ax=None, search=True, px=1400):
    """Step k: on the bench, only its bench parts (grey) and the moving body; in the machine, every part placed by
    the machine steps before it. A tuple of parts moves as one body, each in its colour; a SUBASSEMBLY with a
    "colour" is one part in that colour. The body is drawn at the start of its way, a green arrow follows the whole
    way (every leg of a path), a green shape marks where it ends, and the picture is framed on that. A placed part
    that hides the place is drawn see-through. key_ax: a strip for the robot's directions. Returns the step's title."""
    from robotics_harness.cad.verify import before_step
    seq = ctx["seq"]
    st = seq[k]
    names, d = st["names"], st["d"]
    tri, col = ctx["tri"], ctx["col"]
    there = list(before_step(spec, seq, k))
    sub = subassembly(spec, names)
    bodies = [_subassembly_mesh(spec, tri, names)] if sub and sub.get("colour") else [(tri[n], col[n]) for n in names]
    final = [m for m, _ in bodies]
    lo = np.min([m.bounds[0] for m in final], axis=0)
    hi = np.max([m.bounds[1] for m in final], axis=0)
    scene = [tri[p].bounds for p in there] + [np.array([lo, hi])]
    extent = float((np.max([x[1] for x in scene], axis=0) - np.min([x[0] for x in scene], axis=0)).max())
    if d is not None:
        v = _lift_vec(st) / np.linalg.norm(_lift_vec(st))
        along = float(np.abs(v) @ (hi - lo))              # the body's own length on its way in
        lift = float(np.clip(2 * along + 8.0, 18.0, max(20.0, 0.45 * extent)))
        way = _waypoints(st, (lift, 0.35 * lift))
    else:
        v, way = np.array([0, 0, 1.0]), [np.zeros(3)]
    # search: pick the camera and the see-through parts by what can be seen (seconds a step: not for check «access»'s sheet)
    view = _choose_view(spec, st, v, final, there, tri) if search else step_view(spec, st)
    seen, hides = _visible(spec, view, v, final, there, tri) if search and there else (1.0, {})
    ghost = set(_see_through(spec, st))
    if seen < 0.6:
        ghost |= {p for p, share in hides.items() if share > 0.12}
    if search and d is not None and there:       # the body where it is drawn must be seen too
        start = [m.copy() for m in final]
        for m in start:
            m.apply_translation(way[0])
        seen0, hides0 = _visible(spec, view, v, start, there, tri)
        if seen0 < 0.6:
            ghost |= {p for p, share in hides0.items() if share > 0.12}
    items = [{"mesh": tri[p], "color": PLACED, **({"alpha": 0.25} if p in ghost else {})} for p in there]
    moving = []
    for m0, c in bodies:
        m = m0.copy()
        m.apply_translation(way[0])
        moving.append(m)
        items.append({"mesh": m, "color": c})
    tools = [{"mesh": tm, "color": TOOL[:3], "alpha": TOOL[3], "edges": False} for tm in ctx["tools"].get(k, [])]
    items += tools
    R = camera(*view)
    # framed on the part, its way and its place; never so close that the surroundings are lost
    pts = np.concatenate([m.vertices for m in final] + [m.vertices for m in moving]) @ R.T[:, :2]
    plo, phi = pts.min(axis=0), pts.max(axis=0)
    full = window_of(items, R)
    # from below the faces are flat and alike: more of the surroundings, or there is nothing to tell the place by
    side = max((phi - plo).max() * 1.3, (0.75 if view[0] < 0 else 0.42) * max(full[1] - full[0], full[3] - full[2]))
    mid = 0.5 * (plo + phi)
    win = (mid[0] - side / 2, mid[0] + side / 2, mid[1] - side / 2, mid[1] + side / 2)
    if d is None:
        win = window_of(items, R)
    below = view[0] < 0
    proj = draw(ax, items, view, window=win, px=px, light=(0.3, -0.4, -0.6) if below else (0.3, 0.4, 1.0))
    if d is not None:
        # where it ends: a green tint and outline, on top of everything, left out where the part itself is drawn
        f = Frame(win, px)
        end, now = f.buffers(), f.buffers()
        f.add(end, [{"mesh": m, "color": GO} for m in final], R, (0, 0, 1))
        f.add(now, [{"mesh": m, "color": GO} for m in moving], R, (0, 0, 1))
        on = (end[2] >= 0).reshape(f.h, f.w)
        inner = on.copy()
        for _ in range(4):
            inner[1:] &= inner[:-1].copy()
            inner[:-1] &= inner[1:].copy()
            inner[:, 1:] &= inner[:, :-1].copy()
            inner[:, :-1] &= inner[:, 1:].copy()
        free = (now[2] < 0).reshape(f.h, f.w)
        layer = np.zeros((f.h, f.w, 4))
        layer[on & free] = (*matplotlib.colors.to_rgb(GO), 0.30)
        layer[on & ~inner & free] = (*matplotlib.colors.to_rgb(GO), 1.0)
        ax.imshow(layer, extent=win, origin="lower", interpolation="antialiased", zorder=1)
        ax.set_xlim(win[0], win[1])
        ax.set_ylim(win[2], win[3])
        for c1, half in _clusters(final, way[1] - way[0]):        # an arrow for each place, not one between them
            line = proj(np.array([c1 + w for w in way]))
            step = line[1] - line[0]                                # from the body's front face, not from inside it
            long = float(np.linalg.norm(step))
            ahead = float(np.linalg.norm(proj(half) - proj((0, 0, 0))))
            if long > 0:
                line[0] = line[0] + step / long * min(ahead, 0.45 * long)
            line[-1] = line[-1] - 0.06 * (line[-1] - line[-2])
            if len(line) > 2:
                ax.plot(*line[:-1].T, color=GO, lw=4, solid_capstyle="round", solid_joinstyle="round", zorder=3,
                        path_effects=[patheffects.withStroke(linewidth=8, foreground="white")])
            ax.annotate("", xy=line[-1], xytext=line[-2], zorder=4,
                        arrowprops=dict(arrowstyle="-|>", color=GO, lw=4, mutation_scale=30, shrinkA=0, shrinkB=0,
                                        path_effects=[patheffects.withStroke(linewidth=8, foreground="white")]))
    if key_ax is not None:
        _compass(key_ax, R, lang, d is not None)
    if number:
        badge(ax, k + 1)
    return step_title(st, spec, lang)


def _compass(ax, R, lang, moving=True):
    """Which way the robot's front, right and up point in this picture, and what green means."""
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 16)
    ax.set_axis_off()
    for i, (name, axis) in enumerate(COMPASS[lang]):
        x, y = 8 + 17 * i, 9.5
        v = R[:2] @ np.asarray(axis, float)
        n = float(np.linalg.norm(v))
        if n > 0.2:
            u = v / n * 5.0
            ax.annotate("", xy=(x + u[0], y + u[1]), xytext=(x - u[0], y - u[1]),
                        arrowprops=dict(arrowstyle="-|>", color="#1a1a1a", lw=2, mutation_scale=14))
        else:
            ax.text(x, y, "•" if R[2] @ axis > 0 else "×", ha="center", va="center", fontsize=FONT + 6)
        ax.text(x, 1.2, name, ha="center", va="center", fontsize=FONT - 2, fontweight="bold")
    if moving:
        ax.text(99, 8, LEGEND[lang].replace(" · ", "\n"), ha="right", va="center", fontsize=FONT - 1, color=GO)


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
        put_title(fig, _step_panel(ax, spec, ctx, k, lang, search=False, px=700), ax=ax, width_px=fig.bbox.width / cols)
    for k in range(len(seq), rows * cols):
        axes[k // cols][k % cols].set_axis_off()
    fig.tight_layout()
    _save(fig, out)
    return out


def step_pictures(spec, meshes, outdir, lang="en", size=6.5, prefix="step", manual=False, only=None):
    """One large picture per ASSEMBLY step (kits and manual): <outdir>/<prefix>-01.png, ... A kit's picture carries its
    number and title (wrapped and checked, TitleOverflow) and the tool path; manual=True leaves them out (the page says
    number, title and tool) and adds a strip with the robot's directions. only: step numbers to draw (the others are
    taken as they are)."""
    from robotics_harness.cad.verify import steps
    seq = steps(spec)
    if not seq:
        return []
    ctx, paths = _context(spec, meshes, manual), []
    for k in range(len(seq)):
        p = os.path.join(outdir, f"{prefix}-{k + 1:02d}.png")
        paths.append(p)
        if only and k + 1 not in only:
            continue
        fig = plt.figure(figsize=(size, size * 1.1))
        ax = fig.add_axes([0.0, 0.1 / 1.1, 1.0, 1.0 / 1.1])
        key = fig.add_axes([0.0, 0.0, 1.0, 0.1 / 1.1])
        title = _step_panel(ax, spec, ctx, k, lang, number=not manual, key_ax=key)
        if not manual:
            t = put_title(fig, title)
            top = 1 - title_height(fig, t) - (TITLE_TOP_PX + 6) / fig.bbox.height
            ax.set_position([0.0, 0.1 / 1.1, 1.0, top - 0.1 / 1.1])
        _save(fig, p)
    return paths


def parts_sheet(spec, meshes, out, entries, cols=3, panel=2.6):
    """One small picture per kind of part with the name the text uses: entries = [(part or [parts], name)] or
    [(part, name, [elev, azim])]."""
    tri, col = _placed(spec, meshes, bench=False), colours(spec)
    rows = -(-len(entries) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(panel * cols, panel * 1.12 * rows), squeeze=False)
    for ax in axes.flat:
        ax.set_axis_off()
    for k, e in enumerate(entries):
        ax = axes[k // cols][k % cols]
        parts = [e[0]] if isinstance(e[0], str) else e[0]
        draw(ax, [{"mesh": tri[n], "color": col[n]} for n in parts],
             tuple(e[2]) if len(e) > 2 else getattr(spec, "VIEW", (25, -60)), px=500)
        ax.set_anchor("S")
        put_title(fig, e[1], fontsize=FONT, ax=ax, width_px=fig.bbox.width / cols)
    fig.tight_layout()
    _save(fig, out)
    return out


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
    txt = ("expected", "with the")
    tools = {}
    for k, mz in enumerate(items):
        ax = axes[k // cols][k % cols]
        tool = tools.get(mz.get("tool", "caliper"), mz.get("tool", "caliper"))
        title = f"{k + 1}. {mz.get('what_' + lang, mz['what'])}\n{txt[0]} {mz['nominal']:g} mm, {txt[1]} {tool}"
        if not all(q in mz for q in ("point", "normal", "from", "to")):
            # no geometry given: the value alone, so the sheet still lists every measurement
            ax.text(0.5, 0.5, f"{mz['nominal']:g} ± {mz.get('tol', 0.1):g} mm", transform=ax.transAxes,
                    color="#c0392b", fontsize=FONT + 6, fontweight="bold", ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#c0392b", lw=1))
            ax.set_title(title, fontsize=FONT + 1)
            ax.set_axis_off()
            continue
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
        ax.annotate(f"{mz['nominal']:g} ± {mz.get('tol', 0.1):g} mm", xy=mid + off, xytext=mid + off * 1.6,
                    color="#c0392b", fontsize=FONT + 4, fontweight="bold", ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="#c0392b", lw=1))
        ax.set_title(title, fontsize=FONT + 1)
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
    from robotics_harness.cad.verify import load_meshes, load_spec
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("outdir")
    args = ap.parse_args()
    spec = load_spec(args.spec)
    meshes = load_meshes(spec, args.spec)
    os.makedirs(args.outdir, exist_ok=True)
    for f in (assembly_steps(spec, meshes, os.path.join(args.outdir, "assembly-steps.png")),
              exploded(spec, meshes, os.path.join(args.outdir, "exploded.png")),
              measure_sheet(spec, meshes, os.path.join(args.outdir, "measure.png"))):
        if f:
            print(f)
