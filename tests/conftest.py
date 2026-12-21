"""The worked example as a project: `rh new-project` from the template, then examples/boxed-block's own files over it
(its profile, hardware list, README and design). Made once per test run; tests import its `cad` package (fits, dfm,
cots) as a project would, with its root on sys.path."""
import atexit
import contextlib
import io
import os
import shutil
import sys
import tempfile

from robotics_harness.core import scaffold

EXAMPLE_SRC = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "boxed-block"))


def make_example(parent):
    """examples/boxed-block as a whole project under parent/boxed-block; returns its path."""
    with contextlib.redirect_stdout(io.StringIO()):
        scaffold.new_project("boxed-block", parent)
    dest = os.path.join(parent, "boxed-block")
    shutil.copytree(EXAMPLE_SRC, dest, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "out", "rounds",
                                                  ".cad_verify_cache.pkl", ".verify-last.txt"))
    return dest


_PARENT = tempfile.mkdtemp(prefix="rh-example-")
atexit.register(shutil.rmtree, _PARENT, ignore_errors=True)
EXAMPLE = make_example(_PARENT)
sys.path.insert(0, EXAMPLE)
