"""The build watchdog ends a run over its budget with exit code 3, naming the stage; under it, nothing happens."""
import os
import subprocess
import sys

SCRIPT = ("import time\nfrom robotics_harness.core import timebudget as tb\ntb.start()\n"
          "with tb.stage('slow boolean'):\n    time.sleep({s})\nprint('done')\n")


def run(seconds, budget, tmp_path):
    env = dict(os.environ, CAD_BUDGET=str(budget))
    return subprocess.run([sys.executable, "-c", SCRIPT.format(s=seconds)], cwd=tmp_path, env=env,
                          capture_output=True, text=True, timeout=60)


def test_over_budget_exits_3_naming_the_stage(tmp_path):
    p = run(5, 0.5, tmp_path)
    assert p.returncode == 3 and "in stage slow boolean" in p.stdout and "done" not in p.stdout


def test_under_budget_or_off_runs_through(tmp_path):
    assert run(0.1, 5, tmp_path).returncode == 0
    assert run(0.6, 0, tmp_path).returncode == 0          # 0 = off
