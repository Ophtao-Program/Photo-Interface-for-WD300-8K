# Photo WD300-8K

> Application de bureau pour l'ophtalmologue : récupérer, trier, recadrer et
> archiver en un geste les photos de l'appareil **WD300-8K**.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Interface](https://img.shields.io/badge/Interface-PySide6%20(Qt)-41cd52)
![Plateformes](https://img.shields.io/badge/Plateformes-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)

L'appareil photo **WD300-8K** produit des clichés en très haute résolution
(~88 mégapixels). Branché en USB, il apparaît comme un volume amovible nommé
`UDISKWD300` (formaté en FAT32). Cet outil automatise tout le travail autour de
ces photos, dans une interface volontairement **sobre et rapide à prendre en
main**, pensée pour un usage en cabinet médical.

![Galerie de l'application](docs/galerie.png)

---

## Sommaire

- [Fonctionnalités](#fonctionnalités)
- [Aperçu](#aperçu)
- [Prérequis](#prérequis)
- [Installation](#installation)
- [Utilisation](#utilisation)
  - [Mode normal](#mode-normal)
  - [Mode surveillance (watchdog)](#mode-surveillance-watchdog)
- [Le flux de travail type](#le-flux-de-travail-type)
- [Sécurité des données de l'appareil](#sécurité-des-données-de-lappareil)
- [Architecture du projet](#architecture-du-projet)
- [Compatibilité](#compatibilité)
- [Dépannage](#dépannage)
- [Feuille de route](#feuille-de-route)
- [Licence](#licence)

---

## Fonctionnalités

- 🔌 **Détection automatique** de l'appareil (macOS, Windows, Linux). Sous
  Windows, le bon lecteur est retrouvé par son nom de volume, quelle que soit
  la lettre attribuée.
- ⬇️ **Import** des photos sur l'ordinateur (copie locale, anti-doublon).
- 🖼️ **Galerie** claire de miniatures, réagencée automatiquement, fluide même
  avec des images de 88 mégapixels.
- ✂️ **Recadrage** en pleine résolution : tracez un rectangle, validez.
- 🗑️ **Tri** : sélection multiple et suppression en un clic des photos inutiles.
- 📤 **Export** des photos gardées vers un dossier sur le Bureau
  (`Photo 88 Mega Pixels`).
- 🧹 **Vider l'appareil** : effacement des originaux sur la carte (après
  confirmation), pour préparer le patient suivant.
- 👁️ **Mode surveillance** : le programme tourne en arrière-plan et ouvre
  automatiquement la fenêtre dès que l'appareil est branché.

## Aperçu

| Galerie | Recadrage |
|---------|-----------|
| ![Galerie](docs/galerie.png) | ![Recadrage](docs/recadrage.png) |

> Les captures utilisent des images de démonstration synthétiques (aucune photo
> de patient).

## Prérequis

- **Python 3.10 ou supérieur**
- Dépendances Python : **PySide6** (interface Qt) et **Pillow** (traitement
  d'image). Elles s'installent en une commande (voir ci-dessous).

## Installation

```bash
# 1. Récupérer le projet
git clone <URL-du-dépôt> photo_WD300-8K
cd photo_WD300-8K

# 2. (Recommandé) créer un environnement virtuel
python -m venv .venv
# macOS / Linux :
source .venv/bin/activate
# Windows :
.venv\Scripts\activate

# 3. Installer les dépendances
pip install -r requirements.txt
```

## Utilisation

### Mode normal

```bash
python main.py
```

La fenêtre s'ouvre, détecte l'appareil, importe les photos et les affiche.
Le bouton **Rafraîchir** relance la détection (par exemple après avoir
rebranché l'appareil).

### Mode surveillance (watchdog)

```bash
python main.py --watch
```

Le programme démarre **sans fenêtre** et tourne en arrière-plan (une icône
apparaît dans la barre système / des menus). Dès que l'appareil `UDISKWD300`
est branché, la fenêtre **s'ouvre automatiquement avec les photos déjà
importées**.

- Fermer la fenêtre ne quitte pas le programme : elle est simplement masquée,
  et la surveillance continue. Un nouveau branchement la rouvre (patient
  suivant).
- Pour quitter réellement, utilisez **Quitter** dans le menu de l'icône système.

## Le flux de travail type

1. **Brancher** l'appareil → les photos apparaissent dans la galerie.
2. **Trier** : sélectionner les photos inutiles (Cmd/Ctrl ou Maj + clic) et
   cliquer **Supprimer la sélection** (ou touche Suppr).
3. **Recadrer** si besoin : double-clic sur une photo → tracer la zone à
   garder → **Recadrer**.
4. **Envoyer** : toutes les photos restantes sont copiées dans le dossier
   `Photo 88 Mega Pixels` sur le Bureau.
5. **Vider l'appareil** (optionnel) : effacer les originaux de la carte pour le
   patient suivant.

## Sécurité des données de l'appareil

L'intégrité des photos est une priorité. L'appareil est traité en
**lecture seule** partout, à **une seule exception** : le bouton
« Vider l'appareil », qui efface *toutes* les photos d'un coup, après
confirmation explicite.

Le recadrage et la suppression du lot n'agissent **que sur la copie locale**.
Un garde-fou interne (`operations._ensure_local`) **refuse toute écriture ou
suppression sur un fichier situé hors du dossier d'import local** : il est donc
techniquement impossible, via ces actions, de modifier ou d'effacer une photo
directement sur la carte de l'appareil.

## Architecture du projet

```
photo_WD300-8K/
├── main.py                 # point d'entrée (options : --watch)
├── wd300/                  # cœur métier
│   ├── config.py           # constantes (nom de volume, extensions…)
│   ├── device.py           # détection de l'appareil + listage des photos
│   ├── importer.py         # copie des photos vers l'ordinateur
│   ├── thumbnails.py       # génération des miniatures (Pillow)
│   ├── operations.py       # recadrage, suppression, export, garde-fou
│   ├── paths.py            # dossiers de travail (import, cache, Bureau)
│   └── gui/                # interface graphique (Qt/PySide6)
│       ├── worker.py       # thread d'arrière-plan (import + vignettes)
│       ├── editor.py       # fenêtre de recadrage / suppression
│       └── main_window.py  # fenêtre principale, galerie, watchdog
├── scripts/
│   └── check_device.py     # test en ligne de commande (sans interface)
├── docs/                   # captures d'écran
├── requirements.txt
└── README.md
```

Le cœur métier (`device`, `importer`, `operations`…) ne dépend pas de
l'interface : il peut être testé seul, en ligne de commande.

```bash
# Détecter l'appareil et lister les photos, sans interface :
python -m scripts.check_device
```

## Compatibilité

| Système              | État                                                       |
|----------------------|------------------------------------------------------------|
| **Windows 10 / 11**  | Cible principale (PC du cabinet).                          |
| **macOS**            | Pris en charge (poste de développement).                  |
| **Linux**            | Pris en charge (détection via `/media`, `/run/media`…).   |

L'application est développée sur macOS et destinée aux PC Windows du cabinet ;
le code de détection et les chemins sont multiplateformes.

## Dépannage

- **« Appareil non détecté »** : vérifiez que le volume s'appelle bien
  `UDISKWD300`. Le nom attendu est défini dans
  [`wd300/config.py`](wd300/config.py) (`VOLUME_LABEL`).
- **La fenêtre ne s'ouvre pas en mode `--watch`** : c'est normal tant que
  l'appareil n'est pas branché. Le programme attend en arrière-plan ; branchez
  l'appareil pour la faire apparaître.
- **Aucune icône dans la barre système** : certains environnements Linux n'ont
  pas de zone de notification. Le programme fonctionne quand même ; quittez-le
  depuis le terminal (Ctrl + C).
- **`pip install` échoue sur PySide6** : mettez `pip` à jour
  (`python -m pip install --upgrade pip`) et vérifiez que vous utilisez
  Python 3.10+.

## Feuille de route

- [ ] Recadrage avec rectangle déplaçable / redimensionnable après tracé.
- [ ] Empaquetage en exécutable Windows (`.exe`) pour un lancement sans Python.
- [ ] Lancement automatique du mode surveillance au démarrage de la session.

## Licence

Projet interne. Licence à préciser par le propriétaire du dépôt avant toute
diffusion publique.
