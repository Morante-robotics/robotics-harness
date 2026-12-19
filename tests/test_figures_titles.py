"""figures.py: titles are wrapped to the picture and a title that cannot fit fails the build; step words are plain."""
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pytest

import robotics_harness.core.figures as figures  # noqa: E402

NB = " "


def test_long_title_is_wrapped_inside_the_image():
    fig, _ = plt.subplots(figsize=(6.5, 6.5))
    figures.put_title(fig, "spine assembly (steps 2-15): lower it into the base, then slide 1 mm back (2 mm hex key) " * 2)
    figures.check_titles(fig)


def test_unbreakable_title_fails():
    fig, _ = plt.subplots(figsize=(3, 3))
    figures.put_title(fig, "x" * 200)
    with pytest.raises(figures.TitleOverflow):
        figures.check_titles(fig)


def test_title_moved_outside_fails():
    fig, _ = plt.subplots(figsize=(6, 6))
    t = figures.put_title(fig, "short")
    t.set_x(1.2)
    with pytest.raises(figures.TitleOverflow):
        figures.check_titles(fig)


def _st(path=None, d=(0, 0, 1)):
    return {"names": ("a",), "d": np.array(d, float), "path": [np.array(m, float) for m in path] if path else None,
            "bench": None}


class _Spec:
    LABELS = {"en": {"a": "idler 1"}}


def test_motion_words():
    sp = _Spec()
    assert figures.step_title(_st(), sp, "en") == "idler 1: from above"
    assert figures.step_title(_st(d=(-1, 0, 0)), sp, "en") == "idler 1: from the left side"
    assert figures.step_title(_st(d=(0, 0, -1)), sp, "en") == "idler 1: from below"
    p = [[0, -1, -30.0167], [0, 1, 0]]
    assert figures.step_title(_st(p, d=(0, -1, 0)), sp, "en") == f"idler 1: from above, then slide 1{NB}mm back"
    p = [[0, 0, -30], [-6.531, 0, -0.95]]
    assert figures.step_title(_st(p, d=(1, 0, 0.1)), sp, "en") == f"idler 1: from above, then slide 6.6{NB}mm to the left"
