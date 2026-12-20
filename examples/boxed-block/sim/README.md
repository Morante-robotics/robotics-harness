# Simulation

Models of the robot and what they answer. A crank walker's MuJoCo model and its walk gate come from the verify spec's
`WALK` block (`uv run rh mjcf`, `uv run rh walk`; check 21 of `rh verify`); `uv run rh viewer` runs it live in the
browser, and CI publishes it on GitHub Pages (`.github/workflows/viewer.yml`). Other mechanisms add their model here and
their gate to the harness (docs/method/simulation.md).
