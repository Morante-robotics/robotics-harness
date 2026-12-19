# robotics-harness

**Morante's harness for robotics:** Claude Code agents, skills and Python checks that take a 3D-printed robot from a
brief to a verified, printable, documented build. The parts are designed as code, checked by 21 automatic checks,
judged blind for looks, laid out on print plates, documented as workshop kits, and simulated. Only product decisions
reach you.

[![ci](https://github.com/Morante-robotics/robotics-harness/actions/workflows/ci.yml/badge.svg)](https://github.com/Morante-robotics/robotics-harness/actions/workflows/ci.yml)
[![license: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

<img src="examples/boxed-block/cad/boxed-block/images/verify/assembly-steps.png" width="640" alt="Assembly steps of the worked example, drawn by rh verify --render">

*The worked example's assembly steps, drawn from its verify spec: each part in colour going in, the hex key in red.*

## Quick start

In Claude Code:

```
/plugin marketplace add Morante-robotics/robotics-harness
/plugin install robotics-harness@morante-robotics
```

(One step on recent Claude Code: `/plugin install robotics-harness --marketplace Morante-robotics/robotics-harness`.)

Then start a robot project:

```bash
uvx --from git+https://github.com/Morante-robotics/robotics-harness rh new-project my-robot
cd my-robot && git init && git config core.hooksPath .githooks
uv sync && uv run rh doctor
```

Fill in `harness.toml` (you, your languages, your printer, a private folder), open Claude Code in the project and say
what you want to build. The full walk-through: [docs/getting-started.md](docs/getting-started.md).

## What's inside

| Part | What | Docs |
|---|---|---|
| **Skills** | `step-coordinator` (runs a build step), `step-close` (closes it, turns lessons into checks), `harness-lesson` (sends a lesson upstream), `new-project` | [agents-and-skills](docs/agents-and-skills.md) |
| **Agents** | `cad-designer`, `cad-fixer`, `mesh-to-cad`, `design-reviewer`, `looks-judge`, `print-plater`, `project-documenter`, `optimizer` | [agents-and-skills](docs/agents-and-skills.md) |
| **Workflow** | `design-loop`: one design worked to a stop overnight (round, blind judge, score, refine) | [agents-and-skills](docs/agents-and-skills.md#workflow) |
| **`rh` CLI** | `rounds`, `verify`, `strength`, `mesh`, `plate`, `print-report`, `mjcf`, `walk`, `figures`, `kit`, `fresh`, `doctor`, `new-project`, `new-design` | [checks](docs/method/checks.md) |
| **CAD rules** | the failures not to repeat and the design rules every CAD agent follows | [cad-rules](reference/cad-rules.md) |
| **Project template** | `harness.toml`, `CLAUDE.md`, `cad/` (fits, DFM, bought parts, design template), build log and its style, kits, CI, pre-commit hook | [configuration](docs/configuration.md) |
| **Example** | [`examples/boxed-block`](examples/boxed-block): a complete project the tests run end to end | [getting-started](docs/getting-started.md#4-try-the-worked-example) |

## How it works

```mermaid
flowchart LR
  A[Request] --> B[Plan<br/>validated in code] --> C[Rounds<br/>gates · blind judge · score]
  C --> D[Full check<br/>21 checks] --> E[Plate] --> F[Review] --> G[Workshop kit]
  G --> H((You print<br/>and assemble)) --> I[Build log] --> J[Lessons → checks]
```

- **Gates are code**: plans are validated, designs are checked, rounds are scored with explicit caps.
- **Only product questions reach you** (looks, scale, money, features, print order), all at once, with pictures.
- **Every failure becomes a check**, in the project or, when any project would want it, in the harness.

More: [docs/workflow.md](docs/workflow.md) · the design method [docs/method/cad.md](docs/method/cad.md) ·
simulation [docs/method/simulation.md](docs/method/simulation.md).

## Maturity

Deepest in CAD, verification, strength and printing (built on the
[Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica)); simulation covers crank walkers in
MuJoCo; locomotion, electronics, ROS 2 and physical AI arrive with the next projects. [docs/roadmap.md](docs/roadmap.md).

## Updating and uninstalling

```
/plugin marketplace update morante-robotics
/plugin update robotics-harness@morante-robotics
```

and in each project bump the tag in `pyproject.toml` (`…robotics-harness@vX.Y.Z`), then `uv sync && uv run rh doctor`.
Read the [CHANGELOG](CHANGELOG.md) first: a new check may fail a design that passed before. Uninstall with
`/plugin uninstall robotics-harness@morante-robotics`; a project keeps working with its pinned tools.

How projects use the harness and feed it back, step by step: [docs/improving.md](docs/improving.md).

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
