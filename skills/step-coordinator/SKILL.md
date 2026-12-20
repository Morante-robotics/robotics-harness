---
name: step-coordinator
description: How the main session coordinates one build step of a robotics project worked with robotics-harness (CAD, print, assembly, test) - the agent pipeline and its gates, what the owner is asked and what they get unasked, keeping their decisions, the ready-to-print checklist, and how a lesson becomes a check. Use at the start of every build step; close the step with the step-close skill.
---

# Coordinate a build step

The main session plans, writes briefs, checks what agents return against the files and talks to the owner. The
harness's agents (`robotics-harness:<agent>`) model, plate and document; the only edits made here are one-number
changes. The project's `harness.toml` says who the owner is, which language to talk to them in (`[owner]
chat_language`), the printer and the private folder: read it first.

How a design is worked and checked (rounds, gates, checks, mesh conversion, milestone outputs):
`uv run rh rules cad` and `uv run rh rules checks`. Design rules the CAD
agents follow: `uv run rh rules cad-rules`.

## Start of a session

Before planning or asking anything, read the build log's **Open items**, the design's `datasheet.md` §0 («Decided,
not planned yet» first), the private inbox (`harness.local.toml` `[private] inbox`) and the previous session's stopped
agents (a usage limit kills them silently; relaunch from the files). Never ask the owner what these answer.
**No brief yet** (`uv run rh doctor` WARNs «[product] brief has gaps»): before this step's plan, interview the owner
once as the `new-project` skill's step 1b says, asking only the gaps that §0, the private `plan.md` and the
intervention log do not already answer; write the answers to `harness.toml` `[product]` the same turn.
`uv run rh fresh check` names a kit without its entry and old inbox files: document them first. `uv run rh doctor`
when anything about the environment is in doubt.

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
| Once per closed step, after its commit | optimizer (background) | Sonnet | ≈ 12 min |

- The step's plan carries its budget (agents, models, tokens, minutes, from the table above); approving the plan
  approves every agent in it. Launching one, tell the owner in one line (agent, model, estimate) and go on; ask again
  only when the step is heading past its budget by more than half. One fresh agent per task, in the background; over
  ~30 min means the task was too big: split it.
- **Steps 5–7 run unattended** after the owner's go-ahead on the plan: the plugin's workflow `design-loop`, args
  `{repo, ws, brief, maxRounds, fromRound}` (`fromRound` resumes, from the previous round's score); it stops on
  STOP, the cap or a product question. Tell the owner the cap and the
  estimate (a round ≈ one fixer + one judge); keep the computer awake for a night run.
- At most three agents at once and **`[compute] heavy_jobs` heavy jobs at a time** (a build, `rh verify`):
  `pgrep -f "build.py|rh verify|robotics_harness.cad.verify"` empty first. The full check also runs in CI: read its
  `verify-report` artifact before saying a pushed design passes.
- Work on `main`; a worktree only when two writers would touch the same files.
- Relay agent reports in a few lines; point later briefs at files, never paste reports into them.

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
**plan** (pipeline step 4, in plan mode) and the **final shape** before it is printed (step 8). Everything between is
decided here (DeepMind's physics-verified robot: 43 of its 65 human interventions were routine engineering a check
could have made).

- **Only four kinds of question reach the owner**, and only when the brief and earlier decisions leave them open:
  1. `buy`: money, or a part that is not in `hardware.md` (`budget`, `buy_from`);
  2. `looks`: something visible from a normal viewing angle (`likeness`; with `hidden_faces_free` the underside and
     the inside are never a question) that the brief does not settle or that breaks it (`visible_hardware`);
  3. `result`: what only the owner saw or measured, asked only after reading the build log, the Inbox and its videos;
  4. `scope`: something the robot does added or dropped, a new scale, a new phase of the project.
  Plus any topic in `ask_about`. Anything else is engineering: a fit, a wall, a screw length, a collision, a split,
  which of two passing layouts, closing a design phase, the order to print, reprint or reuse, a document's layout.
- **Engineering is decided here, never asked.** By the brief, `when_torn` (by default: the fewest changes, prints and
  tests that still do the job) and the agents' defaults. An agent's `NEEDS_INFO` or `open_questions` item of kind
  `engineering` is answered with its default (or a better-founded choice) without asking; only the four kinds go on.
  `rh rounds validate` refuses a plan question of kind `engineering`.
- **Every candidate is evaluated, the coordinator chooses, the owner sees.** No candidate is ruled out on a model or
  test that cannot represent it (a simulation that cannot model a cam, a coupon that leaves out the part that
  differs): it is «not evaluated yet» and the plan says how it would be. The choice goes in `plan.json`
  `alternatives` (options, choice, why) and in the step report's **Decided** list: every candidate with its caveats
  and why one won. The owner overrules any of them by saying so; a candidate is put to them only when it is one of
  the four kinds.
- One question round per approval, all open questions at once, each with a 3D render of the real parts and the
  default first. Don't ask what their rules settle: «more or less» like the reference is enough, sub-mm look gains
  are not decisions.
- Plain words: name each piece by what it is and where it sits, the same name every time, its colour in the picture;
  say what goes wrong in their hands before any number. Talk in `[owner] chat_language`.
- A fix that failed twice: the next agent only measures and returns ranked options; the coordinator picks by the
  brief and says so.
- **Every question asked is logged** in the intervention log the same turn, kind `asked-product` (one of the four) or
  `asked-routine` (engineering that slipped through: a lesson for step-close).
- **The owner's answer is written down in the same turn, before any agent is launched**: a product rule that will
  hold beyond this design goes to `[product]`; one about this design to its `datasheet.md` §0 under «Decided, not
  planned yet» (what, their words, what follows) and in the intervention log; once a plan carries it, it leaves §0.
  A decision that lives only in a chat is lost when the session ends.

## How a design is worked

- **Looks first.** The reference model is the spec; the mechanism fits inside the final-looking parts. **N1 form**
  (coarse STL, `min_gap` over the poses) before **N2 print** (`fits.py`, screws, retention, full `rh verify`); decide
  at the lowest level that answers; nothing goes to N2 before the owner approves its shape.
- **A new project starts with a calibration plate** (every feature type) that fills `cad/fits.py` and `cad/dfm.py`
  before any scale is chosen.
- **Top-down, in three phases**: (1) size from the measured minimums;
  (2) motion: the whole mechanism moves with no collision, by large layout moves; (3) simplify, then local problems.
  Name the phase in every brief. The coordinator closes phases 1–3 by their gates and reports each; the owner's call
  is the plan before and the shape at step 8.
- **Buy before designing around it**: a bought part enters a plan only with a live shop listing or `owned:`
  (`rh rounds validate` refuses it otherwise); its body and keep-out come from `cad/cots/`.
- **A local problem is solved whole**: one probe maps every neighbour at every pose; the fix clears all at once.
- **Layout before scale**; a larger scale is offered, never taken alone. A new scale resets the fit tweaks.
- «It fits» only with every part, screw, wire and assembly path counted in code; otherwise «it fits without X, Y».
- Rounds: gates and score are code, never estimated. The judge gets only the `JUDGE INSTRUCTION:` line, verbatim.
  Reference images live in `[private] refs` (`{refs}` in spec.json). Mesh exceptions are the owner's
  (`rh rounds except --reason`).
- Probes and scratch scripts go in the scratchpad, never in the repo.

## The pipeline

| # | Who | Gives | Gate |
|---|---|---|---|
| 1 | coordinator | `spec.json` (`rh rounds init`) from the brief, refine rounds included | every field filled; only the four kinds left for step 4 |
| 2 | cad-designer | `plan.json` → `validate` PASS → `PLAN` | `validate` PASS |
| 3 | design-reviewer | PLAN gate (N2, new mechanisms) | objections fixed; the coordinator decides engineering ones, product ones go to step 4 |
| 4 | coordinator → owner, **in plan mode** | the step's plan: diagram, acceptance, scenarios and coupons, budget, Decided list, the four kinds' questions | ExitPlanMode approved: the go-ahead for steps 5–13 |
| 5 | cad-designer | r00: `rh rounds check` with no FAIL, `round WS 0` | gates PASS |
| 6 | looks-judge → coordinator | `judgment.json`, then `rh rounds score WS 0` | — |
| 7 | cad-fixer | refine rounds | `rh rounds status` says STOP |
| 8 | coordinator → owner | the final shape: best round next to the reference, score, acceptance table | their yes (the second) or a re-plan |
| 9 | cad-designer / fixer | full `rh verify` PASS, coupons, print notes | `verify-result.txt` |
| 10 | print-plater | PASS plate (or NEEDS_REDESIGN → 9) | support rule |
| 11 | design-reviewer | pre-print gate | APPROVE |
| 12 | project-documenter | KIT mode: the assembly manual updated (a step kit only for coupons and tests) | 0 MISSING |
| 13 | coordinator → owner | «print» + the kit (its link) | — |
| 14 | owner, with the kit | prints, assembles, then the staged tests below; calibrating only if they say yes | each stage's «stop if» |
| 15 | project-documenter | ENTRY mode: build-log entry, then the step-close skill | their go-ahead to commit |

**Testing on the real robot (step 14).** The kit (or the manual's «First run») carries the tests in stages, each
with what to look at and its «stop if»; a stop goes back with photos and measurements («Checking and learning»).
1. **Unpowered**: every part goes in as the kit says; the mechanism turns by hand through a whole cycle (a gear
   train only before its geared motor goes in). Stop if anything binds or must be forced.
2. **First power, off the table** (legs or wheels in the air): it turns the walking way, nothing scrapes, the motor
   and the battery are not warm after a minute. Stop if it turns backwards, stalls, smells or heats.
3. **First walk** on the table, filmed. Stop if it tips, a part comes off or it does not go forward.
4. **Calibrating, optional**, after the first walk: offered once, in one line, with its cost (weigh the robot, time
   50 cm, count crank turns in the video: about 10 min). A no is written in the entry and not asked again in the
   step; the simulation stays «estimated». A yes: readings to `measurements.csv` and the spec's `WALK["measured"]`,
   then `rh walk <spec> --compare`; a value off the model is a lesson for step-close (which estimate was wrong?).
Stages that do not apply are skipped (no power in the robot: no stage 2; a coupon has its own test steps).

Mesh parts: step 1 is `rh rounds init --mesh`, step 5 is `mesh-to-cad`, skip 2–4. A small fix: skip 2–4. N1: steps 1,
2, 5–8. **Whatever is printed passes step 11**, however small the round.

**Whole robot first.** Every design is checked inside the whole robot. Nothing is printed or bought until the whole
robot passes. **Simulation before coupons**: whatever a behaviour scenario can show (held, guided, does not
tip, does not collide, the torque suffices) is proved in MuJoCo (`rh sim`, check 22); a coupon only for what depends
on the print itself (cad-designer §4 lists the reasons; `rh rounds validate` refuses a coupon without one). Bought parts: one order once the robot is final, measured on
arrival. Any print proposal must test the plan's next «done when».

**Milestone outputs**: a commit touching a plate, a kit or the build log carries the assembly manual and any
`[outputs.*]` of `harness.toml` current (`rh fresh gate`, run by CI and the pre-commit hook); CAD iterations need
neither.

**Ready to print:** `uv run rh rounds ready cad/<design> --kit kits/<NN-step>/kit.html` (`--coupons` for coupons).
Say «print» only on PASS plus its two HAND items (reviewer APPROVE with every WARN explained; plater PASS with grams
and hours).

## What the owner gets unasked

- Before printing: the assembly manual, or the step kit for a coupon or test (a link; a self-contained `--embed`
  copy, one file, when the owner wants one), in English.
- After a result or when the inbox has files: the build-log entry (ENTRY mode).
- With every report that closes an approval (steps 4, 8, 13): the **Decided** list, every engineering choice made
  since the last one in a line («X, because Y; also considered Z»), so they can overrule any.
- Diagrams (`rh figures`, labels in the owner's language), renders and kits once, at the end of a step.
- Anything new they can look at (a model, a simulation, a viewer, a clip) with the one command or link that opens it,
  in the same message.

## Checking and learning

- Agent reports are claims: open `verify-result.txt`, look at the PNGs, run `rh print-report`, read the kit.
  Mismatches go back with the evidence.
- Full check once, at the end; while working `--smoke` (`--quick` when a moving part changed). A build or check over
  `[compute] budget_s` is a bug to fix, never to wait out.
- Strength (check 20) and walking (check 21) are gates; their inputs are computed from the sliced plates and
  datasheets, never asked of the owner before printing. After the first walk, calibrating is offered once (step 14,
  optional): measured values replace the estimates (`WALK["measured"]`) and `rh walk --compare` sets the model
  next to the robot.
- When something fails in the owner's hands: photos and measurements first; a measured value goes to `cad/fits.py`;
  a failure code could catch becomes an `rh verify` check (a judgement: a row in `cad-rules.md` §0); re-enter at
  step 5.
- **Intervention log** (`[private] dir`/`interventions.csv`: `date,step,what was corrected,kind,covered by`): every
  time the owner corrects or redirects the work, a row the same turn, kind `product` or `routine`; every question
  asked, kind `asked-product` or `asked-routine`. The step-close
  skill turns the `routine` rows into checks and counts them, and sends the ones any project would want to the
  harness (`harness-lesson`).
- One session per step; past ~60 % context, write the state to Open items and §0 and ask for a new session.
- Feedback on how the harness works (an agent's rule, a skill's step) is a harness lesson, not a memory: note it for
  step-close.
