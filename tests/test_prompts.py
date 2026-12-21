"""The agents, skills and workflow say what the tools can do: their frontmatter parses, and every `rh` command,
subcommand, flag and `rh rules` section they name exists in this version."""
import contextlib
import io
import re
from functools import lru_cache
from pathlib import Path

import pytest
import yaml

from robotics_harness import cli
from robotics_harness.core import rules

REPO = Path(__file__).resolve().parents[1]
PROMPTS = sorted([*REPO.glob("agents/*.md"), *REPO.glob("skills/*/SKILL.md"), *REPO.glob("workflows/*.js")])
SUBCOMMANDS = {"rounds", "mesh", "fresh"}      # commands whose first argument is a subcommand
SPAN = re.compile(r"`([^`\n]+)`")
RH = re.compile(r"(?:^|\s)rh\s+([a-z][a-z-]*)((?:\s+\S+)*)")


@lru_cache(maxsize=None)
def help_text(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        cli.main([*argv, "--help"])
    return out.getvalue()


def references():
    """(file, command, subcommand or None, [flags]) for every `rh ...` span in a prompt."""
    for path in PROMPTS:
        text = path.read_text().replace("\\`", "`")
        for span in SPAN.findall(text):
            for m in RH.finditer(span):
                cmd, rest = m.group(1), m.group(2).split()
                sub = rest[0] if cmd in SUBCOMMANDS and rest and re.fullmatch(r"[a-z]+", rest[0]) else None
                flags = [re.match(r"--[a-z][a-z0-9-]*", t).group(0) for t in rest if re.match(r"--[a-z]", t)]
                yield path.relative_to(REPO), cmd, sub, flags


@pytest.mark.parametrize("path", [p for p in PROMPTS if p.suffix == ".md"], ids=lambda p: str(p.relative_to(REPO)))
def test_frontmatter_is_strict_yaml(path):
    m = re.match(r"\A---\n(.*?)\n---\n", path.read_text(), re.S)
    assert m, f"{path}: no frontmatter"
    meta = yaml.safe_load(m.group(1))         # GitHub renders it with a strict parser: «Error in user YAML»
    assert isinstance(meta, dict) and meta.get("name") and meta.get("description"), path


@pytest.mark.filterwarnings("ignore::RuntimeWarning")       # runpy re-runs modules the test imported
def test_rh_commands_and_flags_exist():
    bad = []
    for path, cmd, sub, flags in references():
        if cmd not in cli.COMMANDS:
            bad.append(f"{path}: rh {cmd}: no such command")
            continue
        argv = (cmd, sub) if sub else (cmd,)
        text = help_text(*argv)
        if sub and f"invalid choice: '{sub}'" in text:
            bad.append(f"{path}: rh {cmd} {sub}: no such subcommand")
            continue
        bad += [f"{path}: rh {' '.join(argv)} {f}: no such flag" for f in flags
                if not re.search(re.escape(f) + r"\b", text)]
    assert not bad, "\n".join(sorted(set(bad)))


def test_rules_sections_exist():
    bad = []
    for path in PROMPTS:
        for page, which in re.findall(r"rh rules ([a-z-]+)(?: --section (\"[^\"]+\"|[\w.]+))?", path.read_text()):
            if page not in rules.PAGES:
                bad.append(f"{path.relative_to(REPO)}: rh rules {page}: no such page")
            elif which and not which.startswith("<") and \
                    rules.section(Path(rules.path(page)).read_text(), which.strip('"')) is None:
                bad.append(f"{path.relative_to(REPO)}: rh rules {page} --section {which}: no such section")
    assert not bad, "\n".join(sorted(set(bad)))
