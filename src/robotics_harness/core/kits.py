"""Workshop kit: everything the owner needs at the bench for one print-and-assemble step, in one HTML page.

Made before every print that the owner will assemble or measure, from the design's cad_verify spec (parts, assembly
order, fasteners, marks, measurements) plus a short notes file the documenter writes. Kits live in the repo, in
English: the assembly manual under kits/assembly-manual/ (its PNGs linked; GitHub Pages serves it when the repo turns
it on); a step kit (a coupon, a test) in the private folder, as one file (--embed), until its build-log entry is written. The page always has the
same sections, so nothing has to be asked for again:

  1. What this tests        what this print is for, and what result means it works
  2. What to print          each plate: what it is for, grams, hours; and what not to print yet
  3. What you need          every printed part (also those from earlier plates) and every screw, pin and nut with its
                            exact size and count, from the spec; the tools
  4. Assembly               one big picture per step (`core/figures.py`), what to do and how to know it is right,
                            the alignment marks of that step
  5. Measure                a drawing per measurement: where the caliper goes, the expected value and tolerance
  6. What to film           shots and angles for the build log

Anything the notes leave out shows as a red MISSING line instead of disappearing, so a missing piece is seen before
the kit reaches the bench.

Kits and the manual are in English (LANG): the page's fixed text, the notes and the spec's English names.

Notes file (JSON, English), all keys optional:
    {"title": "...", "tests": "...", "works_if": "...",
     "print": [{"plate": "print/x.3mf", "what_for": "...", "grams": 12, "hours": 1.5, "image": "plate.png"}],
     "not_yet": ["..."], "tools": ["1.5 mm hex key", "caliper"],
     "earlier_parts": ["red fork from plate legs-forks-v1"],
     "steps": {"<part name>": "what to do"}, "check": {"<part name>": "how to know it is right"},
     "record": ["..."], "bench": {"+X": "up", "+Z": "toward"},
     "when": {"<MEASURE what>": "when it is measured"}}
Optional extras (not MISSING when absent): "decisions": ["..."] under section 1; "extra": [{"title": "...",
"items": ["..."]}] after section 2 (cleaning, what not to do); "hardware_note": ["..."] under the hardware table
(stand-ins, what is not needed yet); "glossary": {"term": "meaning"} at the end (a list of [term, meaning] pairs
works too).
Coupon kits (a spec with no ASSEMBLY): "test_steps": [{"title": "...", "image": "file in the kit's folder", "do": "...",
"pass": "...", "n": "optional circle label"}] fill section 4 instead of the spec's steps, and "measure": ["..."] section 5 instead of MEASURE.
"bench": where the model axes point on the bench (up/down/toward/away/left/right; the spec's BENCH_POSE does the same
and wins): a bench step then reads «on the bench: down» instead of «in from the +X side». MEASURE's "when" is shown
per measurement (when_en, or notes "when", or the "when" as given); none: a MISSING line.
Manual mode (--manual; --name other.html names the page): the same pictures and notes, but for the public: an assembly
MANUAL of the whole robot,
manual.html in the output folder. Sections: 1 What you build (one render of the whole robot, notes "what"), 2 What to
print (every plate of print/<robot>/*.3mf with its plate PNG from print/<robot>/images/, grams and hours from notes
"print"), 3 What you need (printed parts, the spec's hardware table with a link to hardware.md for where to buy,
tools), 4 Assembly (every step: title = the part's name and its motion in plain words, the tool; the picture, the spec's
step note or notes "steps", the alignment mark), 5 Wiring (notes "wiring": the project's figure), 6 First run (notes "first_run"),
Glossary (built in, plus notes "glossary"). No «what this tests», «works if», «measure» or «what to film». A notes key
the manual needs and the notes lack shows as MISSING. The tool paths (translucent pink) are left out of the pictures; the
tool is named in the step's title (ACCESS "tool_en"). Needs: --print-dir (default print/<robot>, harness.toml [project] robot).
    New notes keys (manual mode only): "what" (paragraph for section 1), "first_run" (list of strings, or one string),
    "glossary" ({"term": "meaning"}, added to the built-in ones), "title" (page title, as before), "extra" and "hardware_note"
    (a block: {"title", "text", "image", "items", "steps", "check",
    "stop"}), "hardware_note" (as in a kit), "hardware_extra" (list of rows with no count, e.g. «hook-up wire, thin»), "check" (the ✓ line of a step);
    per plate in "print": "plate" (file name), "what_for", "grams", "hours" (a number of hours, or a string shown as given
    like «1 h 03»; "image" is not needed: the PNG is found by the plate's name).
    For a plainer page (all optional): "names" {part: the one name the text uses}, "titles" {step: title} and "marks"
    {step: line} replacing the spec's, "views" {step: [elev, azim]} and "see_through" {step: [parts]} for a step's
    picture, "how_to_read" [lines], "parts_sheet" [[part or parts, name, [elev, azim]?]], "parts" [{"title", "blocks"}]
    (own sections before the assembly, e.g. electronics; with it there is no separate wiring section), "before"
    {step: block} shown above a step, "appendix" [blocks], "table_head", "parts_list": false, "exploded": false,
    "bench_line": false, "builtin_glossary": false. A step's or check's text may be a list of lines. --only 7,20 redraws
    just those pictures while working.
    The hardware table sums the spec's hardware parts by name: PARTS[n]["hw"] = {"en": [[count, name], ...]}
    gives a part's rows ([] for a part of another one, like the motor's shaft); without it the part counts once under its
    label_en / label. MARK_TEXT = {"en": {part: text}} in the spec is the builder's text of a MARKS line
    (no axis names); without it the MARKS text is shown.
    rh kit <spec.py> <out dir> --manual --notes notes.json [--print-dir print/<robot>]

Spec fields used (see `rh rules checks` and figures.py): PARTS (with "label" for hardware, e.g. "M2×6 Allen"),
ASSEMBLY, ACCESS, MARKS, MEASURE, LABELS["en"] (part names; without them the file names are used), PRINT_COLOUR,
SUBASSEMBLY, WIRING (figures.py docstring).

    rh kit <spec.py> <private>/kits/<NN-step> --notes <private>/kits/<NN-step>/notes.json --embed
    → <out dir>/kit.html plus the PNGs (linked; --embed puts them inside the page, one file to send)
"""
import argparse
import base64
import collections
import html
import json
import os
import sys
import zipfile

