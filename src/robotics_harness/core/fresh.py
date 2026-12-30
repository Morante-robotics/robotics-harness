#!/usr/bin/env python3
"""Keeps the generated documentation in step with the robot: the assembly manual (kits/assembly-manual/) and
any output the project adds in harness.toml [outputs.<name>] (a 3D viewer, for one).

Each one stores, in its sources.json, the sha256 of every file it was made from. `check` hashes them again and names
every output whose sources changed since, with the command that makes it again.

All are remade per milestone, not per CAD change: a commit that touches a print plate, a kit
or the build log (MILESTONE) must carry them current; a CAD iteration in between may leave them stale. The
pre-commit hook (.githooks/pre-commit) and CI run `gate` with the commit's files.

    rh fresh check            # exit 1 and the commands to run if anything is stale
    rh fresh gate FILE ...    # exit 1 only if a FILE is a milestone file and something is stale
    rh fresh stamp viewer     # written by viewer/src/export.py when it finishes
    rh fresh stamp manual     # written by `rh kit --manual` (the repo's copy)

`check` also names what is printed or sent but not told, on the computer that has the private folder: a step kit left in
[private].dir/kits/ and a file left in [private].inbox (or $HARNESS_INBOX) for over DOC_DAYS. A step is not finished until
its build-log entry exists; writing it empties both.

Both also WARN, without failing, when a datasheet's §0 «Decided, not planned yet» holds more than SECTION0_MAX entries:
it holds only the owner's decisions no plan carries yet (skill step-close, step 2), not a journal.
So does a build-log entry over ENTRY_MAX words (rules/style.md «Length»).

Standard library only: CI runs it without installing the CAD libraries.
"""
import glob
import hashlib
import json
import os
import re
import sys
import time

from robotics_harness.core import config  # standard library only: CI runs it without the CAD libraries

ROOT = config.project_root()

# The project's CAD: every design's code and spec and the shared modules they import (out/ and rounds/ are outputs).
CAD = ["cad/*.py", "cad/*/*.py", "cad/*/spec.json", "cad/cots/*.py"]

# Generated documents kept current per milestone. The assembly manual is the harness's own; a project adds more
# (a bill of materials, a poster) in harness.toml, each with the file that stamps it, the command that makes it and
# the inputs it is made from:
#   [outputs.bom]
#   stamp = "docs/bom-sources.json"
#   make = "uv run python docs/src/bom.py"
#   inputs = ["hardware.md", "docs/src/*"]     # CAD is always added
# The manual is made from the whole robot's design, cad/<[project] robot>/ (default «robot»), and its plates.
ROBOT = config.get("project", "robot", "robot") or "robot"
TARGETS = {
    "manual": {
        "stamp": "kits/assembly-manual/sources.json",
        "make": f"uv run rh kit cad/{ROBOT}/verify.py kits/assembly-manual --manual --notes kits/assembly-manual/notes.json",
        "inputs": ["kits/assembly-manual/notes.json", f"print/{ROBOT}/*.3mf"],
    },
}
for _name, _t in (config.get("outputs") or {}).items():
    TARGETS[_name] = {"stamp": _t["stamp"], "make": _t["make"], "inputs": list(_t.get("inputs", []))}
for _t in TARGETS.values():
    _t["inputs"] = CAD + _t["inputs"]


# A commit touching one of these is a milestone (a print or a result): the viewer and the manual go with it.
MILESTONE = ("print/", "kits/", "build-log/", "build-log.md")


def is_milestone(paths):
    """The manual is its folder (kits/assembly-manual/...): kits/README.md alone is an index, not a milestone."""
    norm = [p.replace(os.sep, "/") for p in paths]
    return any(p.startswith(MILESTONE) and not (p.startswith("kits/") and p.count("/") < 2) for p in norm)


def sources(name, root=ROOT):
    """{relative path: sha256} of every input file of a target, as the files stand now."""
    out = {}
    for pattern in TARGETS[name]["inputs"]:
        for path in sorted(glob.glob(os.path.join(root, pattern))):
            if os.path.isfile(path) and "__pycache__" not in path:
                with open(path, "rb") as f:
                    out[os.path.relpath(path, root).replace(os.sep, "/")] = hashlib.sha256(f.read()).hexdigest()
    return out


def stamp(name, root=ROOT):
    path = os.path.join(root, TARGETS[name]["stamp"])
    with open(path, "w") as f:
        json.dump(sources(name, root), f, indent=1, sort_keys=True)
        f.write("\n")
    print(f"{name}: sources stamped in {TARGETS[name]['stamp']}")


def stale(name, root=ROOT):
    """The input files that changed, appeared or went away since the target was made ([] when it is current)."""
    try:
        with open(os.path.join(root, TARGETS[name]["stamp"])) as f:
            old = json.load(f)
    except FileNotFoundError:
        if name == "manual" and not os.path.exists(os.path.join(root, "kits", "assembly-manual", "notes.json")):
            return []                      # no assembly manual yet: nothing to keep current
        return ["(never stamped)"]
    new = sources(name, root)
    return sorted(p for p in set(old) | set(new) if old.get(p) != new.get(p))


DOC_DAYS = 3


