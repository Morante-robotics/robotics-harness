# Working on robotics-harness

Instructions for an AI agent (or a person) changing this repo. Using the harness in a project is another thing:
that is the plugin's skills and [rules/](rules/).

## Layout

| Path | What | Loaded by |
|---|---|---|
| `.claude-plugin/` | plugin and marketplace manifests (the plugin is this repo's root) | Claude Code |
| `agents/` | one `.md` per agent: **only agents here** (the folder is scanned recursively) | Claude Code |
| `skills/<name>/SKILL.md` | one folder per skill; deep material in `references/` beside it | Claude Code |
| `workflows/` | workflow scripts | Claude Code |
| `scripts/` | helpers the agents run through `${CLAUDE_PLUGIN_ROOT}/scripts/`: `usage_report.py`, `hygiene_report.py` (optimizer), `relink_archive.py`, `process_media.py`, `winid.js` (documenter, macOS) | agents |
| `src/robotics_harness/` | the Python package and the `rh` CLI, by domain: `core/`, `cad/`, `fab/`, `sim/`; `rh verify` is the package `cad/verify/` (`base`, `motion`, `assembly`, `printing`, `features`, `run`) | uv |
| `src/robotics_harness/templates/project/` | what `rh new-project` copies | `rh` |
| `src/robotics_harness/templates/private/` | the private folder `rh new-project --private` makes | `rh` |
| `examples/` | worked examples: only what differs from `rh new-project` (profile, hardware, README, designs); the tests make each project and run it end to end | pytest |
| `tests/` | one test file per module or behaviour; every check's failing and passing case | pytest |
| `rules/` | the method and rule pages `rh rules` prints, one per domain (the wheel carries a copy) | agents |
| `README.md` | the only page for people: no other docs for people | people |

## Rules

- **One rule, one home.** A rule lives in exactly one agent, skill, `rules/cad-rules.md` or code; others point
  at it. Facts about a project never live here.
- **Nothing personal or project-specific in code or prompts**: who the owner is, printer, slicer,
  material, paths and limits come from the project's `harness.toml` (`core/config.py`); a project's own numbers from
  its `cad/` package. Example values in docs are generic. No local paths, names, emails or private files, ever.
- **Agents refer to each other by plain name** in prose and by `robotics-harness:<name>` where a tool needs the id
  (the workflow's `agentType`).
- **Widen before adding** ([CONTRIBUTING.md](CONTRIBUTING.md) «Where a change goes»). `cad/checks.py` is the one list of checks.
- **Every check fails on a real failure**: a new or widened check comes with a test that builds the failing case synthetically
  and a fix case that passes.
- **No docs for people beyond the README.** Method and rules go to their page in `rules/` (served by `rh rules`);
  prompts stay within the sizes `tests/test_prompts.py` allows.
- English everywhere in this repo.

## Before a commit

```bash
uv run pytest -q                 # includes examples/boxed-block end to end
uvx ruff check --select F --exclude src/robotics_harness/templates,examples src tests   # as CI does
claude plugin validate .
```

and a look for personal strings (`git grep -nIE "/Users/|@gmail|iCloud"` must be empty). Versions move together:
`pyproject.toml`, `.claude-plugin/plugin.json`, `src/robotics_harness/__init__.py`, the marketplace's `ref` and the
`uvx --from …@vX.Y.Z` commands ([CONTRIBUTING.md](CONTRIBUTING.md), `tests/test_versions.py`).
