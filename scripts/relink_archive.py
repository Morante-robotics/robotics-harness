"""Point Markdown links to files removed from the tree at an archive tag on GitHub.

    python3 relink_archive.py <repo> <tag> <https://github.com/owner/repo>

Run after `git tag <tag>` and `git rm` of the archived files; prints what it could not resolve."""
import os, re, subprocess, sys

TAG, BASE = sys.argv[2], sys.argv[3].rstrip("/")
os.chdir(sys.argv[1])
old = set(subprocess.run(["git", "ls-tree", "-r", "--name-only", TAG], capture_output=True, text=True).stdout.split())
old_dirs = set()
for p in old:
    d = os.path.dirname(p)
    while d:
        old_dirs.add(d)
        d = os.path.dirname(d)
now = set(subprocess.run(["git", "ls-files"], capture_output=True, text=True).stdout.split())
now_dirs = set()
for p in now:
    d = os.path.dirname(p)
    while d:
        now_dirs.add(d)
        d = os.path.dirname(d)
mds = subprocess.run(["git", "ls-files", "*.md"], capture_output=True, text=True).stdout.split()
pat = re.compile(r'(!?\]\(|src=")([^)"#\s]+)')
count = 0
for md in mds:
    txt = open(md).read()
    here = os.path.dirname(md)

    def fix(m):
        global count
        lead, link = m.group(1), m.group(2)
        if link.startswith(("http", "mailto:", "#")):
            return m.group(0)
        target = os.path.normpath(os.path.join(here, link.rstrip("/")))
        if target in now or target in now_dirs or target == '.':
            return m.group(0)
        is_img = lead == 'src="' or lead.startswith("!") or re.search(r"\.(png|gif|jpe?g|svg)$", target, re.I)
        if target in old:
            count += 1
            return f"{lead}{BASE}/blob/{TAG}/{target}{'?raw=true' if is_img else ''}"
        if target in old_dirs:
            count += 1
            return f"{lead}{BASE}/tree/{TAG}/{target}"
        print("unresolved:", md, link)
        return m.group(0)

    # links like [x](a.png) inside ![..](..) — the leading "!" is before "[", so detect images by extension too
    new = pat.sub(fix, txt)
    if new != txt:
        open(md, "w").write(new)
print("rewritten:", count)
