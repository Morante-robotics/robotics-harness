# The workflow

A robot is built in **build steps**: a design, a print, an assembly, a test. Each step runs the same pipeline. The
main Claude session coordinates; agents with fresh context do the work; code decides everything a check can decide;
the owner decides only the product.

```mermaid
flowchart LR
  A[Request<br/>spec.json] --> B[Plan<br/>plan.json]
  B -->|rh rounds validate| C{Owner:<br/>product questions}
  C --> D[Round r00<br/>build + gates]
  D --> E[Blind looks judge]
  E --> F[Score]
  F -->|improvement list| D
  F -->|STOP| G{Owner:<br/>looks right?}
  G --> H[Full check<br/>rh verify]
  H --> I[Plate<br/>rh plate]
  I --> J[Pre-print review]
  J --> K[Workshop kit]
  K --> L((Owner prints,<br/>assembles, measures))
  L --> M[Build-log entry]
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
| Owner | looks, scale, money, features, print order, closing phases | is asked what a check can answer |

## The rules that make it work

- **Gates are code.** A plan is validated (`rh rounds validate`), a design is checked (`rh verify`, 21 checks), a
  round is scored with explicit caps. Agent reports are claims until the files show them.
- **Only product questions reach the owner,** all at once, each with a picture of the real parts. Their answers are
  written down in the same turn (`datasheet.md` §0, the intervention log).
- **Top-down**: size from measured minimums, then motion, then simplify; looks first (N1 form before N2 print);
  the whole robot before any part is printed.
- **Fast loops**: any build or check over the time budget is a bug; `--smoke` after every fix, the full check once.
- **Every failure becomes a check.** A print that fails in the owner's hands is measured, the value goes to
  `fits.py`, and what code could have caught becomes a check. At step close, the lessons any project would want go
  to the harness ([improving.md](improving.md)).

The step-by-step tables (agents, costs, the 15-step pipeline, the brief format) are in the
[`step-coordinator` skill](../skills/step-coordinator/SKILL.md); the design method in [method/cad.md](method/cad.md).
