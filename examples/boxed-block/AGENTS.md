# boxed-block

Instructions for the AI assistant working on this project (Claude Code reads them through `CLAUDE.md`;
Codex, Cursor, Gemini CLI, Copilot and others read this file directly).

This project is worked with [robotics-harness](https://github.com/Morante-robotics/robotics-harness): its agents
design, check, plate and document; the main session coordinates and talks to the owner.

## How a build step runs

With Claude Code and the robotics-harness plugin, the skills and agents below are installed. With another assistant,
read the same files from the harness repo (`skills/<name>/SKILL.md`, `agents/<name>.md`) and follow them; the `rh`
tools work the same everywhere, and `uv run rh rules` prints the design rules and method pages of the pinned version.

1. **Load the `robotics-harness:step-coordinator` skill** at the start of every build step (CAD, print, assembly,
   test). It holds the pipeline, the gates and what the owner gets without asking.
2. The work goes to the harness agents (`robotics-harness:cad-designer`, `cad-fixer`, `design-reviewer`,
   `looks-judge`, `mesh-to-cad`, `print-plater`, `project-documenter`, `optimizer`).
3. A step ends with the `robotics-harness:step-close` skill: documented, lessons turned into checks, harness lessons
   sent upstream (`robotics-harness:harness-lesson`).

## Where things are

| What | Where |
|---|---|
| Profile: owner, languages, printer, slicer, material | `harness.toml` |
| This computer: private folder, slicer install, harness clone, limits (not committed) | `harness.local.toml` |
| Rules for every design (axes, layout, fits) | `cad/README.md`, `cad/fits.py`, `cad/dfm.py`, `cad/_template/` |
| Bought parts and measurements | `hardware.md`, `cad/cots/`, `measurements.csv` |
| Build log and its style; what AI did | `build-log.md`, `build-log/`, `build-log/STYLE.md`; `ai-log.md` |
| Workshop kits, print plates, simulation | `kits/`, `print/`, `sim/` |
| Private plan, tracking, intervention log, references, inbox | `harness.local.toml` `[private] dir` (outside the repo) |

## Rules that always apply

- One rule has one home: procedures in the harness's skills and agents, facts in this repo, the owner's preferences
  in `harness.toml` or their own `CLAUDE.local.md` (not committed).
- Nothing private (plan, tracking, raw footage, local paths, `.claude/`, `CLAUDE.local.md`) goes into the repo.
- Commit and push only with the owner's go-ahead.
