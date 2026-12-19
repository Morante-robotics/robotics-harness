"""The project's CAD designs as one package, so a design takes another's numbers by importing its build.py (one
source per number), never by copying a value or loading a file by its path.

Every script (build.py, verify.py, checks, figures) starts with the project root on sys.path:

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    from cad import design, fits
    G = design("gear-train")             # cad/gear-train/build.py

Design folders are kebab-case, which an import statement cannot spell; design() imports them by name. Each module
is loaded once per process, whoever asks for it first.
"""
import importlib


def design(name):
    """The build.py of design folder cad/<name>/, as a module."""
    return importlib.import_module(f"cad.{name}.build")
