"""Étape 2 — Import (copie) des photos depuis l'appareil vers un dossier local.

On copie les fichiers depuis le volume USB vers un dossier de travail sur le
disque de l'ordinateur. Travailler sur une copie locale est important :
  - lecture bien plus rapide qu'en USB pour l'affichage/recadrage,
  - on ne modifie jamais les originaux présents sur la carte,
  - l'appareil peut être débranché une fois l'import terminé.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

from .device import Photo


@dataclass
class ImportResult:
    """Bilan d'un import."""

    imported: list[Path]        # fichiers effectivement copiés
    skipped: list[Path]         # fichiers déjà présents (non recopiés)
    failed: list[tuple[Path, str]]  # (source, message d'erreur)

    @property
    def total(self) -> int:
        return len(self.imported) + len(self.skipped) + len(self.failed)


# Signature d'un éventuel callback de progression : (index, total, photo).
ProgressCallback = Callable[[int, int, Photo], None]


def import_photos(
    photos: Iterable[Photo],
    dest_dir: Path,
    *,
    overwrite: bool = False,
    progress: ProgressCallback | None = None,
) -> ImportResult:
    """Copie les `photos` vers `dest_dir`.

    - Crée `dest_dir` si nécessaire.
    - Par défaut, ne recopie pas un fichier déjà présent et identique en taille
      (évite les doublons quand on relance l'import).
    - `progress` est appelé (si fourni) après le traitement de chaque photo,
      ce qui permettra plus tard de brancher une barre de progression.
    """
    photos = list(photos)
    dest_dir.mkdir(parents=True, exist_ok=True)

    result = ImportResult(imported=[], skipped=[], failed=[])
    total = len(photos)

    for index, photo in enumerate(photos, start=1):
        target = dest_dir / photo.name
        try:
            if not overwrite and _already_imported(photo, target):
                result.skipped.append(target)
            else:
                # copy2 préserve les métadonnées (dates, etc.).
                shutil.copy2(photo.path, target)
                result.imported.append(target)
        except OSError as exc:
            result.failed.append((photo.path, str(exc)))

        if progress is not None:
            progress(index, total, photo)

    return result


def _already_imported(photo: Photo, target: Path) -> bool:
    """Vrai si `target` existe déjà avec la même taille que la source."""
    if not target.exists():
        return False
    try:
        return target.stat().st_size == photo.size
    except OSError:
        return False