import robotics_harness.core.figures as figures  # noqa: E402
from robotics_harness.cad.verify import load_meshes, load_spec  # noqa: E402
from robotics_harness.core import config  # noqa: E402

def hardware_url(repo=None, branch=None):
    """The bought parts' list, hardware.md, on GitHub: [project] repo is the repo's URL (then
    <repo>/blob/<branch>/hardware.md) or, for a project in a subfolder, that folder's …/tree/<branch>/<folder> URL;
    no repo: the local file, relative to a kit's folder."""
    repo = (config.get("project", "repo", "") if repo is None else repo).rstrip("/")
    branch = branch or config.get("project", "branch", "main") or "main"
    if not repo:
        return "../../hardware.md"
    if "/tree/" in repo:
        return repo.replace("/tree/", "/blob/", 1) + "/hardware.md"
    return f"{repo}/blob/{branch}/hardware.md"


HARDWARE_URL = hardware_url()

CSS = """body{font:17px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;max-width:760px;padding:16px;color:#1a1a1a;
background:#fff}h1{font-size:1.5em;margin:.2em 0}h2{font-size:1.2em;border-bottom:2px solid #1a1a1a;margin-top:1.6em}
img{width:100%;height:auto;border:1px solid #ddd;border-radius:6px}table{border-collapse:collapse;width:100%}
td,th{border-bottom:1px solid #ddd;padding:6px 4px;text-align:left;vertical-align:top}.missing{color:#c0392b;
font-weight:bold}.step{border:1px solid #ccc;border-radius:8px;padding:10px;margin:14px 0}.n{display:inline-block;
background:#1a1a1a;color:#fff;border-radius:50%;width:1.8em;height:1.8em;text-align:center;line-height:1.8em;
font-weight:bold;margin-right:.4em}.ok{color:#1e7e34}.mark{background:#fff3cd;padding:2px 6px;border-radius:4px}.stop{background:#fdecea;border-left:5px solid #c0392b;
padding:6px 10px;font-weight:bold}li{margin:.25em 0}"""


