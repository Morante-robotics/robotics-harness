# robotics-harness

**A harness for 3D-printed robots:** Claude Code agents, skills and Python checks that take a robot from a brief to
a verified, printable, documented build. Parts are designed as code, checked by `rh verify`, judged blind for looks,
laid out on print plates, simulated in MuJoCo and documented as workshop kits. Only product decisions reach you.

[![ci](https://github.com/Morante-robotics/robotics-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/Morante-robotics/robotics-harness/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

<a href="https://github.com/Morante-robotics/spider-bot-replica"><img src="assets/spider-bot.jpg" alt="The Spider-Bot replica built with the harness: a reference mesh rebuilt as parametric CAD, the whole robot as code, a translucent check of its screws and a section through a joint, the robot walking in MuJoCo, a workshop-kit assembly step"></a>

Built with it: [Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica).

## Install and start

You need [Claude Code](https://code.claude.com), [uv](https://docs.astral.sh/uv/), Bambu Studio for plates, and
macOS or Linux. In Claude Code:

```
/plugin marketplace add Morante-robotics/robotics-harness
/plugin install robotics-harness@morante-robotics
```

Then say «start a new robot project with robotics-harness» (the `new-project` skill interviews you and sets it up),
or by hand:

```bash
uvx --from git+https://github.com/Morante-robotics/robotics-harness@v0.12.0 rh new-project my-robot --private ~/robots/my-robot-private
cd my-robot && git init && git config core.hooksPath .githooks
uv sync && uv run rh doctor
```

Fill `harness.toml` (you, your printer; `uv run rh rules configuration`) and `harness.local.toml` (this computer, not
committed), open Claude Code in the project and say what you want to build. The first step is
what study and simulation can settle, before anything is bought or printed. A worked example: [`examples/boxed-block`](examples/boxed-block).

## What's inside

| Part | What |
|---|---|
| **Skills** | `step-coordinator` (runs a build step), `step-close` (closes it, turns lessons into checks), `harness-lesson` (sends a lesson upstream), `new-project` |
| **Agents** | `cad-designer`, `cad-fixer`, `mesh-to-cad`, `design-reviewer`, `looks-judge`, `print-plater`, `project-documenter`, `optimizer` |
| **Workflow** | `design-loop`: one design worked to a stop overnight (round, blind judge, score, refine) |
| **`rh` CLI** | verify, rounds, strength, mesh, plate, sim, walk, viewer, figures, kit, rules… (`uv run rh --help`) |
| **Rules** | [`rules/`](rules): the method and design rules the agents read with `uv run rh rules`, at the version a project pins |
| **Project template** | profile, `AGENTS.md`, `cad/` (fits, DFM, bought parts, design template), build log, kits, CI, pre-commit hook, private folder |

```mermaid
flowchart LR
  A["Brief"] --> B["Plan<br/>validated in code"] --> C["Rounds<br/>gates · blind judge · score"] --> V["rh verify"]
  V --> P["Plates"] --> K["Workshop kit"] --> Y(("You print,<br/>assemble, test"))
  Y --> G["Build log"] --> X["Every failure<br/>becomes a check"]
```

## Updating and uninstalling

`/plugin update robotics-harness@morante-robotics`, then in each project bump the tag in `pyproject.toml` and
`uv sync && uv run rh doctor`; read the [CHANGELOG](CHANGELOG.md) first (a new check may fail a design that passed
before). Uninstall with `/plugin uninstall robotics-harness@morante-robotics`; a project keeps its pinned tools.
Trouble: paste `uv run rh doctor` in an [issue](https://github.com/Morante-robotics/robotics-harness/issues).

## Contributing and license

Lessons from real builds are the main source of changes: [CONTRIBUTING.md](CONTRIBUTING.md); agents working on
this repo read [AGENTS.md](AGENTS.md). MIT ([LICENSE](LICENSE)). The rounds method and the blind judge are adapted
from [3dcodeverse](https://github.com/gaoypeng/3dcodeverse) (Apache-2.0), some printing rules from
[text-to-cad](https://github.com/earthtojake/text-to-cad) (MIT): [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
