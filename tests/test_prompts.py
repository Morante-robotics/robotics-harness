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


# Sizes: the coordinator's skill stays in the main session all step, every agent's file in its context, and every
# description is loaded in every session. A prompt that needs more moves the detail to a page of rules/ (rh rules).
MAX_BYTES = {"skill": 11_000, "agent": 10_500, "workflow": 8_000}
MAX_DESCRIPTION = 350


@pytest.mark.parametrize("path", PROMPTS, ids=lambda p: str(p.relative_to(REPO)))
def test_prompt_sizes(path):
    kind = "skill" if path.name == "SKILL.md" else "agent" if path.parent.name == "agents" else "workflow"
    size = len(path.read_bytes())
    assert size <= MAX_BYTES[kind], f"{path.relative_to(REPO)}: {size} B > {MAX_BYTES[kind]}: move detail to rules/"
    if path.suffix == ".md":
        meta = yaml.safe_load(re.match(r"\A---\n(.*?)\n---\n", path.read_text(), re.S).group(1))
        assert len(meta["description"]) <= MAX_DESCRIPTION, f"{path.relative_to(REPO)}: description too long"


# The pages agents read by section. cad.md and checks.md hold what every design needs; the rest stay under 13 kB.
MAX_PAGE = {"cad": 19_500, "checks": 17_000}


@pytest.mark.parametrize("page", rules.PAGES)
def test_rules_page_sizes(page):
    size = len(Path(rules.path(page)).read_bytes())
    assert size <= MAX_PAGE.get(page, 13_000), f"rules/{page}.md: {size} B: make room, or raise it with its reason in the CHANGELOG"


TEMPLATE = REPO / "src/robotics_harness/templates/project"
LINK = re.compile(r"\]\(([^)\s]+)\)|<img[^>]*\ssrc=\"([^\"]+)\"")


def test_relative_links_resolve():
    """Every relative link and image in the repo's own Markdown points at a file that exists (the template's are
    relative to a project, not checked here)."""
    import subprocess
    files = subprocess.run(["git", "ls-files", "*.md"], cwd=REPO, capture_output=True, text=True).stdout.split()
    bad = []
    for rel in files:
        if rel.startswith("src/robotics_harness/templates/"):
            continue
        path = REPO / rel
        text = re.sub(r"^```.*?^```", "", path.read_text(), flags=re.S | re.M)     # examples in code blocks
        for m in LINK.finditer(text):
            target = (m.group(1) or m.group(2)).split("#")[0]
            if not target or re.match(r"[a-z]+:", target) or "<" in target:
                continue
            here = path.parent / target
            if rel.startswith("examples/"):     # an example is laid over a new project: the template's files count
                project = REPO / "examples" / rel.split("/")[1]
                here = here if here.exists() else TEMPLATE / (path.parent / target).resolve().relative_to(project)
            if not here.exists():
                bad.append(f"{rel}: {target}")
    assert not bad, "\n".join(bad)
