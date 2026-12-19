"""M3 screws: socket head (ISO 4762) and button head (ISO 7380-1), into a clearance hole or a self-tapping pilot.

Local origin: centre of the head's bearing face; the head stands along +z (z 0..head height), the shank along -z
(z -length..0): bd_warehouse's own frame, so body() is its screw unmoved.

Holes are ours, from prints, not bd_warehouse's tables for drilled metal:
  clearance  HOLE_D = fits.bore(3, STEEL) (3.3 with the start value; the calibration plate confirms it)
  pilot      PILOT_D 2.8: holes print ~0.2 under, so 2.8 prints ~2.6, between the core Ø2.39 and the pitch Ø2.68
             (assumed until the calibration plate's screw row; self-tapping M3 in PLA is weak: cad-rules §3.6)
"""
from cad import fits as F

ITEM = ("Socket head screw M3",)
SOURCE = ("owned: workshop drawer",)

D = 3.0
SHANK_R = D / 2
SOCKET_HEAD_D, SOCKET_HEAD_H = 5.5, 3.0           # ISO 4762
SOCKET_KEY = 2.5                                  # hex key
BUTTON_HEAD_D, BUTTON_HEAD_H = 5.7, 1.65          # ISO 7380-1
BUTTON_KEY = 2.0

HOLE_FIT = F.STEEL
DENSITY = 7.85e-3                                 # g/mm³, steel: a screw's mass is its modelled volume x DENSITY
HOLE_R = SHANK_R + HOLE_FIT.side
HOLE_D = 2 * HOLE_R
PILOT_R = 1.4
PILOT_D = 2 * PILOT_R

HEADS = {"socket": (SOCKET_HEAD_D / 2, SOCKET_HEAD_H, SOCKET_KEY), "button": (BUTTON_HEAD_D / 2, BUTTON_HEAD_H, BUTTON_KEY)}

MEASURED_ON_ARRIVAL = False
MEASURED = {}


def body(length, head="socket"):
    """The screw from bd_warehouse (simple=True: no thread), at the local origin above."""
    from bd_warehouse.fastener import ButtonHeadScrew, SocketHeadCapScrew
    if head == "socket":
        return SocketHeadCapScrew("M3-0.5", length, "iso4762", simple=True)
    return ButtonHeadScrew("M3-0.5", length, "iso7380_1", simple=True)


def cutout(length, head="socket", fit=HOLE_FIT, thread="pilot", head_depth=None, over=0.2):
    """Hole for the screw: the shank z -length-over..0 as a pilot (Ø PILOT_D, the thread bites) or a clearance hole
    (thread="clear": SHANK_R + fit.side); the head's pocket (head R + fit.side) from z 0 up head_depth (default the
    head's height; 0 for none)."""
    from build123d import Align, Cylinder, Pos
    up = (Align.CENTER, Align.CENTER, Align.MIN)
    r = PILOT_R if thread == "pilot" else SHANK_R + fit.side
    hole = Pos(0, 0, -length - over) * Cylinder(r, length + over + 0.01, align=up)
    hr, hh, _ = HEADS[head]
    hd = hh if head_depth is None else head_depth
    return hole + Cylinder(hr + fit.side, hd, align=up) if hd > 0 else hole


def keepout(head="socket", tool="hex-key", reach=None):
    """The tool that turns it: a cylinder from the head's top out along +z, the size of the verifier's TOOLS[tool]
    (hex-key Ø4 x 50, screwdriver Ø6 x 100), as `rh verify`'s tool() checks ACCESS."""
    from build123d import Align, Cylinder, Pos
    from robotics_harness.cad.verify import TOOLS
    d, r0 = TOOLS[tool]
    return Pos(0, 0, HEADS[head][1]) * Cylinder(d / 2, reach or r0, align=(Align.CENTER, Align.CENTER, Align.MIN))
