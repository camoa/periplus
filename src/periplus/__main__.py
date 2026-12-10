"""``python -m periplus``: the entry the installed ``periplus`` command runs."""

import sys

from periplus.cli import main

if __name__ == "__main__":
    sys.exit(main())
