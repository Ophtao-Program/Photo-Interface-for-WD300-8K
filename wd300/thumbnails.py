"""Génération de miniatures (vignettes) pour l'affichage en galerie.

Les photos du WD300-8K font ~88 mégapixels : on ne peut pas les afficher
telles quelles. On génère une version réduite, mise en cache sur le disque
pour ne la recalculer qu'une seule fois par photo.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageOps

# Côté le plus long de la miniature, en pixels. 400 px donne un rendu net
# même sur écran « Retina » quand la vignette est affichée vers 200 px.
THUMBNAIL_MAX = 400


def generate_thumbnail(
    source: Path,
    cache_dir: Path,
    max_size: int = THUMBNAIL_MAX,
) -> Path:
    """Renvoie le chemin d'une miniature de `source`, en la créant si besoin.

    La miniature est mise en cache dans `cache_dir`. Elle est régénérée si elle
    manque ou si la photo source est plus récente que la miniature existante.
    L'orientation EXIF est respectée (photos prises en portrait, etc.).
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{source.stem}.jpg"

    if target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
        return target

    with Image.open(source) as img:
        img = ImageOps.exif_transpose(img)  # applique l'orientation EXIF
        img.thumbnail((max_size, max_size))
        img = img.convert("RGB")
        img.save(target, "JPEG", quality=85)

    return target
