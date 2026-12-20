# robotics-harness

**A harness for 3D-printed robots:** Claude Code agents, skills and Python checks that take a 3D-printed robot from a
brief to a verified, printable, documented build. The parts are designed as code, checked by 21 automatic checks,
judged blind for looks, laid out on print plates, documented as workshop kits and an assembly manual, and
simulated. Only product decisions
reach you.

[![ci](https://github.com/Morante-robotics/robotics-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/Morante-robotics/robotics-harness/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Built with it

<a href="https://github.com/Morante-robotics/spider-bot-replica"><img src="docs/showcase/spider-bot.jpg" alt="The Spider-Bot replica built with the harness: a reference mesh rebuilt as parametric CAD, the whole robot as code, a translucent check of its screws and a section through a joint, the robot walking in MuJoCo, a workshop-kit assembly step"></a>

[Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica): a reference mesh rebuilt as
parametric CAD, the whole robot as code, its checks, its walk in MuJoCo and its workshop kit.

## Quick start

In Claude Code:

```
/plugin marketplace add Morante-robotics/robotics-harness
/plugin install robotics-harness@morante-robotics
```

(Or from a terminal, in one step: `claude plugin install robotics-harness --marketplace Morante-robotics/robotics-harness`.)

Then start a robot project:

```bash
uvx --from git+https://github.com/Morante-robotics/robotics-harness@v0.6.0 rh new-project my-robot
cd my-robot && git init && git config core.hooksPath .githooks
uv sync && uv run rh doctor
```

Fill in `harness.toml` (you, your languages, your printer) and `harness.local.toml` (this computer's paths, not
committed), open Claude Code in the project and say
what you want to build. The full walk-through: [docs/getting-started.md](docs/getting-started.md).

## What's inside

| Part | What | Docs |
|---|---|---|
| **Skills** | `step-coordinator` (runs a build step), `step-close` (closes it, turns lessons into checks), `harness-lesson` (sends a lesson upstream), `new-project` | [agents-and-skills](docs/agents-and-skills.md) |
| **Agents** | `cad-designer`, `cad-fixer`, `mesh-to-cad`, `design-reviewer`, `looks-judge`, `print-plater`, `project-documenter`, `optimizer` | [agents-and-skills](docs/agents-and-skills.md) |
| **Workflow** | `design-loop`: one design worked to a stop overnight (round, blind judge, score, refine) | [agents-and-skills](docs/agents-and-skills.md#workflow) |
| **`rh` CLI** | `rounds`, `verify`, `strength`, `mesh`, `plate`, `print-report`, `mjcf`, `walk`, `viewer`, `figures`, `kit`, `fresh`, `rules`, `doctor`, `new-project`, `new-design` | [checks](docs/method/checks.md) |
| **CAD rules** | the failures not to repeat and the design rules every CAD agent follows | [cad-rules](reference/cad-rules.md) |
| **Project template** | `harness.toml` and `harness.local.toml` (this computer, not committed), `AGENTS.md` (read by Claude Code through `CLAUDE.md` and by other assistants directly), `cad/` (fits, DFM, bought parts, design template with its decisions section), build log and its style, `ai-log.md`, kits, CI, pre-commit hook; the private folder (plan, tracking, interventions) with `--private` | [configuration](docs/configuration.md) |
| **Example** | [`examples/boxed-block`](examples/boxed-block): a complete project the tests run end to end | [getting-started](docs/getting-started.md#4-try-the-worked-example) |

## How it works

```mermaid
flowchart TB
  subgraph design["1 · Design: agents, unattended"]
    direction LR
    A["Request"] --> B["Plan<br/>validated in code"] --> C["Rounds<br/>gates · blind judge · score"] --> V["Full check<br/>22 checks"]
  end
  subgraph build["2 · Build: you print and assemble"]
    direction LR
    P["Print plates<br/>least support"] --> R["Review<br/>fresh eyes"] --> K["Workshop kit<br/>one page per step"] --> Y(("Print and<br/>assemble")) --> T["Test in stages<br/>calibrate: optional"]
  end
  subgraph learn["3 · Learn: every failure becomes a check"]
    direction LR
    G["Build log"] --> X["Lessons → checks<br/>in the project"] --> H["harness-lesson<br/>next harness release"]
  end
  design --> build --> learn
```

- **Gates are code**: plans are validated, designs are checked, rounds are scored with explicit caps.
- **An interview, then a plan**: the product brief once, each step's plan in plan mode; engineering is decided and
  reported, and only buying, visible looks, results and scope reach you, all at once, with pictures.
- **Simulation before coupons**: what a part does in use is tested in MuJoCo; a coupon only for what the print decides.
- **Tested in stages on the real robot**, each stage with its «stop if»; calibrating the simulation on it is offered,
  never required.
- **Every failure becomes a check**, in the project or, when any project would want it, in the harness.

More: [docs/workflow.md](docs/workflow.md) · the design method [docs/method/cad.md](docs/method/cad.md) ·
simulation [docs/method/simulation.md](docs/method/simulation.md).

## Improving it from a project

Every failure in a real build becomes a check: `step-close` sorts each lesson into *this project* or *the harness*,
and `harness-lesson` turns the harness ones into a branch of your clone with a test, released only on your
go-ahead. Mid-step, say «this should be in the harness». The method: [docs/improving.md](docs/improving.md).

## Maturity

Deepest in CAD, verification, strength and printing (built on the
[Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica)); simulation covers crank walkers in
MuJoCo; locomotion, electronics, ROS 2 and physical AI arrive with the next projects. [docs/roadmap.md](docs/roadmap.md).

## Updating and uninstalling

`/plugin update robotics-harness@morante-robotics`, then in each project bump the tag in `pyproject.toml` and
`uv sync && uv run rh doctor` (read the [CHANGELOG](CHANGELOG.md) first: a new check may fail a design that passed
before). Uninstall with `/plugin uninstall robotics-harness@morante-robotics`; a project keeps its pinned tools.
Details: [docs/improving.md](docs/improving.md#the-cycle).

## Trouble

`uv run rh doctor` in the project; paste its output in an [issue](https://github.com/Morante-robotics/robotics-harness/issues)
with the command that failed.

## Contributing

Lessons from real builds are the main source of changes: [CONTRIBUTING.md](CONTRIBUTING.md). Agents working on this
repo read [AGENTS.md](AGENTS.md).

## License

MIT ([LICENSE](LICENSE)). The rounds method and the blind judge are adapted from
[3dcodeverse](https://github.com/gaoypeng/3dcodeverse) (Apache-2.0), some printing rules from
[text-to-cad](https://github.com/earthtojake/text-to-cad) (MIT): [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
