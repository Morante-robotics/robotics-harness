#!/usr/bin/env python3
"""List what a project no longer needs, so the optimizer can propose a cleanup in its AUDIT.

    python3 hygiene_report.py --repo <git repo> [--repo ...] [--folder <dir> ...] [--keep-backups 2] [--keep-reports 1]

Prints, per repo:
  - worktrees other than the main one, and local branches not on any remote (with unmerged commit counts)
  - ignored or untracked folders over 10 MB (generated outputs, caches)
  - tracked files over 2 MB
  - tracked files that no tracked text file names (by path or file name): unused figures, meshes, plates, scripts
Per folder (private, outside git):
  - dated copies beyond the newest --keep-backups of each document («Name 2026-11-17-1854.xlsx»)
  - dated reports beyond the newest --keep-reports («2026-11-17-1656.md»)
  - scratch scripts and data (.py, .pkl, .txt) sitting next to documents
Every line ends with its size. It reads only; deleting is the optimizer's APPLY, on the user's yes.
"""
import argparse
import os
import re
import subprocess
from collections import defaultdict

TEXT = (".md", ".py", ".json", ".toml", ".yml", ".yaml", ".txt", ".csv", ".html", ".cfg")
DATED = re.compile(r"^(.*?)[ _-]*(\d{4}-?\d{2}-?\d{2}(?:-\d{4,6})?)(\.[A-Za-z0-9]+)$")


def git(repo, *args):
    return subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True).stdout


def size(path):
    total = 0
    if os.path.isfile(path):
        return os.path.getsize(path)
    for d, _, files in os.walk(path):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return total


def mb(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} kB"


def repo_report(repo):
    print(f"\n## Repo {repo}")
    lines = git(repo, "worktree", "list", "--porcelain").split("\n")
    trees = [l.split(" ", 1)[1] for l in lines if l.startswith("worktree ")][1:]
    for t in trees:
        print(f"- worktree {t} · {mb(size(t))}")
    remote = git(repo, "branch", "-r", "--format=%(refname:short)").split()
    for b in git(repo, "branch", "--format=%(refname:short)").split():
        if not any(r.endswith("/" + b) for r in remote):
            ahead = git(repo, "rev-list", "--count", f"HEAD..{b}").strip()
            print(f"- branch {b}: not on a remote, {ahead} commits not in HEAD")
    for line in git(repo, "status", "--short", "--ignored").splitlines():
        if line[:2] in ("!!", "??"):
            p = os.path.join(repo, line[3:].rstrip("/"))
            s = size(p)
            if s > 10e6 and not p.endswith((".venv", "node_modules")):
                print(f"- {'ignored' if line[:2] == '!!' else 'untracked'} {line[3:]} · {mb(s)}")
    tracked = git(repo, "ls-files").split("\n")
    tracked = [t for t in tracked if t]
    big = [(size(os.path.join(repo, t)), t) for t in tracked]
    for s, t in sorted(big, reverse=True):
        if s < 2e6:
            break
        print(f"- large tracked file {t} · {mb(s)}")
    corpus = []
    for t in tracked:
        if t.endswith(TEXT):
            try:
                corpus.append(open(os.path.join(repo, t), errors="ignore").read())
            except OSError:
                pass
    corpus = "\n".join(corpus)
    unused = defaultdict(list)
    for t in tracked:
        name = os.path.basename(t)
        if name.startswith(".") or name in ("LICENSE", "LICENSE.txt", "README.md", "pyproject.toml", "uv.lock"):
            continue
        stem = os.path.splitext(name)[0]
        if t in corpus or name in corpus or (t.endswith(".py") and re.search(rf"\b{re.escape(stem)}\b", corpus)):
            continue
        unused[os.path.dirname(t) or "."].append(t)
    for d, files in sorted(unused.items()):
        s = sum(size(os.path.join(repo, f)) for f in files)
        print(f"- not named anywhere: {d}/ {len(files)} files ({', '.join(os.path.basename(f) for f in files[:4])}"
              f"{', …' if len(files) > 4 else ''}) · {mb(s)}")


def folder_report(folder, keep_backups, keep_reports):
    print(f"\n## Folder {folder}")
    for d, dirs, files in os.walk(folder):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        groups = defaultdict(list)
        for f in files:
            m = DATED.match(f)
            if m:
                key = (m.group(1).strip() or "<report>") + m.group(3)
                groups[key].append(os.path.join(d, f))
        for key, paths in groups.items():
            keep = keep_reports if key.startswith("<report>") else keep_backups
            old = sorted(paths, key=os.path.getmtime, reverse=True)[keep:]
            if old:
                print(f"- {len(old)} older copies of {key} in {os.path.relpath(d, folder)}/ (keep {keep}) · "
                      f"{mb(sum(map(size, old)))}")
        scratch = [f for f in files if f.endswith((".py", ".pkl")) or (f.endswith(".txt") and "probe" in d)]
        has_docs = any(f.endswith((".docx", ".xlsx", ".md", ".html")) for f in files)
        if scratch and (has_docs or re.search(r"probe|tmp|scratch|debug", d, re.I)):
            print(f"- {len(scratch)} scratch files in {os.path.relpath(d, folder)}/ "
                  f"({', '.join(scratch[:4])}{', …' if len(scratch) > 4 else ''}) · "
                  f"{mb(sum(size(os.path.join(d, f)) for f in scratch))}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", action="append", default=[])
    ap.add_argument("--folder", action="append", default=[])
    ap.add_argument("--keep-backups", type=int, default=2)
    ap.add_argument("--keep-reports", type=int, default=1)
    a = ap.parse_args()
    for r in a.repo:
        repo_report(os.path.expanduser(r))
    for f in a.folder:
        folder_report(os.path.expanduser(f), a.keep_backups, a.keep_reports)


if __name__ == "__main__":
    main()
