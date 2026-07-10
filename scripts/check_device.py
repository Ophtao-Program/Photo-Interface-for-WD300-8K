#!/usr/bin/env python3
"""Test en ligne de commande des étapes 1 et 2 (sans interface graphique).

Usage :
    python -m scripts.check_device            # détecte + liste les photos
    python -m scripts.check_device --import    # + copie vers ./_import_test

À lancer depuis la racine du projet, l'appareil branché en USB.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Permet de lancer le script directement (python scripts/check_device.py).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from wd300 import find_device_mount, import_photos, list_photos  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--import",
        dest="do_import",
        action="store_true",
        help="copie les photos dans ./_import_test",
    )
    args = parser.parse_args()

    print("→ Recherche de l'appareil WD300-8K…")
    mount = find_device_mount()
    if mount is None:
        print("✗ Appareil introuvable. Est-il bien branché en USB ?")
        return 1
    print(f"✓ Appareil détecté : {mount}")

    photos = list_photos(mount)
    if not photos:
        print("✗ Aucune photo trouvée sur l'appareil.")
        return 1

    print(f"\n✓ {len(photos)} photo(s) trouvée(s) :")
    total_mb = 0.0
    for photo in photos:
        total_mb += photo.size_mb
        print(
            f"   • {photo.name:<20} {photo.size_mb:6.2f} Mo   "
            f"{photo.mtime:%Y-%m-%d %H:%M}"
        )
    print(f"\n   Total : {total_mb:.1f} Mo")

    if args.do_import:
        dest = Path(__file__).resolve().parent.parent / "_import_test"
        print(f"\n→ Import vers {dest} …")

        def show_progress(index: int, total: int, photo) -> None:
            print(f"   [{index}/{total}] {photo.name}")

        result = import_photos(photos, dest, progress=show_progress)
        print(
            f"\n✓ Import terminé : {len(result.imported)} copiée(s), "
            f"{len(result.skipped)} ignorée(s), {len(result.failed)} échec(s)."
        )
        for source, error in result.failed:
            print(f"   ✗ {source.name} : {error}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
