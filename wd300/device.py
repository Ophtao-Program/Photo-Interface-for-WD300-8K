"""Étape 1 — Détection de l'appareil photo WD300-8K et listage des photos.

Ce module est volontairement indépendant de toute interface graphique : il ne
dépend que de la bibliothèque standard, ce qui le rend facile à tester en
ligne de commande.

Le point d'entrée principal est :
    - find_device_mount()  -> chemin du volume monté, ou None
    - list_photos(mount)   -> liste des photos (objets Photo)
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import config


@dataclass(frozen=True)
class Photo:
    """Une photo présente sur l'appareil.

    path  : chemin absolu du fichier sur le volume USB.
    name  : nom du fichier (ex. « IMG-0004-A.jpg »).
    size  : taille en octets.
    mtime : date de dernière modification (datetime).
    """

    path: Path
    name: str
    size: int
    mtime: datetime

    @property
    def size_mb(self) -> float:
        """Taille en mégaoctets, pratique pour l'affichage."""
        return self.size / (1024 * 1024)


# ---------------------------------------------------------------------------
# Détection multiplateforme du volume
# ---------------------------------------------------------------------------


def find_device_mount(volume_label: str = config.VOLUME_LABEL) -> Path | None:
    """Cherche le point de montage de l'appareil et le renvoie, sinon None.

    La méthode dépend du système d'exploitation :
      - macOS   : /Volumes/<label>
      - Windows : on parcourt les lecteurs et on lit leur label de volume
      - Linux   : /media/<user>/<label>, /run/media/<user>/<label>, /mnt/<label>
    """
    if sys.platform == "darwin":
        return _find_mount_macos(volume_label)
    if sys.platform.startswith("win"):
        return _find_mount_windows(volume_label)
    return _find_mount_linux(volume_label)


def _find_mount_macos(volume_label: str) -> Path | None:
    candidate = Path("/Volumes") / volume_label
    return candidate if candidate.is_dir() else None


def _find_mount_linux(volume_label: str) -> Path | None:
    user = os.environ.get("USER", "")
    candidates = [
        Path("/media") / user / volume_label,
        Path("/run/media") / user / volume_label,
        Path("/media") / volume_label,
        Path("/mnt") / volume_label,
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


def _find_mount_windows(volume_label: str) -> Path | None:
    """Parcourt les lecteurs Windows et renvoie celui dont le label correspond.

    On utilise l'API Win32 via ctypes pour lire le label de chaque lecteur,
    sans dépendance externe.
    """
    import ctypes
    import string

    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]

    # GetLogicalDrives renvoie un masque de bits : bit 0 = A:, bit 1 = B:, etc.
    drives_bitmask = kernel32.GetLogicalDrives()
    for index, letter in enumerate(string.ascii_uppercase):
        if not (drives_bitmask >> index) & 1:
            continue
        root = f"{letter}:\\"
        label = _windows_volume_label(root)
        if label and label.strip().upper() == volume_label.upper():
            return Path(root)
    return None


def _windows_volume_label(drive_root: str) -> str | None:
    """Lit le label de volume d'un lecteur Windows (ex. « C:\\ »)."""
    import ctypes

    kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]

    volume_name_buf = ctypes.create_unicode_buffer(1024)
    fs_name_buf = ctypes.create_unicode_buffer(1024)
    serial = ctypes.c_ulong()
    max_component = ctypes.c_ulong()
    flags = ctypes.c_ulong()

    ok = kernel32.GetVolumeInformationW(
        ctypes.c_wchar_p(drive_root),
        volume_name_buf,
        ctypes.sizeof(volume_name_buf),
        ctypes.byref(serial),
        ctypes.byref(max_component),
        ctypes.byref(flags),
        fs_name_buf,
        ctypes.sizeof(fs_name_buf),
    )
    if ok:
        return volume_name_buf.value
    return None


# ---------------------------------------------------------------------------
# Listage des photos
# ---------------------------------------------------------------------------


def list_photos(
    mount: Path,
    extensions: set[str] | None = None,
) -> list[Photo]:
    """Renvoie la liste des photos présentes sur le volume, triées par nom.

    On scanne le dossier DCIM et tous ses sous-dossiers (100MEDIA, 101MEDIA…),
    en ignorant les fichiers et dossiers cachés (commençant par « . »),
    notamment les fichiers de métadonnées macOS « ._xxx ».
    """
    if extensions is None:
        extensions = config.IMAGE_EXTENSIONS

    dcim = mount / config.DCIM_DIRNAME
    # Certains appareils écrivent directement à la racine : on gère les deux cas.
    search_root = dcim if dcim.is_dir() else mount

    photos: list[Photo] = []
    for path in _iter_media_files(search_root):
        if path.suffix.lower() not in extensions:
            continue
        try:
            stat = path.stat()
        except OSError:
            # Fichier illisible (déconnexion en cours de scan) : on l'ignore.
            continue
        photos.append(
            Photo(
                path=path,
                name=path.name,
                size=stat.st_size,
                mtime=datetime.fromtimestamp(stat.st_mtime),
            )
        )

    photos.sort(key=lambda p: p.name)
    return photos


def _iter_media_files(root: Path):
    """Parcourt récursivement `root` en sautant les entrées cachées."""
    for dirpath, dirnames, filenames in os.walk(root):
        # Ne pas descendre dans les dossiers cachés (.thumb, .s, .t, .data…).
        dirnames[:] = [d for d in dirnames if not d.startswith(".")]
        for filename in filenames:
            if filename.startswith("."):
                # Ignore les fichiers cachés et les « ._xxx » de macOS.
                continue
            yield Path(dirpath) / filename
