"""`rh`: one entry point for every harness tool, run from the project root (the folder holding harness.toml).

    rh <command> [args...]      each command's own --help lists its arguments
"""
import os
import runpy
import sys

from . import __version__

# command -> (module, one line). Grouped by domain: core, cad, fab (printing), sim.
COMMANDS = {
    "new-project": ("robotics_harness.core.scaffold", "start a project from the template (harness.toml, cad/, docs)"),
    "new-design": ("robotics_harness.core.scaffold", "add a design folder cad/<name> from the design template"),
    "doctor": ("robotics_harness.core.doctor", "check the environment, the profile and the versions"),
    "fresh": ("robotics_harness.core.fresh", "generated documents current? (check | gate FILE... | stamp NAME)"),
    "rules": ("robotics_harness.core.rules", "the harness's rules and method pages, as this version has them"),
    "figures": ("robotics_harness.core.figures", "assembly figures in the house style from a verify spec"),
    "kit": ("robotics_harness.core.kits", "the workshop kit (or --manual: the assembly manual) for the bench"),
    "rounds": ("robotics_harness.cad.rounds", "design rounds: init, validate, check, round, score, status, ready"),
    "verify": ("robotics_harness.cad.verify", "every check of a design from its verify.py spec"),
    "strength": ("robotics_harness.cad.strength", "snaps, gear teeth, hand loads and FEA (check 20) alone"),
    "mesh": ("robotics_harness.cad.mesh_ref", "a reference mesh: info, sections, compare, source, views"),
    "plate": ("robotics_harness.fab.plate", "lay STL parts on a slicer plate, slice, save the .3mf"),
    "print-report": ("robotics_harness.fab.print_report", "grams of part and support per object of a sliced .3mf"),
    "mjcf": ("robotics_harness.sim.mjcf", "MuJoCo model of a crank walker from its verify spec (WALK)"),
    "walk": ("robotics_harness.sim.walk", "the walk gate (check 21) alone: MuJoCo on a table"),
    "sim": ("robotics_harness.sim.scenarios", "behaviour scenarios (check 22) alone: parts held by contact only"),
    "viewer": ("robotics_harness.sim.viewer.build", "the robot's MuJoCo model live in the browser (WALK): a web page"),
}


def usage():
    lines = [f"rh {__version__}: robotics-harness tools", "", "usage: rh <command> [args...]", ""]
    lines += [f"  {name:13s} {doc}" for name, (_, doc) in COMMANDS.items()]
    lines += ["", "docs: https://github.com/Morante-robotics/robotics-harness/tree/main/docs"]
    return "\n".join(lines)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(usage())
        return 0
    if argv[0] in ("-V", "--version", "version"):
        print(__version__)
        return 0
    cmd, rest = argv[0], argv[1:]
    if cmd not in COMMANDS:
        print(f"rh: unknown command {cmd!r}\n\n{usage()}", file=sys.stderr)
        return 2
    module = COMMANDS[cmd][0]
    # Each tool reads sys.argv like a script; the scaffold tells new-project from new-design by RH_COMMAND.
    sys.argv = [f"rh {cmd}"] + rest
    os.environ["RH_COMMAND"] = cmd        # runpy replaces argv[0] with the module's path
    try:
        runpy.run_module(module, run_name="__main__", alter_sys=True)
    except SystemExit as e:
        code = e.code
        if code is None or isinstance(code, int):
            return code or 0
        print(code, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
