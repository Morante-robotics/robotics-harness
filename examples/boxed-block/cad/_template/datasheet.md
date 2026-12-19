# <Design> datasheet

The one page an agent reads first: status, where each topic lives (file and section), the commands. It points at
numbers in code (`../fits.py`, the build file's parameters) and never copies them. Updated by whoever
changes the design, in the same change.

## 0. Decided, not planned yet

The owner's decisions on this design, written in the same turn they are made, before any agent is launched. A row
leaves when a plan carries it; this section says only where things stand.

| Date | Decided | The owner's words | What follows |
|---|---|---|---|

## Status (<date>)

| Part | Built by | Spec | Last full check |
|---|---|---|---|

## Where to read, by task

| Task | Read | Section |
|---|---|---|

## Commands (from the project root)

```bash
uv run rh rounds validate cad/<design>   # after every plan edit, until PASS
(cd cad/<design> && uv run python build.py --part <name>)
uv run rh verify cad/<design>/verify.py --smoke --only <part>   # after every fix (seconds)
uv run rh verify cad/<design>/verify.py --out cad/<design>/verify-result.txt --render cad/<design>/images/verify   # once, at the end
uv run rh rounds round cad/<design> <n>   # pack round n for the judge; then score
```
