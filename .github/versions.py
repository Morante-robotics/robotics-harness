#!/usr/bin/env python3
"""Is everything the harness stands on at its newest version? Libraries (pyproject.toml, uv.lock) and GitHub actions.

    python3 .github/versions.py            # what could go up; exit 1 when one we name can
    python3 .github/versions.py update     # put it up: pyproject.toml, uv.lock and the actions; then run the tests

Each library goes to its newest version that fits with the rest and installs, already built, on every computer of
pyproject.toml's required-environments; one that does not is named with uv's reason. One that fits
but breaks the harness waits in pyproject.toml, [tool.versions.hold]: name = "why". The workflow `versions` runs this: the
check on every release pull request, the update from its button. Needs uv, and GH_TOKEN for more than 60 actions an hour."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOWS = (".github/workflows/*.yml", "src/robotics_harness/templates/project/.github/workflows/*.yml")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def uv(root, *args):
    return subprocess.run(["uv", *args], cwd=root, capture_output=True, text=True)


def raise_to(text, name, version):
    """pyproject.toml with `name`'s number, after its == or >=, at `version`."""
    return re.sub(rf'("{re.escape(name)}(?:\[[^\]]*\])?(?:==|>=))[^";,\s]+', rf"\g<1>{version}", text)


def locked(root):
    return {p["name"]: p.get("version", "") for p in tomllib.loads(read(os.path.join(root, "uv.lock")))["package"]}


def libraries(root):
    """Put up every library in `root`. Returns ([(name, old, new)], [(name, newest, why it stays)], how many
    libraries under them move too)."""
    path, before, stay = os.path.join(root, "pyproject.toml"), locked(root), []
    hold = tomllib.loads(read(path)).get("tool", {}).get("versions", {}).get("hold", {})
    tree = uv(root, "tree", "--outdated", "--depth", "1", "--all-groups")
    if tree.returncode:
        sys.exit(tree.stderr)
    newest = dict(re.findall(r"^\S+ (\S+) v\S+.*\(latest: v([^)]+)\)", tree.stdout, re.M))
    for name, version in newest.items():
        if name in hold:
            stay.append((name, version, hold[name]))
            continue
        text = read(path)
        write(path, raise_to(text, name, version))
        r = uv(root, "lock", "--no-build")
        if r.returncode:
            write(path, text)
            why = re.sub(r"^Using .*$|[×╰─▶│]", " ", r.stderr, flags=re.M)
            stay.append((name, version, " ".join(why.split())[:300]))
    r = uv(root, "lock", "--no-build", "--upgrade", *(a for n in hold for a in ("--upgrade-package", f"{n}=={before[n]}")))
    if r.returncode:
        sys.exit(r.stderr)
    after = locked(root)
    ours = [(n, before[n], after[n]) for n in newest if after.get(n) != before[n]]
    others = sum(before.get(n) != v for n, v in after.items()) - len(ours)
    return ours, stay, others


def github(path):
    req = urllib.request.Request(f"https://api.github.com/repos/{path}", headers={"Accept": "application/vnd.github+json"})
    if os.environ.get("GH_TOKEN"):
        req.add_header("Authorization", f"Bearer {os.environ['GH_TOKEN']}")
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def newest_action(repo):
    """The tag to use: the newest release's major (v7), or its full tag where the project publishes no major one."""
    tag = github(f"{repo}/releases/latest")["tag_name"]
    major = tag.split(".")[0]
    try:
        github(f"{repo}/git/ref/tags/{major}")
        return major
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return tag
        raise


def actions(root, newest=newest_action):
    """Put up every action the workflows use. Returns [(action, old, new)]."""
    out, tags = set(), {}
    for f in (f for g in FLOWS for f in sorted(glob.glob(os.path.join(root, g)))):
        def up(m):
            repo = "/".join(m[2].split("/")[:2])
            tags[repo] = tags.get(repo) or newest(repo)
            if m[3] != tags[repo]:
                out.add((repo, m[3], tags[repo]))
            return f"{m[1]}{m[2]}@{tags[repo]}"
        text = read(f)
        new = re.sub(r"(uses: *)([\w.-]+/[\w./-]+)@([\w.-]+)", up, text)
        if new != text:
            write(f, new)
    return sorted(out)


def main():
    update = sys.argv[1:] == ["update"]
    if sys.argv[1:] and not update:
        sys.exit(__doc__)
    root = ROOT
    if not update:                    # the same work on a copy: what it would change
        root = tempfile.mkdtemp(prefix="versions-")
        for f in ["pyproject.toml", "uv.lock", "README.md", *(os.path.relpath(p, ROOT) for g in FLOWS
                                                              for p in glob.glob(os.path.join(ROOT, g)))]:
            os.makedirs(os.path.dirname(os.path.join(root, f)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, f), os.path.join(root, f))
    try:
        libs, stay, others = libraries(root)
        acts = actions(root)
    finally:
        if not update:
            shutil.rmtree(root)
    for title, rows in (("Libraries", libs), ("GitHub actions", acts)):
        print(f"### {title}: " + ("all at their newest" if not rows else "put up" if update else "newer ones exist"))
        print("".join(f"- {n} {a} → {b}\n" for n, a, b in rows))
    if others:
        print(f"And {others} libraries that those use.\n")
    if stay:
        print("### Not at their newest\n" + "".join(f"- {n} {v}: {why}\n" for n, v, why in stay))
    sys.exit(1 if (libs or acts) and not update else 0)


if __name__ == "__main__":
    main()