def untold(inbox=None, kits=None, days=DOC_DAYS):
    """What was printed or sent but has no build-log entry yet: ["kit 05-c14-joint", "inbox x.jpg"]."""
    out = []
    for what, folder, wanted in (("kit", kits, os.path.isdir), ("inbox", inbox, os.path.isfile)):
        for path in sorted(glob.glob(os.path.join(folder, "*"))) if folder else []:
            if wanted(path) and (time.time() - os.path.getmtime(path)) / 86400 > days:
                out.append(f"{what} {os.path.basename(path)}")
    return out


SECTION0_MAX = 12        # entries in a datasheet's §0 «Decided, not planned yet» before it reads as a journal
LIST_ITEM = re.compile(r"([-*+]|\d+[.)])\s")


def section0_entries(text):
    """Entries under a datasheet's `## 0.` heading, down to the next `## ` heading: table rows (not a table's header or
    its `|---|` line), list items and paragraphs, but not the paragraph that opens the section and says what it is.
    None when the datasheet has no §0."""
    found = inside = table = para = item = False
    opening, n = True, 0
    for line in text.splitlines():
        if line.startswith("## "):
            inside = line.startswith("## 0.")
            found = found or inside
            table = para = item = False
            continue
        s = line.strip()
        if not inside or not s:
            table = para = False
            continue
        if s.startswith("|"):
            if table and not set(s) <= set("|-: "):
                n += 1                                  # a row (the first line is the header, then the |---| line)
            table, para, item, opening = True, False, False, False
        elif s.startswith("#"):
            table = para = item = opening = False
        elif LIST_ITEM.match(s):
            n, table, para, item, opening = n + 1, False, False, True, False
        elif line[0].isspace() and item:
            continue                                    # a list item's continuation
        elif not para:
            n += 0 if opening else 1
            table, para, item, opening = False, True, False, False
    return n if found else None


def journals(root=ROOT):
    """[(datasheet path, entries)] of every design whose §0 holds more than SECTION0_MAX entries."""
    out = []
    for path in sorted(glob.glob(os.path.join(root, "cad", "*", "datasheet.md"))):
        if os.path.basename(os.path.dirname(path)).startswith("_"):
            continue                                    # cad/_template
        with open(path, encoding="utf-8") as f:
            n = section0_entries(f.read())
        if n and n > SECTION0_MAX:
            out.append((os.path.relpath(path, root).replace(os.sep, "/"), n))
    return out


ENTRY_MAX = 900          # words a reader sees in one build-log entry (rules/style.md «Length»)
UNSEEN = re.compile(r"<!--.*?-->|```.*?```|<details>.*?</details>|<[^>]+>|(?<=\])\([^)]*\)|https?://\S+", re.S)


def long_entries(root=ROOT):
    """[(build-log file, entry, words)] of every `### ` entry over ENTRY_MAX words. Tags, link targets, code and folded
    details do not count."""
    out = []
    for path in sorted(glob.glob(os.path.join(root, "build-log", "*.md"))):
        if path.endswith("STYLE.md"):
            continue
        with open(path, encoding="utf-8") as f:
            text = UNSEEN.sub(" ", f.read())
        for part in re.split(r"^(?=#{1,3} )", text, flags=re.M):
            title, _, body = part.partition("\n")
            n = len(re.findall(r"\w[^\s|]*", body))
            if title.startswith("### ") and n > ENTRY_MAX:
                out.append((os.path.relpath(path, root).replace(os.sep, "/"), title[4:].strip(), n))
    return out


def check(root=ROOT, inbox=None):
    bad = 0
    for name, t in TARGETS.items():
        changed = stale(name, root)
        if changed:
            bad += 1
            print(f"STALE {name}: {', '.join(changed[:8])}{' …' if len(changed) > 8 else ''}\n  make it again: {t['make']}")
        else:
            print(f"ok    {name}")
    private = config.get("private", "dir", "", root)
    todo = untold(inbox if inbox is not None else config.inbox_dir(root),
                  os.path.join(private, "kits") if private else None)
    if todo:
        bad += 1
        print(f"UNTOLD {', '.join(todo)}\n  write the build-log entry (project-documenter, ENTRY mode)")
    else:
        print("ok    build log")
    for path, n in journals(root):                      # a WARN: it does not fail the check, the gate or CI
        print(f"WARN  {path} §0 holds {n} entries (> {SECTION0_MAX}): only the owner's decisions no plan carries yet; "
              "what is planned or done goes to the plan, the datasheet's status or the build log (step-close, step 2)")
    for path, title, n in long_entries(root):           # a WARN too
        print(f"WARN  {path} «{title}» is {n} words long (> {ENTRY_MAX}): prune it (rh rules style --section Length)")
    return bad


if __name__ == "__main__":
    cmd = sys.argv[1:2]
    if cmd in (["-h"], ["--help"], ["help"]):
        print(__doc__)
        sys.exit(0)
    if cmd == ["check"]:
        sys.exit(1 if check() else 0)
    if cmd == ["gate"]:
        files = sys.argv[2:]
        if not is_milestone(files):
            print("not a milestone commit (no print/, kits/ or build-log file): viewer and manual may wait")
            sys.exit(0)
        sys.exit(1 if check() else 0)
    if cmd == ["stamp"] and len(sys.argv) == 3 and sys.argv[2] in TARGETS:
        stamp(sys.argv[2])
        sys.exit(0)
    sys.exit(__doc__)
