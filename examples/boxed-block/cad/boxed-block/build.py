#!/usr/bin/env python3
"""Boxed block: the harness's worked example. A 10 mm block held in the window of a frame: walls on four sides, a
ledge under it and a cap screwed on top. Nothing moves; every part is held and goes in by hand.

Parts: frame  the ground part: 30 x 30 x 8 plate, a pocket with a ledge, an M3 pilot
       block  10 x 10 cube that sits on the ledge
       cap    plate over the block's edge, held by one M3 x 6 socket head screw into the frame's pilot

Coordinates: mm, Z up, the frame's bottom face centred on the origin. Every part is exported as it sits in the
assembly; verify.py gives each one's print orientation.

Usage (from this folder):
    uv run python build.py [--part NAME] [--fine]
"""
import os
import sys

from build123d import Align, Box, Pos

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from robotics_harness.cad import build as B  # noqa: E402
from robotics_harness.core import timebudget  # noqa: E402
from cad import fits  # noqa: E402
from cad.cots import m3  # noqa: E402

OUT = os.path.join(HERE, "out")
UP = (Align.CENTER, Align.CENTER, Align.MIN)

# ---- parameters: every number named, with its source
FRAME_W, FRAME_H = 30.0, 8.0          # plate: room for the pocket and the screw boss (fits.WALL_MIN walls)
BLOCK_W = 10.0                        # the block (the brief)
BLOCK_H = 4.7                         # 0.3 under the frame's top: over MIN_GAP to the cap (held, not clamped)
LEDGE_Z = 3.0                         # pocket floor: 3 mm of frame under the block
LEDGE_HOLE = 6.0                      # through-hole under the block: push it out from below (2 mm ledge a side)
POCKET_W = BLOCK_W + 2 * fits.WINDOW.side     # 11.0: the block in its window (fits.WINDOW)
CAP_X0, CAP_X1, CAP_W, CAP_T = -2.0, 14.0, 10.0, 2.0   # over the block's +x edge to the screw
SCREW_X = 10.0                        # screw axis: 4.5 mm clear of the pocket's wall
SCREW_L = 6.0                         # M3 x 6: 2 through the cap, 4 into the frame's pilot


def frame():
    f = Box(FRAME_W, FRAME_W, FRAME_H, align=UP)
    f -= Pos(0, 0, LEDGE_Z) * Box(POCKET_W, POCKET_W, FRAME_H, align=UP)
    f -= Pos(0, 0, -1) * Box(LEDGE_HOLE, LEDGE_HOLE, FRAME_H + 2, align=UP)
    f -= Pos(SCREW_X, 0, FRAME_H) * m3.cutout(SCREW_L - CAP_T, thread="pilot", head_depth=0)
    return f


def block():
    return Pos(0, 0, LEDGE_Z) * Box(BLOCK_W, BLOCK_W, BLOCK_H, align=UP)


def cap():
    c = Pos((CAP_X0 + CAP_X1) / 2, 0, FRAME_H) * Box(CAP_X1 - CAP_X0, CAP_W, CAP_T, align=UP)
    return c - Pos(SCREW_X, 0, FRAME_H + CAP_T) * m3.cutout(CAP_T, thread="clear", head_depth=0, over=0.5)


PARTS = {"frame": frame, "block": block, "cap": cap}


def main():
    args = B.part_args(__doc__, PARTS)
    for name in args.part or PARTS:
        timebudget.reset(name)
        B.export(name, PARTS[name](), OUT, fine=args.fine)


if __name__ == "__main__":
    main()
