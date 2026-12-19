"""Every place that names the harness version names the same one: the package, the plugin, the marketplace's ref (what
`/plugin install` gets) and the `uvx --from …@vX.Y.Z` commands (what `rh new-project` pins). Main may run ahead of the
release; users only ever get a released tag, so plugin and tools agree."""
import glob
import json
import os
import re
import tomllib

from robotics_harness import __version__

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def test_package_plugin_and_marketplace_agree():
    assert tomllib.loads(_read("pyproject.toml"))["project"]["version"] == __version__
    assert json.loads(_read(".claude-plugin/plugin.json"))["version"] == __version__
    plugin = json.loads(_read(".claude-plugin/marketplace.json"))["plugins"][0]
    assert plugin["source"]["ref"] == f"v{__version__}", "marketplace ref: users install this tag"


def test_uvx_commands_name_the_release():
    files = ["README.md", *glob.glob("docs/**/*.md", root_dir=ROOT, recursive=True),
             *glob.glob("skills/*/SKILL.md", root_dir=ROOT), *glob.glob("examples/*/pyproject.toml", root_dir=ROOT)]
    seen = 0
    for rel in files:
        for m in re.finditer(r"git\+https://github\.com/Morante-robotics/robotics-harness(@v[\d.]+)?\b", _read(rel)):
            seen += 1
            assert m.group(1) == f"@v{__version__}", f"{rel}: {m.group(0)} (unpinned or another version)"
    assert seen >= 3