LANG = "en"        # kits and the manual are in English: the fixed text here, the notes, the spec's LABELS["en"]

# Fixed text of the page
TXT = {"title": "Workshop kit", "missing": "MISSING", "s1": "1 · What this tests", "works": "Works if:",
           "m_tests": "what this print tests", "m_works": "what result means it works",
           "s2": "2 · What to print", "th_print": ("Plate", "What for", "g", "h"),
           "m_print": "plates to print, what for, grams and hours", "not_yet": "Do not print yet:",
           "s3": "3 · What you need", "printed": "Printed parts", "earlier": "Also, from earlier prints:",
           "hw": "Hardware", "m_label": "exact size (PARTS[...]['label']) of: ", "tools": "Tools:", "m_tools": "tools",
           "s4": "4 · Assembly", "exploded": "Every part, with its step number:",
           "m_step": "what to do in step {}", "mark": "Mark:", "m_check": "how to know step {} is right",
           "m_order": "assembly order (ASSEMBLY in the spec)", "s5": "5 · Measure",
           "nothing": "Nothing to measure in this step (no MEASURE in the spec).", "th_meas": ("Measurement", "When"),
           "m_when": "when it is measured", "s6": "6 · What to film",
           "m_record": "which photos and videos to take, and from which angle",
           "files": ("exploded.png", "measure.png", "step"), "decisions": "Decisions", "glossary": "Glossary"}


def glossary(notes):
    """notes "glossary" as {term: meaning}, given as a dict or as [term, meaning] pairs."""
    g = notes.get("glossary") or {}
    return dict(g) if isinstance(g, dict) else {k: v for k, v in g}


def read_notes(path):
    if not path:
        return {}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def esc(s):
    return html.escape(str(s))


GLOSSARY = {
    "idler": "A gear between two other gears, only there to pass the turning on.",
    "pinion": "The small gear pressed on the motor's shaft.",
    "journal": "The smooth part of a shaft that turns inside a bearing seat.",
    "pilot hole": "A hole printed a little smaller than a screw; a self-tapping screw cuts its own thread in it.",
    "button head / socket head": "Two screw head shapes: low and round (button) or cylindrical with a hex socket (socket head). Both need a hex key.",
    "hex key": "The L-shaped tool for a hex socket; its size is the distance across the flats (2 mm, 2.5 mm).",
    "snap fit": "A joint with a small flexible hook or bead that clicks into a groove; push until you hear the click.",
    "support": "Thin scaffolding the printer adds under overhangs; break it off and clean the part before assembly.",
    "multimeter": "A meter that reads voltage and continuity; use it to check polarity and wiring.",
}


# Fixed text of the manual (the notes carry the rest)
MT = {"title": "{project}: assembly manual", "missing": "MISSING", "s1": "What you build",
           "s2": "What to print", "s3": "What you need", "s4": "Assembly", "s5": "Wiring", "s6": "First run",
           "read": "How to read a step", "names": "The names of the parts", "appendix": "Appendix", "glossary": "Glossary", "printed": "Printed parts", "hw": "Hardware",
           "buy": "where to buy each", "tools": "Tools:", "exploded": "Every part, with its step number:",
           "bench": "Do this step on the table, away from the robot.", "mark": "Mark:", "robot": "the finished robot",
           "exploded_alt": "exploded view", "wiring_alt": "wiring diagram", "plate": "plate", "step": "step",
           "hw_extra_head": "Also"}


def hw_rows(spec, lang=LANG):
    """The hardware table: [(count, name)] summed by name. A part's PARTS entry may carry "hw": {"en": [[count, name],
    ...]} (several rows, or none for a part of another one, like the motor's shaft); else its label_en / label counts
    once. Order of first appearance."""
    rows = collections.OrderedDict()
    for n, p in spec.PARTS.items():
        if not p.get("hardware"):
            continue
        given = (p.get("hw") or {}).get(lang)
        for c, name in (given if given is not None else [[1, p.get(f"label_{lang}") or p.get("label", n)]]):
            rows[name] = rows.get(name, 0) + c
    return list(rows.items())


