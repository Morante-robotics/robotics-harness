"""rules: the pages agents read come from the installed harness, whole or one section at a time."""
import os
import subprocess
import sys
import tomllib

import pytest

from robotics_harness.core import rules

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
TEXT = "# Title\n\n## 3. Design\n\nintro\n\n### 3.1 Fits\n\nfit text\n\n### 3.10 Other\n\nother\n\n## 4. Renders\n\nlook\n"


@pytest.mark.parametrize("name", sorted(rules.PAGES))
def test_every_page_is_found(name):
    assert os.path.exists(rules.path(name))


def test_the_wheel_carries_every_page():
    """A page missing from force-include works in the repo and is gone in every project that installs the wheel."""
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as f:
        inc = tomllib.load(f)["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    for name, (rel, _) in rules.PAGES.items():
        src = next((k for k in inc if rel == k or rel.startswith(k.rstrip("/") + "/")), None)
        assert src, f"{name}: {rel} not in [tool.hatch.build.targets.wheel.force-include]"
        assert inc[src] + rel[len(src):] == f"robotics_harness/{rel}"       # where rules.path() looks


def test_a_section_by_number_or_words():
    fits = rules.section(TEXT, "3.1")
    assert fits.startswith("### 3.1 Fits") and "fit text" in fits and "3.10" not in fits
    whole = rules.section(TEXT, "3")
    assert "3.1 Fits" in whole and "3.10 Other" in whole and "Renders" not in whole
    assert rules.section(TEXT, "renders").startswith("## 4. Renders")
    assert rules.section(TEXT, "9") is None


def test_an_unknown_section_fails_and_lists_them():
    p = subprocess.run([sys.executable, "-m", "robotics_harness.cli", "rules", "cad-rules", "--section", "99"],
                       capture_output=True, text=True)
    assert p.returncode == 1 and "3.1 Fits" in p.stderr
