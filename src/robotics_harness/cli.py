"""`rh`: one entry point for every harness tool. `rh --help` lists them."""
import sys

from . import __version__


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print(f"rh {__version__}")
        return 0
    if argv[0] in ("-V", "--version"):
        print(__version__)
        return 0
    print(f"rh: unknown command {argv[0]!r}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
