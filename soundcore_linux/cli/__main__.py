"""Allow running via `python3 -m soundcore_linux.cli`."""

import sys

from .main import main

if __name__ == "__main__":
    raise SystemExit(main())