def _hours(h):
    """Plate time as given when a string («1 h 03»), else decimal hours in «1 h 03» style."""
    if isinstance(h, str):
        return h
    m = round(float(h) * 60)
    return f"{m // 60} h {m % 60:02d}" if m >= 60 else f"{m} min"


def mark_text(spec, n, lang):
    """A part's alignment mark for the builder: the spec's MARK_TEXT[lang][part] when present, else MARKS[part]."""
    return getattr(spec, "MARK_TEXT", {}).get(lang, {}).get(n) or getattr(spec, "MARKS", {}).get(n)


def manual(args, spec, meshes, notes):
    """The public assembly manual: manual.html in args.outdir (see the module docstring)."""
    import shutil
    lang, out_dir = LANG, args.outdir
    M = MT
    if notes.get("names"):          # the manual's own plain names, the same everywhere (titles, lists, pictures)
        spec.LABELS = {**getattr(spec, "LABELS", {}), lang: {**getattr(spec, "LABELS", {}).get(lang, {}), **notes["names"]}}
    for attr, key in (("STEP_VIEW", "views"), ("SEE_THROUGH", "see_through")):
        if notes.get(key):
            setattr(spec, attr, {**getattr(spec, attr, {}), **{k: tuple(v) for k, v in notes[key].items()}})
    L = lambda n: figures.label(spec, n, lang)  # noqa: E731

    def missing(what):
        return f'<p class="missing">{M["missing"]}: {esc(what)}</p>'

    def img(path, alt=""):
        if not args.embed:
            return f'<img src="{esc(os.path.relpath(path, out_dir))}" alt="{esc(alt)}" loading="lazy">'
        with open(path, "rb") as f:
            return f'<img src="data:image/png;base64,{base64.b64encode(f.read()).decode()}" alt="{esc(alt)}">'

    def listing(head, items):
        return f"<p><b>{esc(head)}</b></p><ul>" + "".join(f"<li>{esc(x)}</li>" for x in items) + "</ul>"

    from robotics_harness.cad.verify import steps
    seq = steps(spec)
    title = notes.get("title", M["title"].format(project=config.get("project", "name") or "Robot"))
    out = [f"<!doctype html><html lang={lang}><meta charset=utf-8>"
           f"<meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>{esc(title)}</title><style>{CSS}</style>", f"<h1>{esc(title)}</h1>"]

    count = [0]

    def head(text):
        count[0] += 1
        out.append(f"<h2>{count[0]} · {esc(text)}</h2>")

    def block(b):
        """{"title", "text": [...], "image", "items": [...], "steps": [...], "check", "stop"}: all optional."""
        out.append('<div class="step">' if b.get("image") or b.get("check") else "<div>")
        if b.get("title"):
            out.append(f"<p><b>{esc(b['title'])}</b></p>")
        for t in b.get("text", []):
            out.append(f"<p>{esc(t)}</p>")
        if b.get("image"):
            path = os.path.join(out_dir, b["image"])
            out.append(img(path, b.get("title", "")) if os.path.exists(path) else missing(b["image"]))
        for tag, key in (("ul", "items"), ("ol", "steps")):
            if b.get(key):
                out.append(f"<{tag}>" + "".join(f"<li>{esc(x)}</li>" for x in b[key]) + f"</{tag}>")
        if b.get("check"):
            out.append(f'<p class="ok">✓ {esc(b["check"])}</p>')
        if b.get("stop"):
            out.append(f'<p class="stop">{esc(b["stop"])}</p>')
        out.append("</div>")

    head(M["s1"])
    what = notes.get("what")
    if what:
        out += [f"<p>{esc(x)}</p>" for x in ([what] if isinstance(what, str) else what)]
    else:
        out.append(missing('notes "what"'))
    out.append(img(figures.robot_render(spec, meshes, os.path.join(out_dir, "robot.png")), M["robot"]))

    head(M["s2"])
    pdir = args.print_dir or print_dir(args.spec)
    plates = sorted(f for f in os.listdir(pdir) if f.endswith(".3mf")) if os.path.isdir(pdir) else []
    given = {os.path.basename(p.get("plate", "")): p for p in notes.get("print", [])}
    if not plates:
        out.append(missing(f"no plates (.3mf) in {pdir}"))
    for f in plates:
        p, stem = given.get(f, {}), f[:-4]
        out.append(f'<div class="step"><p><b>{esc(f)}</b></p>')
        if n := switched_off(os.path.join(pdir, f)):
            out.append(missing(f"{f}: {n} parts with «Printable» off; a robot's plate prints every part on it"))
        png = os.path.join(pdir, "images", stem + ".png")
        if os.path.exists(png):
            os.makedirs(os.path.join(out_dir, "plates"), exist_ok=True)
            dst = os.path.join(out_dir, "plates", stem + ".png")
            shutil.copyfile(png, dst)
            out.append(img(dst, f"{M['plate']} {stem}"))
        else:
            out.append(missing(f"{os.path.relpath(os.path.join(pdir, 'images'))}/{stem}.png"))
        out.append(f"<p>{esc(p['what_for'])}</p>" if p.get("what_for") else missing(f'notes "print": what_for, {f}'))
        g, h = p.get("grams"), p.get("hours")
        if g is None or h is None:
            out.append(missing(f'notes "print": grams, hours, {f}'))
        else:           # a string is shown as given
            out.append(f"<p>{esc(g if isinstance(g, str) else f'{g} g')} · {esc(_hours(h))}</p>")
        out.append("</div>")
    if notes.get("not_yet"):
        out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["not_yet"]) + "</ul>")
    for ex in notes.get("extra", []):
        block(ex)

    head(notes.get("table_head", M["s3"]))
    printed = [n for n, p in spec.PARTS.items() if not p.get("hardware")]
    if notes.get("parts_list", True):
        out.append(listing(M["printed"], [L(n) for n in printed]))
    out.append(f"<p><b>{M['hw']}</b> ({M['buy']}: "
               f"<a href='{HARDWARE_URL}'>hardware.md</a>)</p>"
               "<table>" + "".join(f"<tr><td>{c} ×</td><td>{esc(k)}</td></tr>" for k, c in hw_rows(spec, lang))
               + "".join(f"<tr><td></td><td>{esc(x)}</td></tr>" for x in notes.get("hardware_extra", [])) + "</table>")
    if notes.get("hardware_note"):
        out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["hardware_note"]) + "</ul>")
    out.append(f"<p><b>{M['tools']}</b> {esc(', '.join(notes['tools']))}</p>" if notes.get("tools") else missing('notes "tools"'))

    if notes.get("how_to_read"):
        head(M["read"])
        out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["how_to_read"]) + "</ul>")
    if notes.get("parts_sheet"):
        out.append(f"<p><b>{M['names']}</b></p>")
        out.append(img(figures.parts_sheet(spec, meshes, os.path.join(out_dir, "parts.png"), notes["parts_sheet"]), M["names"]))
    for part in notes.get("parts", []):          # sections of the project's own, before the assembly (electronics…)
        head(part["title"])
        for b in part["blocks"]:
            block(b)

    head(M["s4"])
    if notes.get("exploded", True):
        ex = figures.exploded(spec, meshes, os.path.join(out_dir, "exploded.png"), lang=lang)
        if ex:
            out.append(f"<p>{M['exploded']}</p>" + img(ex, M["exploded_alt"]))
    pics = figures.step_pictures(spec, meshes, out_dir, lang=lang, prefix="step", manual=True, only=args.only)
    for k, (st, pic) in enumerate(zip(seq, pics)):
        n = " + ".join(st["names"])
        if n not in notes.get("steps", {}):
            n = st["names"][0]
        for b in [notes.get("before", {}).get(n)]:
            if b:
                block(b)
        text = notes.get("steps", {}).get(n) or st.get("note")
        title = notes.get("titles", {}).get(n) or figures.step_title(st, spec, lang)
        out.append(f'<div class="step" id="step-{k + 1}"><p><span class="n">{k + 1}</span><b>{esc(title)}</b></p>')
        out.append(img(pic, f"{M['step']} {k + 1}"))
        if st["bench"] is not None and notes.get("bench_line", True):
            out.append(f"<p><i>{M['bench']}</i></p>")
        if isinstance(text, list):
            out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in text) + "</ul>")
        elif text:
            out.append(f"<p>{esc(text[0].upper() + text[1:])}{'' if text.endswith('.') else '.'}</p>")
        mk = notes["marks"].get(n) if "marks" in notes else mark_text(spec, n, lang) or mark_text(spec, st["names"][0], lang)
        if mk:
            out.append(f'<p><span class="mark">{M["mark"]} {esc(mk)}</span></p>')
        if notes.get("check", {}).get(n):
            out.append(f'<p class="ok">✓ {esc(notes["check"][n])}</p>')
        out.append("</div>")
    if not seq:
        out.append(missing("ASSEMBLY"))

    if not notes.get("parts"):
        head(M["s5"])
        # The project's own wiring figure (electronics are drawn per project until the harness has an electronics
        # domain): notes "wiring" = an image path relative to the kit folder.
        if notes.get("wiring"):
            out.append(f'<p><img src="{esc(notes["wiring"])}" alt="{esc(M["wiring_alt"])}"></p>')
        else:
            out.append(missing('notes "wiring"'))

    head(M["s6"])
    fr = notes.get("first_run")
    if fr:
        out.append("<ol>" + "".join(f"<li>{esc(x)}</li>" for x in ([fr] if isinstance(fr, str) else fr)) + "</ol>")
    else:
        out.append(missing('notes "first_run"'))

    if notes.get("appendix"):
        head(M["appendix"])
        for b in notes["appendix"]:
            block(b)

    gl = {**(GLOSSARY if notes.get("builtin_glossary", True) else {}), **glossary(notes)}
    if gl:
        out.append(f"<h2>{M['glossary']}</h2><table>" + "".join(f"<tr><td><b>{esc(k)}</b></td><td>{esc(v)}</td></tr>"
                                                               for k, v in gl.items()) + "</table>")
    page = os.path.join(out_dir, args.name or "manual.html")
    with open(page, "w") as f:
        f.write("\n".join(out))
    n_missing = sum(x.count('class="missing"') for x in out)
    print(page)
    print(f"{n_missing} {M['missing']}" if n_missing else "complete")
    # The repo's manual records what it was made from (`core/fresh.py`), so a stale manual cannot be committed.
    if not n_missing and not args.embed and not args.name and not args.only:
        root = repo_manual_root(out_dir)
        if root:
            import robotics_harness.core.fresh as fresh
            fresh.stamp("manual", root=root)
    sys.exit(1 if n_missing else 0)


