#!/usr/bin/env python3
"""Token and time use of a project's Claude Code sessions and their subagents, from the transcripts, without reading them.

    python3 ${CLAUDE_PLUGIN_ROOT}/scripts/usage_report.py [--project PATH] [--days 7] [--top 15]

--project is the folder the sessions ran in (default: the current folder); its transcripts are under
~/.claude/projects/<the path with every character other than a letter or digit replaced by «-»>.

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
import re

PROJ = None


def project_dir(path):
    return os.path.expanduser("~/.claude/projects/" + re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(path)))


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


def title(sid):
    f = os.path.join(PROJ, sid, "custom-title.json")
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
    global PROJ
    PROJ = project_dir(a.project)
    if not os.path.isdir(PROJ):
        raise SystemExit(f"no transcripts for {a.project} (looked in {PROJ})")
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=a.days)
    rows = []
    for f in glob.glob(os.path.join(PROJ, "*.jsonl")):
        if dt.datetime.fromtimestamp(os.path.getmtime(f), dt.timezone.utc) < since:
            continue
        sid = os.path.basename(f)[:-6]
        s = scan(f)
        subs = [(os.path.basename(g)[:-6], scan(g)) for g in glob.glob(os.path.join(PROJ, sid, "subagents", "*.jsonl"))]
        rows.append((sid, s, subs))
    rows.sort(key=lambda r: -(r[1]["tok"] + sum(x["tok"] for _, x in r[2])))
    M = 1e6
    print(f"sessions in the last {a.days:g} days: {len(rows)}; total "
          f"{sum(r[1]['tok'] + sum(x['tok'] for _, x in r[2]) for r in rows) / M:.1f} M tokens (cache reads included)")
    print(f"{'session':10s} {'title':40s} {'start':11s} {'min':>5s} {'calls':>5s} {'Mtok':>6s} {'peak k':>6s} "
          f"{'agents':>6s} {'agent Mtok':>10s}")
    for sid, s, subs in rows[:a.top]:
        st = s["start"].strftime("%m-%d %H:%M") if s["start"] else ""
        print(f"{sid[:8]:10s} {title(sid):40s} {st:11s} {s['mins']:5.0f} {s['calls']:5d} {s['tok'] / M:6.1f} "
              f"{s['peak'] / 1e3:6.0f} {len(subs):6d} {sum(x['tok'] for _, x in subs) / M:10.1f}")
        for aid, x in sorted(subs, key=lambda t: -t[1]["tok"])[:6]:
            top = ", ".join(f"{k} {v}" for k, v in x["tools"].most_common(4))
            print(f"    {aid[:14]:14s} {x['mins']:4.0f} min {x['calls']:4d} calls {x['tok'] / M:5.1f} Mtok "
                  f"peak {x['peak'] / 1e3:4.0f}k  [{top}]  «{(x['prompt'] or '')[:60]}»")


if __name__ == "__main__":
    main()
