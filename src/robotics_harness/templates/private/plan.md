# {{name}}: plan (private)

The phases and what «done» means for each. The coordinator plans every build step against the next «done when»;
step-close ticks it in `tracking.md`. Edited by the owner, or on their word.

| Phase | Goal | Done when |
|---|---|---|
| 1 · Calibration | `cad/fits.py` and `cad/dfm.py` hold measured values | every feature type the robot uses is measured on a coupon |
| 2 · Size | the robot's size from the measured minimums | the owner approves the size on a picture |
| 3 · Motion | the whole mechanism moves | `rh verify` PASS on the whole robot, no collision at any pose |
| 4 · Print and assemble | the robot on the table | assembled from the manual, first run done |
