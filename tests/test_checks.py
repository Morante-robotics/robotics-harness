"""`cad/checks.py` is the one list of checks: the report, the runs, the names a plan may use and `rules/checks.md` agree."""
import re
from pathlib import Path

import pytest

from robotics_harness.cad import checks, rounds, verify as cv
from robotics_harness.core import rules

# A new check is for a question no check asks (CONTRIBUTING.md «Where a change goes»); widening one needs no change here.
# Raising this number needs its reason in the CHANGELOG.
MAX_CHECKS = 24


def test_the_list_does_not_grow_by_habit():
    assert len(checks.CHECKS) <= MAX_CHECKS
    assert len(checks.BY_NAME) == len(checks.CHECKS)
    assert {c.family for c in checks.CHECKS} == set(checks.FAMILIES)


def test_rules_page_documents_every_check_under_its_family():
    text = Path(rules.path("checks")).read_text()
    for family, question in checks.FAMILIES.items():
        part = rules.section(text, family)
        assert part and part.splitlines()[0] == f"## {family.capitalize()}: {question}", family
        rows = {m[1]: (m[2], re.findall(r"`([^`]+)`", m[3]))
                for m in re.finditer(r"^\| ([a-z-]+) \| (.+?) \| (.+?) \|$", part, re.M)}
        want = {c.name: (c.asks, list(c.fields)) for c in checks.CHECKS if c.family == family}
        assert rows == want, family


def test_every_function_exists_and_only_gears_has_none():
    assert all(callable(cv.check_function(c)) for c in checks.CHECKS if c.run)
    assert [c.name for c in checks.CHECKS if not c.run] == ["gears"]


def test_every_heading_in_the_code_is_a_check():
    src = Path(checks.__file__).parents[1]
    heads = {h for f in src.rglob("*.py") if "templates" not in f.parts
             for h in re.findall(r'rep\.head\("([^"]+)"', f.read_text(encoding="utf-8"))}
    assert heads == set(checks.NAMES)


def test_a_plan_can_name_every_check_and_the_report_answers_under_that_name():
    """2026-12-28, Spider-Bot: features, closed, seat and openings could not be named, so five musts went to the image
    judge, who cannot see them. And «gears» could be named, but its lines sat in «motion»: its must stayed pending."""
    assert rounds.VERIFY_CHECKS == checks.NAMES
    rep = cv.Report()
    for name in checks.NAMES:
        rep.head(name, "a note: with (marks)")
        rep.ok("fine")
    found = rep.to_dict()["checks"]
    assert list(found) == list(checks.NAMES) and all(v["ok"] == 1 for v in found.values())


@pytest.mark.parametrize("line,name", [("== 2 motion: overlaps   3 gears: backlash", "motion"), ("== 9 joints: x", "joints"),
                                       ("== 9b junction sections: x", "junction"), ("== keep-out: x", "keep-out")])
def test_reports_written_before_0_12_are_still_read(line, name):
    assert cv.Report.section(line) == name
