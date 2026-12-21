# Contributing

Most changes come from building robots: a print fails, an owner corrects the work, and the harness learns to catch
it. The `harness-lesson` skill follows this page; people can too.

## Where a change goes

Pick the lowest home that catches the problem:

| The lesson is… | It goes to | With |
|---|---|---|
| a failure a program can see | a check in `src/robotics_harness/cad/verify/` (the module of its kind; or `rounds.py validate`, `strength.py`, `sim/`) | a test in `tests/` that builds the failing case synthetically, fails before and passes after |
| a judgement a designer must make | the rule in its section of `docs/method/cad-rules.md` | the real failure in plain words, one line at most |
| a step of the method | the one skill or agent that owns it | — |
| a default that differs per person, printer or machine | a `harness.toml` key: `core/config.py` `DEFAULTS` and `docs/configuration.md` | — |
| a number measured on one printer, a fit, a part of one robot | **not here**: the project's `cad/fits.py` or spec | — |

Anonymize: say what happened («a cap with 0.3 mm a side did not go in»), name the project by its public name at most,
never an owner's name, a local path or a private file.

## Pull requests

One branch per batch of lessons (`lessons/<project>-<step>`), one commit per lesson, a CHANGELOG line under
«Unreleased» for each (Added / Changed / Fixed, naming the project it came from). CI must pass: the tests (with the
example end to end), the lint and `claude plugin validate .`.

## Release

1. Move «Unreleased» in `CHANGELOG.md` under the new version and date.
2. Set the version in `pyproject.toml`, `.claude-plugin/plugin.json` and `src/robotics_harness/__init__.py`
   (semantic versioning: [docs/improving.md](docs/improving.md#versions)), the tag in
   `.claude-plugin/marketplace.json` (`"ref"`) and in the `uvx --from …@vX.Y.Z` commands of the README, the docs and
   the skills; `uv lock`. `tests/test_versions.py` fails while one of them disagrees.
3. On a branch `release/vX.Y.Z`, with its pull request: the install workflow installs the tools from that commit on
   Linux and macOS, makes a new project and builds, verifies, draws and kits a design in it. Merge only when it passes.
4. Tag `vX.Y.Z` on `main` and push the tag: the release workflow publishes the GitHub release from the CHANGELOG, and
   the install workflow repeats the install from the tag with the plugin from the marketplace (its version and files
   checked against the tag). If that fails, the release does not install: fix it in a patch release.
5. Projects move to it at the start of their next step ([docs/improving.md](docs/improving.md)).

## New domains

Locomotion, electronics, ROS 2, physical AI: [docs/improving.md](docs/improving.md#a-new-domain) and
[docs/method/simulation.md](docs/method/simulation.md#how-a-new-mechanism-joins).
