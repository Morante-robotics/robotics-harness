"""rh verify spec for boxed-block: every part, one fixed (the frame).

    uv run rh verify cad/boxed-block/verify.py --out cad/boxed-block/verify-result.txt --render cad/boxed-block/images/verify
"""
import os
import sys

import numpy as np
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", ".."))
from cad import design, fits  # noqa: E402
from cad.cots import m3  # noqa: E402
B = design(os.path.basename(HERE))
from robotics_harness.cad.verify import rod, tool  # noqa: E402,F401

SCREW_TOP = B.FRAME_H + B.CAP_T
SCREW_IN = "M3 thread in its pilot (cad/cots/m3.py PILOT_D)"
HEAD_TOP = SCREW_TOP + m3.SOCKET_HEAD_H
# the screw as one solid of revolution: its shank down from the cap's top, its head up from it. (No mesh boolean at
# import: the verifier forks a second process, and a boolean engine's threads started before the fork hang it.)
_R, _HR = m3.D / 2, m3.SOCKET_HEAD_D / 2
SCREW = trimesh.creation.revolve([[0, -B.SCREW_L], [_R, -B.SCREW_L], [_R, 0], [_HR, 0], [_HR, m3.SOCKET_HEAD_H],
                                  [0, m3.SOCKET_HEAD_H]], sections=32)
SCREW.apply_translation([B.SCREW_X, 0, SCREW_TOP])

PARTS = {"frame": {"stl": "out/frame.stl", "fixed": True},
         "block": {"stl": "out/block.stl"},
         "cap": {"stl": "out/cap.stl"},
         "screw": {"mesh": SCREW, "hardware": True,
                   "label": f"M3 × {B.SCREW_L:g} socket head",
                   "hw": {"en": [[1, f"M3 × {B.SCREW_L:g} socket head screw (ISO 4762)"]]}}}
MOTION = [0]


def poses(t):
    return {}


ALLOWED_CONTACT = {("block", "frame"): "rests on the pocket's ledge",
                   ("cap", "frame"): "screwed down on the frame's top",
                   ("screw", "frame"): SCREW_IN,
                   ("screw", "cap"): "head on the cap (the shank keeps fits.STEEL: JOINTS)"}
RETAIN = {"block": {"play": 0.8, "tilt": 10.0},             # walls (WINDOW 0.5 a side: it rattles that much), ledge, cap
          "cap": {"play": 0.5, "by": ["frame", "screw"]},   # the screw's shank and the frame's top
          "screw": {"spin": [0, 0, 1], "slide": [0, 0, 1], "play": 0.3}}   # along its axis: its thread in the pilot
JOINTS = {("block", "frame"): {"fit": fits.WINDOW, "why": "block in its window",
                               "where": ((0, 0, B.LEDGE_Z + 2.5), (B.POCKET_W + 1, B.POCKET_W + 1, 3.0))},
          ("screw", "cap"): {"fit": fits.STEEL, "why": "shank in the cap's clearance hole",
                             "where": ((B.SCREW_X, 0, B.FRAME_H + B.CAP_T / 2), (4.0, 4.0, B.CAP_T - 0.4))}}
MARKS = {}
ASSEMBLY = [("frame", None), ("block", [0, 0, 1]), ("cap", [0, 0, 1]),
            ("screw", [0, 0, 1], {"except": {"frame": SCREW_IN}})]
ACCESS = [{"at": "screw", "tool": tool("hex-key", [B.SCREW_X, 0, HEAD_TOP], [0, 0, 1]), "except": ["screw"],
           "why": "2.5 mm hex key from above", "tool_en": "2.5 mm hex key"}]
PRINT_ORIENT = {"frame": np.eye(4), "block": np.eye(4), "cap": np.eye(4)}   # flat faces down, as modelled
SECTIONS = [([0, 0, 0], [0, 1, 0])]
LABELS = {"en": {"frame": "frame", "block": "block", "cap": "cap", "screw": "M3 screw"}}
MEASURE = [{"part": "block", "what": "block in its window: side gap", "nominal": fits.WINDOW.side, "tol": 0.1}]
# Behaviour in use (check «scenarios», `rh sim`): what a coupon would otherwise be printed for. The block rattles in its
# window (WINDOW 0.5 a side, RETAIN's play) and the cap keeps it in when the box is turned over and shaken
SIM = {"scenarios": [{"name": "upside down and shaken", "why": "the cap holds the block in",
                      "free": ["block"], "ground": ["frame", "cap", "screw"], "gravity": [0, 0, 1],
                      "shake": {"axis": [1, 0, 0], "hz": 10, "mm": 2.0}, "seconds": 0.8,
                      "limit": {"move_mm": 1.2, "turn_deg": 10}}]}
