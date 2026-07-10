"""Opérations sur les photos : aperçu, recadrage, suppression, export.

Ce module ne dépend pas de Qt : il manipule uniquement des fichiers et des
images (Pillow), ce qui le rend simple à tester indépendamment de l'interface.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageOps

from . import paths
from .device import list_photos

# Côté le plus long de l'aperçu affiché dans la fenêtre de recadrage.
PREVIEW_MAX = 1400


def _ensure_local(path: Path) -> Path:
    """Garantit que `path` est bien dans le dossier d'import local.

    SÉCURITÉ : recadrage et suppression ne doivent JAMAIS pouvoir modifier un
    fichier situé sur la carte de l'appareil. Toute opération sur un fichier
    hors du dossier d'import local est refusée. Seule `delete_device_photos`
    (bouton « Vider l'appareil ») est autorisée à écrire sur l'appareil.
    """
    resolved = Path(path).resolve()
    import_root = paths.import_dir().resolve()
    try:
        resolved.relative_to(import_root)
    except ValueError as exc:
        raise ValueError(
            f"Sécurité : opération refusée sur un fichier hors du dossier "
            f"local ({path})."
        ) from exc
    return resolved


def load_preview(source: Path) -> tuple[Image.Image, tuple[int, int]]:
    """Renvoie (aperçu réduit, taille réelle) d'une photo.

    L'aperçu est une version réduite (orientation EXIF appliquée) affichable
    sans saturer la mémoire. La « taille réelle » correspond à l'image pleine
    résolution *après* application de l'orientation : elle sert à convertir le
    rectangle de recadrage tracé sur l'aperçu vers les pixels réels.
    """
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)
        full_size = img.size  # (largeur, hauteur) réelles, orientées
        img.thumbnail((PREVIEW_MAX, PREVIEW_MAX))
        preview = img.convert("RGB")
    return preview, full_size


def crop_image(source: Path, box: tuple[int, int, int, int]) -> None:
    """Recadre la photo `source` selon `box` (gauche, haut, droite, bas).

    Les coordonnées sont exprimées en pixels de l'image réelle orientée.
    Le résultat écrase la copie de travail (jamais l'original de l'appareil).
    """
    source = _ensure_local(source)  # sécurité : jamais sur l'appareil
    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)
        cropped = img.crop(box).convert("RGB")
    cropped.save(source, "JPEG", quality=95)


def delete_photo(working: Path, thumbnail: Path | None = None) -> None:
    """Supprime la copie de travail d'une photo (et sa miniature).

    N'affecte jamais l'original présent sur l'appareil : seule la copie locale
    est retirée du lot en cours.
    """
    working = _ensure_local(working)  # sécurité : jamais sur l'appareil
    working.unlink(missing_ok=True)
    if thumbnail is not None:
        thumbnail.unlink(missing_ok=True)


def delete_device_photos(mount: Path) -> tuple[int, list[tuple[Path, str]]]:
    """Supprime DÉFINITIVEMENT toutes les photos présentes sur l'appareil.

    Action irréversible : efface les fichiers image sur la carte de l'appareil.
    Les vidéos (le cas échéant) ne sont pas touchées. Renvoie le nombre de
    photos effacées et la liste des échecs éventuels.
    """
    deleted = 0
    failed: list[tuple[Path, str]] = []
    for photo in list_photos(mount):
        try:
            photo.path.unlink()
            deleted += 1
        except OSError as exc:
            failed.append((photo.path, str(exc)))
    return deleted, failed


def export_all(files: list[Path], dest_dir: Path) -> list[Path]:
    """Copie tous les `files` vers `dest_dir`. Renvoie la liste des copies."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    exported: list[Path] = []
    for source in files:
        target = dest_dir / source.name
        shutil.copy2(source, target)
        exported.append(target)
    return exported


def open_folder(path: Path) -> None:
    """Ouvre un dossier dans l'explorateur de fichiers du système."""
    if sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    elif sys.platform.startswith("win"):
        os.startfile(str(path))  # type: ignore[attr-defined]
    else:
        subprocess.run(["xdg-open", str(path)], check=False)
