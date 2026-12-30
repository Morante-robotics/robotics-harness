# Contributing

Most changes come from building robots: a print fails, an owner corrects the work, and the harness learns to catch
it. The `harness-lesson` skill follows this page; people can too.

## Two copies, two speeds

| | In a project (stable) | Working on the harness (development) |
|---|---|---|
| Plugin | `/plugin install robotics-harness@morante-robotics` | `claude --plugin-dir <clone>` for one session |
| Python tools | `pyproject.toml` pins `robotics-harness[all] @ git+…@vX.Y.Z` | `uv run --with-editable <clone> rh …` in the project |
| Changes | none during a build step | on a branch `lessons/<project>-<step>` of the clone |

`<clone>` is the local clone (`harness.local.toml` `[harness] clone`). A project always runs one released version:
lessons are written down during a step, sorted at step close (`step-close`), turned into a branch with tests
(`harness-lesson`), released on the owner's go-ahead (at most one release per closed step), and the project moves to
the new tag at the start of its next step.

## Where a change goes

A lesson changes the harness when it was **seen twice, or it spoiled a print**; seen once, it stays in the project (its row in
`interventions.csv` says so). Then ask, in order:

1. **Which check should have seen it?** The families in `rules/checks.md` ask eight questions. Widen the check that asks this
   one: its next case, its next field. If it did see it and nobody read the warning, the fix is the warning.
2. Only when no check of any family asks the question, a new check: one entry in `src/robotics_harness/cad/checks.py`, and
   the reason in the CHANGELOG next to the raised cap of `tests/test_checks.py`. Prompts and rules pages have caps too
   (`tests/test_prompts.py`): make room before raising one.
3. **What does it replace?** A rule, field or paragraph the change makes unnecessary goes in the same commit.

Pick the lowest home that catches the problem:

| The lesson is… | It goes to | With |
|---|---|---|
| a failure a program can see | the check that should have seen it, in `src/robotics_harness/cad/verify/` (the module of its kind; or `rounds.py validate`, `strength.py`, `sim/`) | a test in `tests/` that builds the failing case synthetically (no project files), fails before and passes after |
| a judgement a designer must make | the rule in its section of `rules/cad-rules.md` | the real failure in plain words, one line at most |
| a step of the method | the one skill or agent that owns it | — |
| a default that differs per person, printer or machine | a `harness.toml` key: `core/config.py` `DEFAULTS` and `rules/configuration.md` | — |
| a number measured on one printer, a fit, a part of one robot | **not here**: the project's `cad/fits.py` or spec | — |

When in doubt it stays in the project. Anonymize: say what happened («a
cap with 0.3 mm a side did not go in»), name the project by its public name at most, never an owner's name, a local
path, a private file, a price or a shop.

A new domain (locomotion, electronics, ROS 2, physical AI) is built by the project that needs it **inside the
harness**: `src/robotics_harness/<domain>/`, its `rh` commands, `rules/<domain>.md` (in `core/rules.py` `PAGES`), an
agent or skill only if the work needs judgement, an example and tests ([rules/simulation.md](rules/simulation.md)
«How a new mechanism joins»).

## Pull requests

One branch per batch of lessons (`lessons/<project>-<step>`), one commit per lesson, one CHANGELOG line under
«Unreleased» for each (Added / Changed / Fixed, naming the project it came from). CI must pass: the tests (with the
example end to end), the lint and `claude plugin validate .`.

## Release

At most one release per closed build step: lessons wait under «Unreleased» until then. Only a bug that stops the work goes out
sooner, as a patch.

Semantic versioning: patch for a rule's wording, a bug fix or docs; minor for a new check, agent, skill, command or
`harness.toml` key (old projects keep working but may now FAIL a check); major when a spec field, key or command
changes meaning or goes away (a migration note in the CHANGELOG; before 1.0 this bumps the minor).

0. **Newest versions first**: the workflow `versions` (its button in GitHub's Actions tab) puts every library at its newest
   on a branch with its tests, and the check of the same name is red on a release pull request while one could go up. A
   new version that breaks something: fix the harness. Only when that cannot be done, `[tool.versions.hold]` in
   `pyproject.toml` with why. On a computer: `python3 .github/versions.py update`.
1. Move «Unreleased» in `CHANGELOG.md` under the new version and date.
2. Set the version in `pyproject.toml`, `.claude-plugin/plugin.json` and `src/robotics_harness/__init__.py`, the tag
   in `.claude-plugin/marketplace.json` (`"ref"`) and in the `uvx --from …@vX.Y.Z` commands of the README and the
   skills; `uv lock`. `tests/test_versions.py` fails while one of them disagrees.
3. On a branch `release/vX.Y.Z`, with its pull request: the install workflow installs the tools from that commit on
   Linux and macOS, makes a new project and builds, verifies, draws and kits a design in it. Merge only when it passes.
   A macOS job cancelled in the queue (no runner free) is run again by the retry workflow: wait for it.
4. Tag `vX.Y.Z` on `main` and push the tag: the release workflow publishes the GitHub release from the CHANGELOG, and
   the install workflow repeats the install from the tag with the plugin from the marketplace. If that fails, fix it
   in a patch release.
