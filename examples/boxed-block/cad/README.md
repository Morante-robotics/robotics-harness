# CAD

Every printed part is modelled in code ([build123d](https://github.com/gumyr/build123d)), one folder per design; no
printed part is a mesh (a part that exists only as a mesh is converted first: the harness's `mesh-to-cad` agent). How
a design is made and checked (rounds, the checks, bought parts, strength, simulation): the harness's
[method docs](https://github.com/Morante-robotics/robotics-harness/tree/main/docs/method).

## Conventions

| What | Rule |
|---|---|
| Units | Millimetres, degrees in arguments, radians inside the maths |
| Axes | **Z up**; write here which way is forward and which side is +X once the robot has a front |
| Origin | Write here where the robot's origin is; each part is exported in its own print frame |
| Clearances | Only from [`fits.py`](fits.py), measured on real prints |
| Bought parts | Only from [`cots/`](cots/) (each item is a row of [`../hardware.md`](../hardware.md) first) |
| Names | kebab-case folders and parts, numbered front to rear |

## A design folder

Start one with `uv run rh new-design <name>` (it copies [`_template/`](_template/)). Every design has the same files:

| File | What it is |
|---|---|
| `datasheet.md` | Read first: where it stands, the numbers other work needs, the commands |
| `README.md` | What it is, its parts, how to print and assemble it |
| `spec.json` | The request: purpose, must-haves, dimensions and their sources (`rh rounds init`) |
| `plan.json` | The plan: parts, joints, assembly, alternatives, acceptance tests; checked by `rh rounds validate` |
| `design-plan.md` | The plan as tables, generated from `plan.json` |
| `build.py` | The parametric model, parameters at the top with their sources |
| `out/` | STEP and STL of every part, written by `build.py` (not in git until a version is printed) |
| `verify.py` | The `rh verify` spec: parts, motion, joints, assembly, strength, walking |
| `verify-result.txt` | The last full verification (`PASS`, not `PARTIAL`) |
| `design-review.md` | The reviewer's pre-print check, each point with its number or picture |
| `images/` | Figures made by scripts (`rh figures`, `rh verify --render`) |

## Build and check (from the project root)

```bash
uv sync                                                          # once
(cd cad/<design> && uv run python build.py)                      # every part into out/ (--fine for the printed STL)
uv run rh verify cad/<design>/verify.py --smoke --only <part>    # after every fix: seconds
uv run rh verify cad/<design>/verify.py --out cad/<design>/verify-result.txt --render cad/<design>/images/verify   # once, at the end
uv run rh figures cad/<design>/verify.py cad/<design>/images
```

## What is kept in git

- STL and STEP of a part when that version is printed, and at milestones.
- A print plate (`../print/<group>/*.3mf`) once, for the version that was printed.
- Generated helper meshes are not committed: the script that writes them is.
