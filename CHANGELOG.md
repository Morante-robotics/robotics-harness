# Changelog

All notable changes, newest first. Versions follow [semantic versioning](docs/improving.md#versions).

## Unreleased

### Added
- README «Built with it»: a picture of the Spider-Bot replica, the first project built with the harness.
- README «Improving it from a project»: how a lesson reaches the harness (`harness-lesson`).

- `harness.toml` keys `[project] robot` (the whole robot's design and plates, `cad/<robot>/`, `print/<robot>/`, used
  by the assembly manual and `rh fresh`), `[harness] clone` (where `harness-lesson` puts lessons), `[slicer]
  system_presets` and `bed_type` in the defaults.
- Project template: `AGENTS.md` holds the project's instructions, read by Claude Code through a one-line `CLAUDE.md`
  and by other assistants directly.
- `rh doctor` warns when the Claude Code plugin and the Python tools are different versions, and names the slicer it
  will actually run.
- Test that the worked example and the template keep their shared files identical.
- `rh rules [page] [--section n]`: the CAD rules and method pages as the installed version has them (copied into
  the wheel). Agents and skills read them this way instead of through the plugin's folder, so a project's agents
  follow the rules of the harness version it pins, and other assistants can read them too. A project moves its pin
  when it updates the plugin: the new agents call `rh rules`, which older pins do not have (`rh doctor` warns).

### Changed
- «How it works» and the improvement cycle drawn in rows, readable at README width; README trimmed of what the docs
  already say.
- Workshop kits and the assembly manual are described as one HTML page read on a computer at the bench, not as a
  phone page (nothing in what is generated changes).
- Kits and the manual in the repo are in `[owner] docs_language`; `kit_language` is only the owner's own copy.
- The manual's built-in glossary keeps generic terms only; a robot's own terms go in its notes' `glossary`.
- `rh kit` and `figures.step_pictures` default to English file names and labels.
- `embreex` (core) and `gmsh` (`fea`) are skipped on Linux ARM, which has no wheels for them: the harness installs
  there (without FEA).

### Fixed
- The assembly manual made in a project's `kits/assembly-manual/` was never stamped (the folder was looked up inside
  the installed package), so `rh fresh` called it stale forever and refused every milestone commit.
- `step-close` named two days for old inbox files; `rh fresh` uses three.

## 0.1.0 · 2026-12-19

First release, extracted from the harness that built the
[Spider-Bot replica](https://github.com/Morante-robotics/spider-bot-replica).

### Added
- Claude Code plugin and marketplace: agents `cad-designer`, `cad-fixer`, `mesh-to-cad`, `design-reviewer`,
  `looks-judge`, `print-plater`, `project-documenter`, `optimizer`; skills `step-coordinator`, `step-close`,
  `harness-lesson`, `new-project`; workflow `design-loop`; the CAD rules.
- Python package and `rh` CLI by domain: core (profile, scaffold, doctor, fresh, figures, kits, time budget), cad
  (rounds, 21-check verifier, strength, mesh reference, build helpers), fab (Bambu Studio plates, print report), sim
  (MuJoCo model and walk gate for crank walkers).
- `harness.toml` project profile: owner, languages, printer, slicer, material, private folder, compute limits,
  generated outputs.
- Project template (`rh new-project`) with fits and DFM start values, bought-part modules, design template, build-log
  style, CI and pre-commit hook.
- Worked example `examples/boxed-block`, run end to end by the tests.
- Docs: getting started, configuration, workflow, CAD method, checks, simulation, improving, roadmap.
