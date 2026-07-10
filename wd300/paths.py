"""Chemins de travail de l'application (multiplateforme).

- dossier d'import : copie locale des photos de l'appareil
- dossier de miniatures : cache des vignettes générées
- dossier de sortie : sur le Bureau, pour les photos sélectionnées (étape 6)
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from . import config

APP_DIRNAME = "WD300-8K"


def app_data_dir() -> Path:
    """Dossier de données de l'application, selon le système."""
    home = Path.home()
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support"
    elif sys.platform.startswith("win"):
        base = Path(os.environ.get("LOCALAPPDATA", str(home)))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", str(home / ".local" / "share")))
    return base / APP_DIRNAME


def import_dir() -> Path:
    """Dossier local recevant la copie des photos de l'appareil."""
    path = app_data_dir() / "import"
    path.mkdir(parents=True, exist_ok=True)
    return path


def thumbnail_dir() -> Path:
    """Dossier cache des miniatures."""
    path = app_data_dir() / "thumbnails"
    path.mkdir(parents=True, exist_ok=True)
    return path


def desktop_dir() -> Path:
    """Bureau de l'utilisateur (best effort, multiplateforme)."""
    candidate = Path.home() / "Desktop"
    if candidate.is_dir():
        return candidate
    # Certains systèmes localisent le Bureau ; on retombe sur le home.
    return Path.home()


def desktop_output_dir() -> Path:
    """Dossier de destination sur le Bureau pour les photos gardées."""
    path = desktop_dir() / config.DESKTOP_OUTPUT_DIRNAME
    path.mkdir(parents=True, exist_ok=True)
    return path
