"""Every bought-part module in cad/cots/ has its fields and a source listed in hardware.md."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def test_cots():
    from cad import cots
    assert cots.problems() == []
