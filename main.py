#!/usr/bin/env python3
"""Point d'entrée de l'application WD300-8K.

Lancement :
    python main.py            # mode normal : détection à l'ouverture
    python main.py --watch     # mode surveillance : démarre dès qu'on branche
"""

import argparse

from wd300.gui import run


def main() -> int:
    parser = argparse.ArgumentParser(description="Photos WD300-8K")
    parser.add_argument(
        "--watch",
        action="store_true",
        help="mode surveillance : surveille l'appareil et démarre "
        "automatiquement dès qu'il est branché",
    )
    args = parser.parse_args()
    return run(watch=args.watch)


if __name__ == "__main__":
    raise SystemExit(main())
