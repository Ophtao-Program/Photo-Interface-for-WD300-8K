"""Constantes de configuration du projet WD300-8K.

Regroupe au même endroit les valeurs susceptibles de changer si l'appareil
ou l'organisation des dossiers évolue.
"""

from __future__ import annotations

# --- Appareil photo -------------------------------------------------------

# Nom du volume USB tel qu'il apparaît quand l'appareil est branché.
# Sur macOS : /Volumes/UDISKWD300
# Sur Windows : une lettre de lecteur dont le label de volume vaut UDISKWD300
VOLUME_LABEL = "UDISKWD300"

# Nom du dossier standard DCIM où les appareils photo rangent les médias.
DCIM_DIRNAME = "DCIM"

# Extensions considérées comme des photos (comparées en minuscules).
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}

# Extensions considérées comme des vidéos (filtrées de l'import photo).
VIDEO_EXTENSIONS = {".mp4", ".mov", ".avi"}


# --- Destination ----------------------------------------------------------

# Nom du dossier créé sur le Bureau pour recevoir les photos sélectionnées.
DESKTOP_OUTPUT_DIRNAME = "Photo 88 Mega Pixels"
