"""The harness's rules and method pages, as the installed version has them: what its agents and skills read.

Run in a project, they are the rules of the harness version the project pins (pyproject.toml), whatever plugin or
assistant reads them. Each page has one home in this repo (rules/); the wheel carries a copy
(pyproject.toml [tool.hatch.build.targets.wheel.force-include]), an editable install reads the repo's own files.

    rh rules                          # the pages
    rh rules cad-rules                # one page, whole
    rh rules cad-rules --section 3.1  # one section with its subsections: by number, or a word of its title
    rh rules cad --section "calibration plate"
"""
import argparse
import os
import re
import sys

# name -> (path in this repo, what it holds)
PAGES = {
    "cad-rules": ("rules/cad-rules.md", "the design rules (3.x) and looking at the renders (4)"),
    "cad": ("rules/cad.md", "how a design is made and checked: rounds, calibration plate, cots, DFM, strength"),
    "checks": ("rules/checks.md", "the checks of rh verify, their spec fields, runs and gotchas"),
    "simulation": ("rules/simulation.md", "the walk gate, behaviour scenarios (rh sim) and how a new mechanism joins"),
    "configuration": ("rules/configuration.md", "harness.toml, key by key"),
    "style": ("rules/style.md", "how the build log, READMEs and figures are written"),
}

PACKAGE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # .../robotics_harness
REPO = os.path.dirname(os.path.dirname(PACKAGE))                        # the repo, for an editable install
HEADING = re.compile(r"^(#+)\s+(.*)$")


def path(name):
    """The page's file: the wheel's copy under robotics_harness/rules/, else the repo's own."""
    rel = PAGES[name][0]
    for p in (os.path.join(PACKAGE, rel), os.path.join(REPO, rel)):
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"{rel}: not in this install of robotics-harness")


def section(text, which):
    """The section whose heading starts with the number `which` («3.1» matches «### 3.1 Fits», not «3.10») or
    holds its words (case ignored), down to the next heading of the same or a higher level; None if no heading
    matches."""
    lines, want = text.splitlines(), which.strip().lower()
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        if not m:
            continue
        title = m.group(2).strip().lower()
        if re.match(re.escape(want) + r"(\.|\s|$)", title) or (not want[:1].isdigit() and want in title):
            level, out = len(m.group(1)), [line]
            for nxt in lines[i + 1:]:
                n = HEADING.match(nxt)
                if n and len(n.group(1)) <= level:
                    break
                out.append(nxt)
            return "\n".join(out).rstrip() + "\n"
    return None


def main():
    ap = argparse.ArgumentParser(prog="rh rules", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("page", nargs="?", choices=sorted(PAGES))
    ap.add_argument("-s", "--section", help="one section: its number (3.1) or a word of its title")
    a = ap.parse_args()
    if not a.page:
        for name, (rel, what) in PAGES.items():
            print(f"{name:14s} {what}")
        return 0
    with open(path(a.page), encoding="utf-8") as f:
        text = f.read()
    if a.section:
        part = section(text, a.section)
        if part is None:
            heads = [m.group(2) for m in map(HEADING.match, text.splitlines()) if m]
            sys.exit(f"rh rules {a.page}: no section {a.section!r}; sections: " + " · ".join(heads))
        text = part
    sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
