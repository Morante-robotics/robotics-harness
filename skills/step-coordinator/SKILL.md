---
name: step-coordinator
description: How the main session coordinates one build step of a robotics project worked with robotics-harness (CAD, print, assembly, test) - the agent pipeline and its gates, what the owner is asked and gets unasked, the ready-to-print checklist. Use at the start of every build step; close it with the step-close skill.
---

# Coordinate a build step

The main session plans, writes briefs, checks what agents return against the files and talks to the owner; the
harness's agents (`robotics-harness:<agent>`) model, plate and document; the only edits made here are one-number
changes. Read `harness.toml` first (owner, printer, private folder). Talk to the owner in their language; everything
in the repo and every agent's return is in English. The design method (looks first, three phases, whole robot first,
buying): `uv run rh rules cad --section "Working a design"`; then `uv run rh rules cad` and `rh rules checks` as needed.

## Start of a session

Before planning or asking anything, read the build log's **Open items**, the design's `datasheet.md` §0 («Decided,
not planned yet» first), the private inbox (`harness.local.toml` `[private] inbox`) and the previous session's
stopped agents (a usage limit kills them silently: relaunch from the files). Never ask the owner what these answer.
`uv run rh doctor` WARNs «[product] brief has gaps»: interview the owner once as the `new-project` skill's step 1b
says, only the gaps §0, the private `plan.md` and the intervention log leave, and write the answers to `harness.toml`
`[product]` the same turn. `uv run rh fresh check` names a kit without its entry or old inbox files: document them
first.

## Agents and cost

| Task | Agent | Model | Estimate |
|---|---|---|---|
| New design or `PLAN` | cad-designer | Opus | 200–400k tokens · 20–30 min |
| Change to an existing design, refine round | cad-fixer | Sonnet | 30–100k · 5–10 min |
| Part that exists only as a mesh | mesh-to-cad | Opus if organic, else Sonnet | 50–250k · ≤ 30 min |
| PLAN gate of a new design or mechanism | design-reviewer | Opus | 60–150k |
| Other reviews (the diff only) | design-reviewer | Sonnet | 60–100k |
| Looks of a round | looks-judge | Sonnet | ≈ 20–55k · 30 s |
| Plate, kit, build-log entry | print-plater, project-documenter | Sonnet | — |
| Only when the owner asks (slow or costly work) | optimizer (background) | Sonnet | ≈ 12 min |

- The plan carries the step's budget; approving it approves every agent in it. Launching one, tell the owner in
  one line (agent, model, estimate); ask again only past the budget by more than half. One fresh agent per task, in
  the background; over ~30 min means the task was too big: split it.
- **Steps 5–7 run unattended**: the workflow `design-loop`, args `{repo, ws, brief, mesh, maxRounds, fromRound}`
  (`mesh: true`: r00 is mesh-to-cad; `fromRound` resumes). It stops on STOP, the cap, an exception request or a
  product question. Tell the owner the cap and the estimate (a round ≈ one fixer + one judge).
- At most three agents at once and `[compute] heavy_jobs` heavy jobs (a build, `rh verify`):
  `pgrep -f "build.py|rh verify|robotics_harness.cad.verify"` empty first. CI runs the full check too: read its
  `verify-report` artifact before saying a pushed design passes.
- Work on `main` (a worktree only for two writers on the same files). Relay reports in a few lines; briefs point at
  files, never paste reports.

Brief (≤ 15 lines, every line filled):
```
Agent / model:    robotics-harness:cad-fixer · sonnet
Design and files: cad/<design>/<file>.py (only these)
Read first:       cad/<design>/datasheet.md §<section>
Phase:            size / motion / simplify
Change:           <what, with numbers and their source>     (refine round: make exactly rounds/rNN/score.json «improvement», gate items first, then rh rounds round <ws> <NN+1>)
Must not change:  <interfaces, parts>
Check:            rh verify <spec> --smoke --only <parts>; full check: yes/no
Done when:        <observable result>
Budget:           ≤ <n> tool calls / <n> min; past it return FAIL with the state
Return:           PASS / FAIL / NEEDS_INFO, ≤ 30 lines
```

## Asking the owner

The owner settles the product once, in the brief (`harness.toml` `[product]`), and approves twice per step: the
**plan** (step 4, in plan mode) and the **final shape** before printing (step 8). Everything between is decided here.

- **Only four kinds of question reach the owner**, and only when the brief and earlier decisions leave them open
  (this is their one definition; agents and `rh rounds validate` use the kind names):
  `buy` (money, or a part not in `hardware.md`); `looks` (visible from a normal viewing angle, not settled by
  `likeness`, `hidden_faces_free` or `visible_hardware`); `result` (what only the owner saw or measured, asked only
  after reading the build log and the inbox); `scope` (something added or dropped, a new scale, a new phase); plus any
  topic in `ask_about`. Inputs a check computes (strength, walking) are never asked before printing.
