"""Thread d'arrière-plan : détection, import et génération des miniatures.

Tout le travail « lent » (copie USB, décodage d'images 88 Mpx) se fait ici,
hors du thread graphique, pour que la fenêtre reste fluide. La communication
avec l'interface passe uniquement par des signaux Qt.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from .. import paths
from ..device import find_device_mount, list_photos
from ..importer import import_photos
from ..thumbnails import generate_thumbnail


@dataclass
class LoadedPhoto:
    """Une photo importée, prête à être affichée."""

    name: str
    original: Path      # copie locale pleine résolution
    thumbnail: Path     # vignette pour la galerie


class LoaderWorker(QThread):
    """Détecte l'appareil, importe les photos et génère les miniatures."""

    device_found = Signal(str)          # point de montage
    device_missing = Signal()           # aucun appareil détecté
    photo_ready = Signal(object)        # LoadedPhoto (une par une)
    progress = Signal(int, int)         # (traitées, total)
    finished_loading = Signal(int)      # nombre total de photos
    failed = Signal(str)                # message d'erreur

    def run(self) -> None:  # noqa: D102 (exécuté dans le thread)
        try:
            mount = find_device_mount()
            if mount is None:
                self.device_missing.emit()
                return
            self.device_found.emit(str(mount))

            photos = list_photos(mount)
            if not photos:
                self.finished_loading.emit(0)
                return

            # Étape 2 : copie locale (rapide, avec anti-doublon).
            target_dir = paths.import_dir()
            import_photos(photos, target_dir)

            # Génère les miniatures une par une et prévient l'interface.
            thumb_dir = paths.thumbnail_dir()
            total = len(photos)
            for index, photo in enumerate(photos, start=1):
                if self.isInterruptionRequested():
                    break
                working = target_dir / photo.name
                thumbnail = generate_thumbnail(working, thumb_dir)
                self.photo_ready.emit(
                    LoadedPhoto(
                        name=photo.name,
                        original=working,
                        thumbnail=thumbnail,
                    )
                )
                self.progress.emit(index, total)

            self.finished_loading.emit(total)
        except Exception as exc:  # remonte proprement à l'interface
            self.failed.emit(str(exc))
