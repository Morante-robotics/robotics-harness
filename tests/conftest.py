"""Tests import the example project's `cad` package (fits, dfm, cots) as a project would: its root on sys.path."""
import os
import sys

EXAMPLE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "boxed-block")
sys.path.insert(0, os.path.abspath(EXAMPLE))
