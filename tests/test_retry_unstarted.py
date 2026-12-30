"""`.github/retry_unstarted.sh` runs again only the jobs GitHub never started: a fake `gh` plays the run's attempts."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".github" / "retry_unstarted.sh"
FAKE_GH = '''#!{python}
import json, os, sys
path = os.environ["FAKE_STATE"]
s = json.load(open(path))
a = sys.argv[1:]
job = s["attempts"][s["now"]]
if a[:2] == ["run", "rerun"]:
    assert "--failed" in a
    s["now"] += 1
    json.dump(s, open(path, "w"))
elif a[1].endswith("/jobs"):
    print(int(job in ("failed", "stopped")))      # the jobs that ran and did not pass, as the script's filter counts
else:
    print("completed", "success" if job == "ok" else "failure", s["now"] + 1, sep="\\t")
'''


def play(tmp_path, attempts, **env):
    gh, state = tmp_path / "gh", tmp_path / "state.json"
    gh.write_text(FAKE_GH.replace("{python}", sys.executable))
    gh.chmod(0o755)
    state.write_text(json.dumps({"now": 0, "attempts": attempts}))
    r = subprocess.run(["bash", str(SCRIPT), "1"], capture_output=True, text=True, timeout=60,
                       env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "FAKE_STATE": str(state),
                            "GITHUB_REPOSITORY": "o/r", "PAUSE": "0", **env})
    return r, json.loads(state.read_text())["now"]


def test_a_job_that_never_got_a_runner_runs_again_until_it_passes(tmp_path):
    # v0.10.0, 2026-12-29: the macOS job was cancelled twice in the queue and passed the third time
    r, reruns = play(tmp_path, ["unstarted", "unstarted", "ok"])
    assert r.returncode == 0 and reruns == 2, r.stdout + r.stderr


@pytest.mark.parametrize("attempts,reruns", [(["failed"], 0), (["unstarted", "failed"], 1), (["ok"], 0)])
def test_a_real_failure_and_a_pass_are_left_alone(tmp_path, attempts, reruns):
    r, n = play(tmp_path, attempts)
    assert r.returncode == 0 and n == reruns, r.stdout + r.stderr


def test_it_gives_up_and_says_so(tmp_path):
    r, n = play(tmp_path, ["unstarted"] * 9, MAX_ATTEMPTS="3")
    assert r.returncode == 1 and n == 2 and "giving up" in r.stdout
