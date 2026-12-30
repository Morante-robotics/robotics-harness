"""The checks of `rh verify`: the one list. Their order in the report, the runs each is part of, the names a plan may
use (`plan.json` acceptance «check») and the headings all come from here; `rules/checks.md` documents each one under its
family, and `tests/test_checks.py` fails while the two disagree.

A check belongs to a family: one question about the design. A new failure widens the check that should have seen it; a
new check is only for a question no check of any family asks (CONTRIBUTING.md «Where a change goes»).

This module imports nothing heavy: `rh rounds` reads the names without loading the geometry libraries.
"""
from dataclasses import dataclass

# family -> its question
FAMILIES = {
    "prints": "does each part come off the printer as drawn?",
    "moves": "does everything turn without touching what it should not?",
    "held": "does every part stay where it belongs?",
    "goes together": "can hands build it, line it up and work it?",
    "fits": "does every joint keep its measured clearance?",
    "right shape": "is the shape the one that was designed?",
    "strong": "does it survive hands and the motor?",
    "works": "does it do its job in simulation?",
}


@dataclass(frozen=True)
class Check:
    name: str               # its key in the report, in --json and in plan.json
    family: str
    asks: str               # the heading's question
    fields: tuple           # the spec fields it reads
    run: str = ""           # "module.function" in cad/verify/; empty: another check's function reports it
    least: str = "smoke"    # the lightest run it is part of: "smoke" (every run), "quick" (not --smoke), "full"
    child: bool = False     # slow and independent: runs in the forked second process


CHECKS = (
    Check("integrity", "prints", "every printed part one closed solid that fits the bed, no wall under MIN_WALL",
          ("PARTS", "BED", "MIN_WALL"), "features.check_integrity"),
    Check("print", "prints", "overhangs in print orientation, support nobody can reach, thin upright pegs",
          ("PRINT_ORIENT",), "printing.check_print", "quick", child=True),
    Check("minimums", "prints", "gear module, walls and marks at least what the nozzle prints well",
          ("MINIMUMS", "GEAR_GEOM", "MARK_GEOM"), "features.check_minimums"),
    Check("nozzle", "prints", "no region thinner than the nozzle's line", ("NOZZLE",), "printing.check_nozzle"),
    Check("bed", "prints", "bed-side edges of gears and journals chamfered against the first layer's flare",
          ("BED_CHAMFER", "GEARS", "PRINT_ORIENT"), "printing.check_bed_chamfer"),

    Check("motion", "moves", "no overlap and no gap under MIN_GAP between any two parts at any motion step",
          ("MOTION", "poses()", "ALLOWED_CONTACT", "PAIR_GAP", "MIN_GAP", "COARSE"), "motion.check_motion"),
    Check("gears", "moves", "meshing pairs keep their backlash inside GEAR_GAP at every step",
          ("GEARS", "GEAR_MOTION", "GEAR_GAP")),                       # reported by motion.check_motion
    Check("keep-out", "moves", "zones carried by a part (a gear's faces plus its axial room) stay empty",
          ("KEEP_OUT",), "motion.check_keep_out"),

    Check("retention", "held", "every loose part pushed 26 ways and tilted: something stops it within its play",
          ("RETAIN",), "motion.check_retention", child=True),
    Check("seats", "held", "each part sits fully home on its seat", ("SEATS",), "features.check_seats"),
    Check("seat", "held", "fixed parts touch, they do not interpenetrate (printed, they rock)", ("SEAT",),
          "features.check_seat_fit"),

    Check("assembly", "goes together", "each part goes in along its direction or path past the parts before it",
          ("ASSEMBLY",), "assembly.check_assembly", "quick"),
    Check("access", "goes together", "the finger or tool for each fastener reaches it when it goes in",
          ("ACCESS", "tool()"), "assembly.check_access", "quick"),
    Check("operate", "goes together", "what a person works once all is closed is reached from outside",
          ("OPERATE", "tool()"), "assembly.check_operate"),
    Check("marks", "goes together", "every gear and phased part has its alignment mark", ("MARKS",),
          "features.check_marks"),

    Check("joints", "fits", "every joint keeps at least its measured fit at every step", ("JOINTS",),
          "features.check_joints"),

    Check("keep-in", "right shape", "parts stay inside a reference envelope, with bounded exceptions", ("KEEP_IN",),
          "features.check_keep_in"),
    Check("features", "right shape", "designed features survived the fuse", ("FEATURES",), "features.check_features"),
    Check("closed", "right shape", "windows that must be shut are shut", ("CLOSED",), "features.check_closed"),
    Check("openings", "right shape", "every through-opening of a shell has a function; LEDs are seen",
          ("OPENINGS", "LED_VISIBLE"), "printing.check_openings"),

    Check("sections", "strong", "no plane through a declared neck thinner than its minimum", ("SECTION_MIN",),
          "features.check_min_sections"),
    Check("strength", "strong", "snaps, gear teeth, hand loads on sections and FEA of junctions hold",
          ("STRENGTH", "SECTION_MIN"), "features.check_strength"),

    Check("walk", "works", "the robot walks on a table in MuJoCo", ("WALK",), "features.check_walk", "full"),
    Check("scenarios", "works", "parts held by contact only sit, and stay put under the loads of use", ("SIM",),
          "features.check_scenarios", "full"),
)
REUSED = "reused, nothing it depends on changed; simulated "       # a scenario's line when its result was kept
BY_NAME = {c.name: c for c in CHECKS}
NAMES = tuple(BY_NAME)


def heading(name, note=""):
    """The report's section title of a check."""
    return f"{name}: {BY_NAME[name].asks}{f' ({note})' if note else ''}"


def in_run(smoke=False, quick=False):
    """The checks with a function of their own that this run includes, in report order."""
    skip = {"quick", "full"} if smoke else {"full"} if quick else set()
    return [c for c in CHECKS if c.run and c.least not in skip]
