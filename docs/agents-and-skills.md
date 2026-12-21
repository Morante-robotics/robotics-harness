# Agents, skills and workflow

Installed with the plugin; in Claude Code their names carry the plugin's prefix (`robotics-harness:cad-designer`,
`/robotics-harness:step-coordinator`).

## Skills

| Skill | Invoked | What it does |
|---|---|---|
| [`step-coordinator`](../skills/step-coordinator/SKILL.md) | by the model at the start of every build step (the project's AGENTS.md says so), or `/robotics-harness:step-coordinator` | the pipeline, gates, briefs, what the owner is asked and gets unasked |
| [`step-close`](../skills/step-close/SKILL.md) | by the model when a step's entry is written, or by the owner | closes a step: docs, lessons into checks, tracking, commits, optimizer |
| [`harness-lesson`](../skills/harness-lesson/SKILL.md) | from step-close, or «this should be in the harness» | a project lesson becomes a harness change on a branch, with its test |
| [`new-project`](../skills/new-project/SKILL.md) | «start a new robot project» | scaffold, profile, private folder, doctor, calibration plate |

## Agents

| Agent | Returns | Use for |
|---|---|---|
| [`cad-designer`](../agents/cad-designer.md) | PLAN · NEEDS_INFO · PASS · FAIL | a new design or a plan |
| [`cad-fixer`](../agents/cad-fixer.md) | PASS · FAIL · NEEDS_INFO | a bounded change, a refine round |
| [`mesh-to-cad`](../agents/mesh-to-cad.md) | PASS · EXCEPTION_REQUEST · FAIL · NEEDS_INFO | a part that exists only as a mesh |
| [`design-reviewer`](../agents/design-reviewer.md) | APPROVE · CHANGES · REJECT | the PLAN gate and the pre-print gate |
| [`looks-judge`](../agents/looks-judge.md) | `wrote <path>` | the blind judge of a round |
| [`print-plater`](../agents/print-plater.md) | PASS · NEEDS_REDESIGN | every plate |
| [`project-documenter`](../agents/project-documenter.md) | KIT_READY · NEEDS_INFO · READY_FOR_REVIEW · COMMITTED | kits before a print, the build log after |
| [`optimizer`](../agents/optimizer.md) | a report | once per closed step: time and tokens |

Each agent's model is in its file's frontmatter and its budget in the file; what each costs a step is in the
`step-coordinator` skill's «Agents and cost».

The rules every CAD agent follows: [`docs/method/cad-rules.md`](method/cad-rules.md). Agents read it, and the
method pages, with `uv run rh rules <page> [--section <n>]` in the project: the version the project pins, whichever
plugin version or assistant reads it.

## Workflow

[`design-loop`](../workflows/design-loop.js): one design worked to a stop, unattended (e.g. overnight): round r00,
blind judge, score, refine rounds, until `rh rounds status` says STOP, the round cap is hit or a product question
comes up. Args `{repo, ws, brief, mesh, maxRounds, fromRound}` (`mesh: true` for a conversion from a mesh, whose
r00 is mesh-to-cad; `fromRound` resumes, from the previous round's score).

## The `rh` command

| Domain | Commands |
|---|---|
| core | `new-project`, `new-design`, `doctor`, `fresh`, `rules`, `figures`, `kit` |
| cad | `rounds`, `verify`, `strength`, `mesh` |
| fab (printing) | `plate`, `print-report` |
| sim | `mjcf`, `walk` |

`uv run rh --help` lists them; `uv run rh <command> --help` gives each one's arguments.

## Helper scripts

[`scripts/`](../scripts/): `usage_report.py` and `hygiene_report.py` (the optimizer), `relink_archive.py` (moving
files to an archive tag), `process_media.py`, `winid.js` (the documenter's photos, videos and window
screenshots, macOS).