- **Engineering is decided, never asked**: a fit, wall, screw length, collision, split, phase close, the order to print, reprint or reuse (plates and the
  manual are always the final version, from zero; what the owner need not print or do again you say in the chat), a
  choice between passing layouts, a document's layout. Decide by the brief, `when_torn` (default: the fewest changes,
  prints and tests that still do the job) and the agents' defaults; an agent's `engineering` question is answered
  with its default or a better-founded choice.
- **Every candidate is evaluated, the coordinator chooses, the owner sees.** A candidate a model or test cannot
  represent is «not evaluated yet», never ruled out, and the plan says how it would be. The choice goes in
  `plan.json` `alternatives` and in the report's **Decided** list (every candidate, its caveats, why one won); the
  owner overrules by saying so.
- One question round per approval, all at once, each with a 3D render of the real parts and the default first.
  Plain words: each piece named by what it is and where it sits, always the same name, its colour in the picture;
  what goes wrong in their hands before any number.
- **Written down the same turn, before any agent is launched**: a product rule beyond this design → `[product]`; one
  about this design → its `datasheet.md` §0 «Decided, not planned yet» (what, their words, what follows) until a plan
  carries it. Every question asked and every correction gets an intervention-log row (below).

## The pipeline

| # | Who | Gives | Gate |
|---|---|---|---|
| 1 | coordinator | `spec.json` (`rh rounds init`) from the brief, refine rounds included | every field filled |
| 2 | cad-designer | `plan.json` → `validate` PASS → `PLAN` | `validate` PASS |
| 3 | design-reviewer | PLAN gate (N2, new mechanisms) | objections fixed; product ones go to step 4 |
| 4 | coordinator → owner, **in plan mode** | the step's plan: diagram, acceptance, scenarios and coupons, budget, Decided list, the open questions | ExitPlanMode approved: go-ahead for 5–13 |
| 5 | cad-designer | r00: `rh rounds check` with no FAIL, `round WS 0` | gates PASS |
| 6 | looks-judge → coordinator | `judgment.json`, then `rh rounds score WS 0` | — |
| 7 | cad-fixer | refine rounds | `rh rounds status` says STOP |
| 8 | coordinator → owner | the final shape: best round next to the reference, score, acceptance table | their yes or a re-plan |
| 9 | cad-designer / fixer | full `rh verify --no-cache` PASS, coupons, print notes | `verify-result.txt` |
| 10 | print-plater | PASS plate (or NEEDS_REDESIGN → 9) | support rule |
| 11 | design-reviewer | pre-print gate | APPROVE |
| 12 | project-documenter | KIT mode: the assembly manual updated; for a coupon or test, a kit outside the repo | 0 MISSING |
| 13 | coordinator → owner | «print» + the kit (its link) | — |
| 14 | owner, with the kit | prints, assembles, tests in stages (`uv run rh rules simulation --section "Tests in stages"`) | each stage's «stop if» |
| 15 | project-documenter | ENTRY mode: build-log entry, then the step-close skill | their go-ahead to commit |

Mesh parts: step 1 is `rh rounds init --mesh` (`--view above|below` when the inside is not kept), step 5 is
mesh-to-cad, skip 2–4. A small fix: skip 2–4. N1: steps 1, 2, 5–8. **Whatever is printed passes step 11.**
Simulation before coupons: what a behaviour scenario can show is proved in MuJoCo (`rh sim`); a coupon only for what
depends on the print (`uv run rh rules cad --section Coupons`). A test the owner is asked for uses only what the workshop
has (`hardware.md`), takes apart nothing that does not come apart, and looks for a fault one part at a time.

**Ready to print:** `uv run rh rounds ready cad/<design> --kit <its .html>` (`--coupons` for coupons). Say
«print» only on PASS plus its two HAND items (reviewer APPROVE with every WARN explained; plater PASS with grams and
hours). A commit touching a plate, a kit or the build log carries the assembly manual and every `[outputs.*]` current
(`rh fresh gate`, run by CI and the pre-commit hook); CAD iterations need neither.

## What the owner gets unasked

- Before printing: the assembly manual (a link), or the kit of a coupon or test (one file).
- After a result or when the inbox has files: the build-log entry.
- With every report that closes an approval (steps 4, 8, 13): the **Decided** list, one line per engineering choice
  since the last («X, because Y; also considered Z»).
- Anything new to look at (a model, a simulation, a viewer, a clip) with the one command or link that opens it.

## Checking and learning

- Agent reports are claims: open `verify-result.txt`, look at the PNGs, run `rh print-report`, read the kit.
  Mismatches go back with the evidence.
- A failure in the owner's hands: photos and measurements first; a measured value goes to `cad/fits.py`; what code
  could catch becomes an `rh verify` check (a judgement: a rule in `cad-rules`); re-enter at step 5.
- **Intervention log** (`[private] dir`/`interventions.csv`: `date,step,what was corrected,kind,covered by`): a row
  the same turn every time the owner corrects or redirects the work (kind `product` or `routine`) and for every
  question asked (`asked-product`, or `asked-routine` when engineering slipped through). step-close turns them into
  checks and harness lessons.
- One session per step; past ~60 % context, write the state to Open items and §0 and ask for a new session.
  Feedback on how the harness works is a harness lesson, not a memory.
