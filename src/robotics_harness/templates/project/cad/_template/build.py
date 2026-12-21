#!/usr/bin/env python3
"""<Design>: <one line>.

Parts: <name>  <what it is>

Coordinates as in ../README.md (mm, Z up). Every part is exported to out/ as STEP and STL in its own print frame.

Usage (from this folder):
    uv run python build.py                 # every part (coarse STL; --fine for the printed one)
    uv run python build.py --part <name>   # one part (faster while iterating)
With harness.local.toml [compute] budget_s set (default 0: off), each part gets that many seconds: past it the build
names the slow stage and exits 3.
"""
import os
import sys

from build123d import Box

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))       # the project root: `from cad import ...`
from robotics_harness.cad import build as B  # noqa: E402
from robotics_harness.core import timebudget  # noqa: E402
from cad import fits  # noqa: E402   another design's numbers: from cad import design; C = design("<folder>")

OUT = os.path.join(HERE, "out")

# ---- parameters: every number named, with its source
EXAMPLE_W = 10.0                             # <source: file + parameter, or measurement>
SLOT_W = EXAMPLE_W + 2 * fits.WINDOW.side    # never type a clearance: take it from fits.py


def frame():
    return Box(30, 30, 5) - Box(SLOT_W, SLOT_W, 10)


def example():
    return Box(EXAMPLE_W, EXAMPLE_W, 5)


PARTS = {"frame": frame, "example": example}   # name -> function that builds it


def main():
    args = B.part_args(__doc__, PARTS)          # --part, --fine, and the time-budget watchdog
    for name in args.part or PARTS:
        timebudget.reset(name)                  # each part its own budget; a slow stage: with timebudget.stage("..."):
        B.export(name, PARTS[name](), OUT, fine=args.fine)   # prints its size


if __name__ == "__main__":
    main()
