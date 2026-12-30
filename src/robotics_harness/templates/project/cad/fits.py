"""Fits for this project's printed parts: the one place where clearances live.

Every `build.py` takes its clearances from here instead of typing a number, and every verify spec declares its joints
with these fits (`JOINTS`), so `rh verify` fails any joint tighter than what was measured on a real print.

**Start values, not measurements.** The numbers below were measured on an earlier project (PLA, 0.4 mm nozzle,
0.20 mm layers, a Bambu Lab printer, X-Y compensation 0). They are marked `assumed` here: print the calibration plate
before the first part with a fit (`uv run rh rules cad --section "Calibration plate"`), write each reading to
../measurements.csv, and change each fit below to `measured` with its source. A design that uses an `assumed` fit needs a
coupon first.

    from cad import fits
    bore = fits.bore(4.0, fits.TURN)          # Ø4 journal → Ø4.5 hole
    window = w + 2 * fits.WINDOW.side         # 0.5 mm a side
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Fit:
    what: str          # which kind of joint this is
    side: float        # least gap on each side, in mm, with both parts at their nominal (centred) positions
    status: str        # "measured" or "assumed" (needs a coupon before a big part)
    source: str        # where it was measured, or why it is assumed

    @property
    def diametral(self):
        return 2 * self.side


START = "start value from an earlier project (PLA, 0.4 nozzle, 0.20 layers); confirm on the calibration plate"

TURN = Fit("printed part turning or sliding in a printed hole (journal, ball in its bore)", 0.25, "assumed",
           START + " (there: 0.15 tight, 0.25 best, 0.35 loose)")
STEEL = Fit("steel pin or screw in a printed hole (axle, pivot, screw shank)", 0.15, "assumed",
            START + " (there: M3 passed Ø3.3 and Ø3.5, not Ø3.1)")
WINDOW = Fit("printed part in a printed window, slot or opening (tongue, lid, cap, block)", 0.5, "assumed",
             START + " (there: 0.3 and 0.15 a side did not go in on a long cap)")
LOCATOR = Fit("short printed skirt or lip that centres a small part on another (≤ 40 mm long)", 0.2, "assumed",
              START + "; use WINDOW for long or large parts")
PIN_SOCKET = Fit("printed locating pin in its printed socket (located, not turning)", 0.2, "assumed", START)
GEAR_AXIAL = Fit("spinning gear face to a stationary printed face, at the worst position of every loose part", 0.8,
                 "assumed", START + " (there: 0.25 jammed a train)")
MOVING_PATH = Fit("moving part to anything it sweeps past", 0.5, "assumed", START + " (there: 0.4-0.6 all cleared)")
NEIGHBOUR = Fit("two fixed printed parts side by side, with no joint (only must not touch once printed)", 0.15,
                "assumed", START + " (there: 0.05 and 0.10 welded, 0.15 separated)")
PRESS = Fit("printed press fit or snap", 0.0, "assumed", START)
DSHAFT = Fit("printed D-bore pressed on a motor's steel D-shaft, modelled at the shaft's size plus this a side", 0.1,
             "assumed", START + " (there: -0.10 and 0 did not go on; +0.10 pressed on and held)")
MOTOR_SEAT = Fit("bought metal motor against its printed seat faces and clamp", 0.1, "assumed",
                 START + " (there: 0.10 dropped in without rattle; 0.20 rattled)")
GEAR_TIP = Fit("radial room round a gear's tip circle in its printed pocket", 0.4, "assumed",
               START + " (there: 0.25 jammed, 0.40 turned, 0.50 rattled)")

# printable minimums: wall or plate that takes load, gear module (calibration plate)
WALL_MIN = 2.0
MODULE_MIN = 1.0
# gears: backlash at the pitch circle, per mesh
GEAR_BACKLASH = 0.20
# first layers come out wider (elephant's foot): add this to a fit that sits on the bed, or chamfer the edge 0.4 mm
FIRST_LAYER = 0.2

# Snap calibrations (rh strength, check «strength»): a coupon that put a snap on at one step and failed at the next.
# from robotics_harness.cad.strength import SnapCal
# SNAP_CAL = {
#     "c1": SnapCal("c-ring", {"r_in": 2.09, "r_out": 4.42, "interference": 0.05},      # went on
#                   {"r_in": 2.04, "r_out": 4.42, "interference": 0.10}, 0.0,           # would not go on
#                   "coupon c1, <date>: 0.05 a side snapped on; 0.10 would not go on"),
# }
SNAP_CAL = {}

ALL = {name: value for name, value in globals().items() if isinstance(value, Fit)}


def bore(d, fit):
    """Hole diameter for a part of diameter d with this fit."""
    return d + fit.diametral


def report():
    """One line per fit, for a design review or a figure."""
    return "\n".join(f"{n:11s} {f.side:.2f} mm a side  {f.status:8s}  {f.what}" for n, f in ALL.items())


if __name__ == "__main__":
    print(report())
