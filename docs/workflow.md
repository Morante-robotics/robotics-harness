# The workflow

A robot is built in **build steps**: a design, a print, an assembly, a test. Each step runs the same pipeline. The
main Claude session coordinates; agents with fresh context do the work; code decides everything a check can decide;
the owner decides only the product: once in the brief (`harness.toml` `[product]`, from an interview when the project
starts), then twice a step, the plan and the final shape.

```mermaid
flowchart LR
  A[Request<br/>spec.json from the brief] --> B[Plan<br/>plan.json]
  B -->|rh rounds validate| C{Owner, in plan mode:<br/>the plan + open product questions}
  C --> D[Round r00<br/>build + gates]
  D --> E[Blind looks judge]
  E --> F[Score]
  F -->|improvement list| D
  F -->|STOP| G{Owner:<br/>the final shape}
  G --> H[Full check<br/>rh verify]
  H --> I[Plate<br/>rh plate]
  I --> J[Pre-print review]
  J --> K[Workshop kit]
  K --> L((Owner prints,<br/>assembles))
  L --> T[Tests in stages<br/>each with its stop-if]
  T -.->|optional| Q[Calibrate<br/>rh walk --compare]
  T --> M[Build-log entry]
  Q --> M
  M --> N[Step close<br/>lessons → checks]
  N -.->|harness lessons| O[(robotics-harness)]
```

## Who does what

| Role | Who | Never |
|---|---|---|
| Coordinator | the main session, with the `step-coordinator` skill | models, plates or documents itself (one-number edits only) |
| Designer | `cad-designer` (new) · `cad-fixer` (change) · `mesh-to-cad` (from a mesh) | polishes looks on its own: the judge decides what to polish |
| Judge | `looks-judge`: sees only a brief and pictures | sees the code or the designer's reasoning |
| Reviewer | `design-reviewer`: the PLAN gate and the pre-print gate | edits |
| Plater | `print-plater`: orientation, least support, grams and hours | changes geometry |
| Documenter | `project-documenter`: kits before a print, the build log after | invents a number |
| Optimizer | `optimizer`: once per closed step, measured savings only | applies what the owner did not pick |
| Owner | the brief; the plan and the final shape each step; buying, visible looks the brief leaves open, results, scope; prints, assembles, tests | is asked engineering (fits, splits, screws, phase closes, print order), what a check or a simulation can answer, or to measure before printing |

## The rules that make it work

- **Gates are code.** A plan is validated (`rh rounds validate`), a design is checked (`rh verify`, 22 checks), a
  round is scored with explicit caps. Agent reports are claims until the files show them.
- **Only four kinds of question reach the owner** (buying, visible looks the brief leaves open, results only they
  have, scope), all at once, each with a picture of the real parts. Engineering is decided and reported in a
  **Decided** list they can overrule. Answers are written down in the same turn (`[product]`, `datasheet.md` §0, the
  intervention log), and every question asked is counted at step close.
- **Simulation before coupons.** Whether a part sits, stays put, comes off or is guided is a behaviour scenario in
  MuJoCo (`rh sim`, check 22); a coupon is printed only for what depends on the print (fits, snaps, layers, surface,
  threads, friction, cycles).
- **Top-down**: size from measured minimums, then motion, then simplify; looks first (N1 form before N2 print);
  the whole robot before any part is printed.
- **Test in stages, calibrate if wanted.** After assembly the robot is tested unpowered, then powered off the table,
  then walking, each stage with its «stop if». Calibrating the simulation on the real robot (weigh it, time it) is
  offered once and may be declined; measured values replace the estimates.
- **Fast loops**: any build or check over the time budget is a bug; `--smoke` after every fix, the full check once.
- **Every failure becomes a check.** A print that fails in the owner's hands is measured, the value goes to
  `fits.py`, and what code could have caught becomes a check. At step close, the lessons any project would want go
  to the harness ([improving.md](improving.md)).

The step-by-step tables (agents, costs, the 15-step pipeline, the brief format) are in the
[`step-coordinator` skill](../skills/step-coordinator/SKILL.md); the design method in [method/cad.md](method/cad.md).