def repo_manual_root(out_dir):
    """The project root when `out_dir` is its kits/assembly-manual/ (the manual the repo keeps and `rh fresh` checks),
    else None: a copy elsewhere is never stamped."""
    root = config.project_root(out_dir)
    manual_dir = os.path.join(root, "kits", "assembly-manual")
    return root if os.path.realpath(out_dir) == os.path.realpath(manual_dir) else None


def print_dir(spec_path):
    """The whole robot's plates: <project>/print/<[project] robot>/ (default print/robot)."""
    root = config.project_root(os.path.dirname(os.path.abspath(spec_path)))
    return os.path.join(root, "print", config.get("project", "robot", "robot", root=root))


def switched_off(plate):
    """How many objects of a .3mf have «Printable» off: a robot's plate prints every part on it."""
    try:
        with zipfile.ZipFile(plate) as z:
            return z.read("3D/3dmodel.model").count(b'printable="0"')
    except (zipfile.BadZipFile, KeyError):
        return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("outdir")
    ap.add_argument("--notes", help="kit notes (JSON, English)")
    ap.add_argument("--manual", action="store_true", help="the public assembly manual (manual.html), see the docstring")
    ap.add_argument("--print-dir", help="manual: folder of the plates (.3mf) and images/ (default print/<[project] robot>)")
    ap.add_argument("--name", help="manual: file name of the page in the output folder (default manual.html)")
    ap.add_argument("--embed", action="store_true", help="images inside the page (one file to send); default: linked")
    ap.add_argument("--only", type=lambda v: [int(x) for x in v.split(",")],
                    help="manual: redraw only these step pictures (e.g. 7,20), keep the others on disk; never stamped")
    args = ap.parse_args()
    lang, T = LANG, TXT
    spec = load_spec(args.spec)
    meshes = load_meshes(spec, args.spec)
    notes = read_notes(args.notes)
    if notes.get("bench") and not hasattr(spec, "BENCH_POSE"):
        spec.BENCH_POSE = notes["bench"]    # bench steps read as seen on the bench (the spec's own BENCH_POSE wins)
    os.makedirs(args.outdir, exist_ok=True)
    if args.manual:
        return manual(args, spec, meshes, notes)
    L = lambda n: figures.label(spec, n, lang)  # noqa: E731

    def missing(what):
        return f'<p class="missing">{T["missing"]}: {esc(what)}</p>'

    def img(path):
        if not args.embed:
            return f'<img src="{esc(os.path.relpath(path, args.outdir))}" loading="lazy">'
        with open(path, "rb") as f:
            return f'<img src="data:image/png;base64,{base64.b64encode(f.read()).decode()}">'

    from robotics_harness.cad.verify import steps
    own_steps = notes.get("test_steps")
    seq = [] if own_steps else steps(spec)           # a step may move a tuple of parts as one body, or be done on the bench
    marks = getattr(spec, "MARKS", {})
    title = notes.get("title", T["title"])
    out = [f"<!doctype html><html lang={lang}><meta charset=utf-8>"
           f"<meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>{esc(title)}</title><style>{CSS}</style>", f"<h1>{esc(title)}</h1>"]

    out.append(f"<h2>{T['s1']}</h2>")
    out.append(f"<p>{esc(notes['tests'])}</p>" if notes.get("tests") else missing(T["m_tests"]))
    out.append(f"<p><b>{T['works']}</b> {esc(notes['works_if'])}</p>" if notes.get("works_if") else missing(T["m_works"]))

    if notes.get("decisions"):
        out.append(f"<p><b>{T['decisions']}</b></p><ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["decisions"])
                   + "</ul>")

    out.append(f"<h2>{T['s2']}</h2>")
    if notes.get("print"):
        out.append("<table><tr>" + "".join(f"<th>{h}</th>" for h in T["th_print"]) + "</tr>" + "".join(
            f"<tr><td>{esc(p.get('plate', ''))}</td><td>{esc(p.get('what_for', ''))}</td>"
            f"<td>{esc(p.get('grams', '?'))}</td><td>{esc(p.get('hours', '?'))}</td></tr>"
            for p in notes["print"]) + "</table>")
        for p in notes["print"]:        # optional "image": the plate's picture, a file in the kit's folder
            if p.get("image"):
                out.append(img(os.path.join(args.outdir, p["image"])))
    else:
        out.append(missing(T["m_print"]))
    if notes.get("not_yet"):
        out.append(f"<p><b>{T['not_yet']}</b></p><ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["not_yet"])
                   + "</ul>")

    for ex in notes.get("extra", []):
        out.append(f"<p><b>{esc(ex['title'])}</b></p><ul>" + "".join(f"<li>{esc(x)}</li>" for x in ex["items"])
                   + "</ul>")

    out.append(f"<h2>{T['s3']}</h2>")
    printed = [n for n, p in spec.PARTS.items() if not p.get("hardware")]
    hw = hw_rows(spec, lang)
    unlabeled = [n for n, p in spec.PARTS.items() if p.get("hardware") and "label" not in p]
    out.append(f"<p><b>{T['printed']}</b></p><ul>" + "".join(f"<li>{esc(L(n))}</li>" for n in printed) + "</ul>")
    for x in notes.get("earlier_parts", []):
        out.append(f"<p>{T['earlier']} {esc(x)}</p>")
    out.append(f"<p><b>{T['hw']}</b></p><table>" + "".join(f"<tr><td>{c} ×</td><td>{esc(k)}</td></tr>"
                                                         for k, c in hw) + "</table>")
    if notes.get("hardware_note"):
        out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["hardware_note"]) + "</ul>")
    if unlabeled:
        out.append(missing(T["m_label"] + ", ".join(unlabeled)))
    out.append(f"<p><b>{T['tools']}</b> " + esc(", ".join(notes["tools"])) + "</p>" if notes.get("tools")
               else missing(T["m_tools"]))

    out.append(f"<h2>{T['s4']}</h2>")
    f_ex, f_ms, f_step = T["files"]
    ex = None if own_steps else figures.exploded(spec, meshes, os.path.join(args.outdir, f_ex), lang=lang)
    if ex:
        out.append(f"<p>{T['exploded']}</p>" + img(ex))
    for k, st in enumerate(own_steps or []):
        out.append(f'<div class="step"><p><span class="n">{esc(st.get("n", k + 1))}</span><b>{esc(st["title"])}</b></p>')
        if st.get("image"):
            out.append(img(os.path.join(args.outdir, st["image"])))
        out.append(f"<p>{esc(st['do'])}</p>" if st.get("do") else missing(T["m_step"].format(k + 1)))
        out.append(f'<p class="ok">✓ {esc(st["pass"])}</p>' if st.get("pass") else missing(T["m_check"].format(k + 1)))
        out.append("</div>")
    pics = [] if own_steps else figures.step_pictures(spec, meshes, args.outdir, lang=lang, prefix=f_step)
    for k, (st, pic) in enumerate(zip(seq, pics)):
        d = st["d"]
        # notes are keyed by the part, or for a sub-assembly by «a + b + c» (else its first part's note)
        n = " + ".join(st["names"])
        if n not in notes.get("steps", {}) and n not in notes.get("check", {}):
            n = st["names"][0]
        out.append(f'<div class="step"><p><span class="n">{k + 1}</span><b>{esc(figures.step_title(st, spec, lang))}</b></p>')
        out.append(img(pic))
        out.append(f"<p>{esc(notes['steps'][n])}</p>" if notes.get("steps", {}).get(n)
                   else (missing(T["m_step"].format(k + 1)) if d is not None else ""))
        if n in marks:
            out.append(f'<p><span class="mark">{T["mark"]} {esc(marks[n])}</span></p>')
        out.append(f'<p class="ok">✓ {esc(notes["check"][n])}</p>' if notes.get("check", {}).get(n)
                   else (missing(T["m_check"].format(k + 1)) if d is not None else ""))
        out.append("</div>")
    if not seq and not own_steps:
        out.append(missing(T["m_order"]))

    out.append(f"<h2>{T['s5']}</h2>")
    ms = None if notes.get("measure") else figures.measure_sheet(spec, meshes, os.path.join(args.outdir, f_ms), lang=lang)
    if notes.get("measure"):
        out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["measure"]) + "</ul>")
    else:
        out.append(img(ms) if ms else f"<p>{T['nothing']}</p>")
    if ms:
        # when each one is taken: MEASURE's "when_<lang>", else notes["when"][what], else the "when" as given
        out.append("<table><tr>" + "".join(f"<th>{h}</th>" for h in T["th_meas"]) + "</tr>")
        for k, mz in enumerate(spec.MEASURE):
            w = mz.get(f"when_{lang}") or notes.get("when", {}).get(mz["what"]) or mz.get("when")
            nm = esc(f"{k + 1}. {mz.get('what_' + lang, mz['what'])}")
            out.append(f"<tr><td>{nm}</td><td>{esc(w)}</td></tr>" if w
                       else f'<tr><td>{nm}</td><td class="missing">{T["missing"]}: {T["m_when"]}</td></tr>')
        out.append("</table>")

    out.append(f"<h2>{T['s6']}</h2>")
    out.append("<ul>" + "".join(f"<li>{esc(x)}</li>" for x in notes["record"]) + "</ul>" if notes.get("record")
               else missing(T["m_record"]))

    if notes.get("glossary"):
        out.append(f"<h2>{T['glossary']}</h2><table>" + "".join(
            f"<tr><td><b>{esc(k)}</b></td><td>{esc(v)}</td></tr>" for k, v in glossary(notes).items()) + "</table>")

    page = os.path.join(args.outdir, "kit.html")
    with open(page, "w") as f:
        f.write("\n".join(out))
    n_missing = sum(s.count('class="missing"') for s in out)
    print(page)
    print(f"{n_missing} {T['missing']}" if n_missing else "complete")
    sys.exit(1 if n_missing else 0)


if __name__ == "__main__":
    main()
