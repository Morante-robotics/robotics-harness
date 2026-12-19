# Changelog

All notable changes, newest first. Versions follow [semantic versioning](docs/improving.md#versions).

## Unreleased

### Added
- README «Built with it»: a picture of the Spider-Bot replica, the first project built with the harness.
- README «Improving it from a project»: how a lesson reaches the harness (`harness-lesson`).

### Changed
- «How it works» and the improvement cycle drawn in rows, readable at README width.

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
