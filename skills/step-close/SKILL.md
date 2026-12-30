---
name: step-close
description: Closes one build step of a robotics project worked with robotics-harness after its result is documented - inbox clean, interventions turned into checks, tracking, harness lessons, commits on the owner's go-ahead. Use when a step's build-log entry is written or the owner says a step is done.
---

# Close a build step

Run in order; each line ends with something you can show. Paths: the project's repo and its private folder
(`harness.local.toml` `[private] dir`).

1. **Documented.** The step's entry exists and links its kit; `uv run rh fresh check` passes (no kit without an
   entry, no inbox file older than three days, the manual and every `[outputs.*]` current). Open items hold only what
   is left. An entry that closes is pruned (`uv run rh rules style --section Length`).
2. **Decisions placed.** Every «Decided, not planned yet» item of the step in `datasheet.md` §0 is in a plan or still
   open in Open items; §0 says only where things stand (`uv run rh fresh check` WARNs when it reads as a journal).
3. **Intervention log.** Every `routine` row of the step in `interventions.csv` has its `covered by` filled with the
   check (`rh verify`), `rh rounds validate` rule or agent-file line that now catches it, written in this step; a
   row nothing can cover says why. Count `routine` / `product`. **Questions**: count `asked-product` /
   `asked-routine`; every `asked-routine` row (engineering the owner was asked) is a lesson like a `routine` one: the
   rule, brief key or agent line that would have let the coordinator decide it.
4. **Harness lessons.** Tag each `routine` row and each print failure of the step: *project* (a fit, a spec entry, a
   number: it stays in this repo) or *harness* (any project would want it, and it was seen twice or spoiled a print; seen once, it stays here).
   Every *harness* one goes to the `robotics-harness:harness-lesson` skill, which turns it into a change of the
   harness on a branch. List them for the owner in the report; nothing upstream is pushed without their go-ahead.
5. **Prune.** Checks and fits whose design or measurement is gone leave `cad/fits.py` and the specs; an `assumed`
   fit takes the nearest measured one.
6. **Tracking** (`tracking.md` in the private folder): the phase's state, «done when» ticked with
   the evidence in a few words, pending = Open items, a metrics row (days, routine and product corrections, prints until it works). Purchases and study items are the owner's.
7. **Commit** the repo (each change with its reason) on the owner's go-ahead; push; read CI (the `verify-report`
   artifact, not the badge).
8. **Memory**: only a preference or decision of the owner's found nowhere else; correct any memory the step made
   wrong. A preference about how the harness works goes to `harness.toml` or a harness lesson, not memory.
9. **Report** to the owner, ≤ 8 lines: what closed, the counts, the harness lessons and
    their branch, what the next step is, and whether to start it in a new session (past ~60 % context: yes). The next
    step starts by updating the harness (`/plugin update robotics-harness@morante-robotics`, the new tag in
    `pyproject.toml`'s pin, `uv sync`) when a lesson was released.
10. **Last step of the project**: propose to the owner, in order, `BUILD.md` (10–15 steps without dead ends, from
    the build log), `bom.md` (part, quantity, price, where, which printed part) and a GitHub release `v1` with
    everything printable and the BOM; the project-documenter writes them on their yes. Mid-build tags only when a
    video or post links to the repo.
