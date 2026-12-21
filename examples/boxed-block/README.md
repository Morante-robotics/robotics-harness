# boxed-block · the harness's worked example

A project made with `rh new-project`, with one design: a 10 mm block held in the window of a frame by four
walls, a ledge under it and a cap screwed on top with one M3 × 6. Nothing moves; every part is held and goes in by
hand. This folder holds only what differs from a new project (the profile, the hardware list, this README and the
design); the harness's tests make the project, build it and run every gate on it, so a change that would break a
real design breaks here first.

<img src="cad/boxed-block/images/verify/assembly-steps.png" width="560" alt="Assembly steps: frame, block, cap, screw with its hex key">

## Run it (from a clone of the harness)

```bash
uv sync --all-extras                                          # at the harness's root
uv run rh new-project boxed-block --dir /tmp/rh-demo          # a new project from the template
cp -R examples/boxed-block/. /tmp/rh-demo/boxed-block/        # the example's own files over it
cd /tmp/rh-demo/boxed-block
(cd cad/boxed-block && uv run --project <harness clone> python build.py)
uv run --project <harness clone> rh verify cad/boxed-block/verify.py --render cad/boxed-block/images/verify   # PASS
uv run --project <harness clone> rh rounds validate cad/boxed-block     # the plan
uv run --project <harness clone> rh rounds check cad/boxed-block        # the gates
```

(In a real project the harness is a dependency, so it is plain `uv run rh …`.)

## What to look at

| File | Shows |
|---|---|
| [`harness.toml`](harness.toml) | the project profile |
| [`cad/boxed-block/build.py`](cad/boxed-block/build.py) | every number named, clearances from `cad/fits.py`, the screw from `cad/cots/m3.py` |
| [`cad/boxed-block/verify.py`](cad/boxed-block/verify.py) | the verify spec: parts, contacts, retention, joints, assembly, access, print orientation |
| [`cad/boxed-block/plan.json`](cad/boxed-block/plan.json) → [`design-plan.md`](cad/boxed-block/design-plan.md) | the plan, validated in code |
| [`cad/boxed-block/verify-result.txt`](cad/boxed-block/verify-result.txt) | the full check: PASS with two WARN (fits still `assumed`: no calibration plate printed) |
