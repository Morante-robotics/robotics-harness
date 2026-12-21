"""What `rh verify`'s command line sets for the whole run; every module reads it as settings.X."""

SWEEP = True            # main() sets it False with --per-pose or --smoke
SPEC_PATH = None        # set by main(): worker processes load the spec themselves
JOBS = 1
