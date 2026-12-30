#!/usr/bin/env python3
"""Token and time use of a project's Claude Code sessions and their subagents, from the transcripts, without reading them.

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/usage_report.py [--project PATH] [--days 7] [--top 15]

--project is the folder worked in (default: the current folder). A session counts when any of its messages ran there,
wherever it was opened: one started in a parent folder keeps its transcript under that folder's name.

Per session: title, start, duration, model calls, tokens (input + cache read + cache write + output), the largest
context seen (input + cache of one call, i.e. how full the conversation got), and per subagent the same plus its
type (from the first prompt's agent name when present) and its tool calls by name. Prints a compact table.
"""
import argparse
import collections
import datetime as dt
import glob
import json
import os

TRANSCRIPTS = os.path.expanduser("~/.claude/projects")


def worked_in(path, project):
    """Did any message of this transcript run in the project's folder or under it?"""
    marks = [f'"cwd":{json.dumps(project)[:-1]}{end}' for end in ('"', "/")]
    with open(path, errors="ignore") as f:
        return any(m in line for line in f for m in marks)


def scan(path):
    calls = tok = peak = out = 0
    t0 = t1 = None
    tools = collections.Counter()
    seen = set()
    first_prompt = None
    for line in open(path, errors="ignore"):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        ts = d.get("timestamp")
        if ts:
            t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
            t0 = t0 or t
            t1 = t
        if d.get("type") == "user" and first_prompt is None:
            c = d.get("message", {}).get("content")
            first_prompt = (c if isinstance(c, str) else json.dumps(c))[:120]
        if d.get("type") != "assistant":
            continue
        m = d.get("message", {})
        for c in m.get("content") or []:
            if isinstance(c, dict) and c.get("type") == "tool_use":
                tools[c.get("name", "?")] += 1
        rid = d.get("requestId")
        u = m.get("usage") or {}
        if rid in seen or not u:
            continue
        seen.add(rid)
        ctx = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
        if ctx == 0 and u.get("output_tokens", 0) == 0:
            continue
        calls += 1
        out += u.get("output_tokens", 0)
        tok += ctx + u.get("output_tokens", 0)
        peak = max(peak, ctx)
    mins = (t1 - t0).total_seconds() / 60 if t0 and t1 else 0
    return dict(calls=calls, tok=tok, out=out, peak=peak, mins=mins, start=t0, tools=tools, prompt=first_prompt)


def title(folder):
    f = os.path.join(folder, "custom-title.json")
    try:
        return json.load(open(f)).get("title", "")[:40]
    except (OSError, ValueError):
        return ""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", default=os.getcwd())
    ap.add_argument("--days", type=float, default=7)
    ap.add_argument("--top", type=int, default=15)
    a = ap.parse_args()
    project = os.path.abspath(a.project)
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.days)
    rows = []
    for f in glob.glob(os.path.join(TRANSCRIPTS, "*", "*.jsonl")):
        if dt.datetime.fromtimestamp(os.path.getmtime(f), dt.timezone.utc) < since:
            continue
        if not worked_in(f, project):
            continue
        sid, folder = os.path.basename(f)[:-6], f[:-6]
        s = scan(f)
        subs = [(os.path.basename(g)[:-6], scan(g)) for g in glob.glob(os.path.join(folder, "subagents", "*.jsonl"))]
        rows.append((title(folder) or sid[:8], s, subs))
    rows.sort(key=lambda r: -(r[1]["tok"] + sum(x["tok"] for _, x in r[2])))
    if not rows:
        raise SystemExit(f"no session of the last {a.days:g} days worked in {project} (looked in {TRANSCRIPTS})")
    M = 1e6
    print(f"sessions in the last {a.days:g} days: {len(rows)}; total "
          f"{sum(r[1]['tok'] + sum(x['tok'] for _, x in r[2]) for r in rows) / M:.1f} M tokens (cache reads included)")
    print(f"{'session':40s} {'start':11s} {'min':>5s} {'calls':>5s} {'Mtok':>6s} {'peak k':>6s} "
          f"{'agents':>6s} {'agent Mtok':>10s}")
    for sid, s, subs in rows[:a.top]:
        st = s["start"].strftime("%m-%d %H:%M") if s["start"] else ""
        print(f"{sid:40s} {st:11s} {s['mins']:5.0f} {s['calls']:5d} {s['tok'] / M:6.1f} "
              f"{s['peak'] / 1e3:6.0f} {len(subs):6d} {sum(x['tok'] for _, x in subs) / M:10.1f}")
        for aid, x in sorted(subs, key=lambda t: -t[1]["tok"])[:6]:
            top = ", ".join(f"{k} {v}" for k, v in x["tools"].most_common(4))
            print(f"    {aid[:14]:14s} {x['mins']:4.0f} min {x['calls']:4d} calls {x['tok'] / M:5.1f} Mtok "
                  f"peak {x['peak'] / 1e3:4.0f}k  [{top}]  «{(x['prompt'] or '')[:60]}»")


if __name__ == "__main__":
    main()
