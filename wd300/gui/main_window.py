"""Fenêtre principale : galerie des photos, recadrage, suppression, envoi.

Interface sobre :
  - une barre du haut : état de l'appareil + boutons « Rafraîchir » / « Envoyer »
  - au centre : la galerie de miniatures (réagencée automatiquement)
  - une barre du bas : progression de l'import

Double-cliquer (ou clic droit) une photo permet de la recadrer ou la supprimer.
« Envoyer » copie toutes les photos restantes dans le dossier Bureau.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPixmap,
    QShortcut,
)
from PySide6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import config, device, operations, paths
from .editor import PhotoEditor
from .worker import LoadedPhoto, LoaderWorker

# Intervalle de surveillance de l'appareil en mode watchdog (millisecondes).
WATCH_INTERVAL_MS = 2000

# Taille d'affichage des vignettes dans la galerie.
ICON_SIZE = 200
CELL_WIDTH = ICON_SIZE + 24
CELL_HEIGHT = ICON_SIZE + 44  # place pour le nom du fichier sous l'image

STYLESHEET = """
QMainWindow, QWidget#central { background: #f5f5f7; }
QLabel#status { color: #333; font-size: 14px; }
QPushButton {
    background: #ffffff; border: 1px solid #cfcfd4; border-radius: 6px;
    padding: 6px 14px; font-size: 13px;
}
QPushButton:hover { background: #f0f0f3; }
QPushButton:disabled { color: #999; }
QPushButton#primary {
    background: #0a84ff; color: #ffffff; border: none; font-weight: 600;
}
QPushButton#primary:hover { background: #0a74e0; }
QPushButton#primary:disabled { background: #a9d0ff; color: #eef; }
QPushButton#danger { color: #b00020; border-color: #e6b3ba; }
QPushButton#danger:hover { background: #fdeef0; }
QPushButton#danger:disabled { color: #d7aab0; border-color: #eee0e2; }
QLabel#hint { color: #777; font-size: 12px; }
QListWidget {
    background: #ffffff; border: 1px solid #e2e2e6; border-radius: 8px;
    padding: 8px;
}
QListWidget::item {
    color: #444; border-radius: 6px; padding: 4px;
}
QListWidget::item:selected { background: #d9e8ff; color: #000; }
"""


class MainWindow(QMainWindow):
    # Demande d'ouverture venue d'un AUTRE thread (ordre « ouvrir » d'Ophtao-App,
    # lu sur stdin par lancer_wd300.py). Passer par un signal est obligatoire :
    # toucher la fenêtre depuis ce thread planterait Qt. La connexion devient
    # automatiquement « queued », donc _reveal s'exécute sur le thread graphique.
    ouverture_demandee = Signal()

    def __init__(self, watch: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("WD300-8K — Photos")
        self.resize(960, 680)
        self.setStyleSheet(STYLESHEET)

        self._worker: LoaderWorker | None = None
        self._watch = watch
        self._device_present = False
        self._watch_timer: QTimer | None = None
        self._tray: QSystemTrayIcon | None = None
        self._quitting = False
        self._build_ui()

        if self._watch:
            # Mode surveillance : la fenêtre reste masquée et le programme
            # tourne en arrière-plan. Elle ne s'ouvrira qu'à la détection
            # de l'appareil (voir _on_device_found).
            #
            # Cas Ophtao-App : l'hôte lance ses ouvriers avec la fenêtre de
            # démarrage masquée (STARTUPINFO wShowWindow=SW_HIDE). Qt applique
            # cet état à la PREMIÈRE fenêtre affichée : sans précaution, le
            # premier show() resterait invisible et la fenêtre ne pourrait
            # jamais apparaître. On « consomme » cet état ici, sur un show()
            # volontairement suivi de hide() — invisible dans les deux cas.
            if os.environ.get("OPHTAO_HOTE") == "1":
                self.show()
                self.hide()
                # Pas de seconde icône système : la pastille d'Ophtao-App
                # affiche déjà l'état de ce module et porte « Ouvrir la fenêtre
                # WD300-8K » (modules/wd300/integration.ts). Son « Quitter »
                # n'aurait de toute façon pas de sens ici : le cœur relancerait
                # aussitôt l'ouvrier qu'il supervise.
                self.ouverture_demandee.connect(self._reveal)
            else:
                self._setup_tray()
            self._start_watch()
        else:
            # Mode normal : une détection immédiate à l'ouverture.
            self.reload()

    # -- Construction de l'interface --------------------------------------

    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Barre du haut : état + boutons Rafraîchir / Envoyer.
        header = QHBoxLayout()
        self.status_label = QLabel("Recherche de l'appareil…")
        self.status_label.setObjectName("status")
        self.refresh_button = QPushButton("Rafraîchir")
        self.refresh_button.clicked.connect(self.reload)
        self.delete_button = QPushButton("Supprimer la sélection")
        self.delete_button.setObjectName("danger")
        self.delete_button.setEnabled(False)
        self.delete_button.clicked.connect(self._delete_selected)
        self.wipe_button = QPushButton("Vider l'appareil")
        self.wipe_button.setObjectName("danger")
        self.wipe_button.clicked.connect(self._wipe_device)
        self.send_button = QPushButton("Envoyer")
        self.send_button.setObjectName("primary")
        self.send_button.setEnabled(False)
        self.send_button.clicked.connect(self._send_all)
        header.addWidget(self.status_label)
        header.addStretch(1)
        header.addWidget(self.refresh_button)
        header.addWidget(self.delete_button)
        header.addWidget(self.wipe_button)
        header.addWidget(self.send_button)
        layout.addLayout(header)

        # Texte d'aide discret.
        hint = QLabel(
            "Cliquez plusieurs photos (Cmd/Ctrl ou Maj) pour les supprimer ensemble. "
            "Double-cliquez une photo pour la recadrer. "
            "« Envoyer » copie toutes les photos restantes sur le Bureau."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        layout.addWidget(hint)

        # Galerie de miniatures.
        self.gallery = QListWidget()
        self.gallery.setViewMode(QListWidget.IconMode)
        self.gallery.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self.gallery.setResizeMode(QListWidget.Adjust)   # réagence au redimensionnement
        self.gallery.setMovement(QListWidget.Static)
        self.gallery.setUniformItemSizes(True)
        self.gallery.setSpacing(8)
        self.gallery.setSelectionMode(QListWidget.ExtendedSelection)
        # Double-clic ou clic droit sur une photo : recadrer / supprimer.
        self.gallery.itemDoubleClicked.connect(self._open_editor)
        self.gallery.setContextMenuPolicy(Qt.CustomContextMenu)
        self.gallery.customContextMenuRequested.connect(self._show_context_menu)
        self.gallery.itemSelectionChanged.connect(self._update_actions_state)
        # Touche Suppr / Retour arrière : supprime la sélection.
        for key in (Qt.Key_Delete, Qt.Key_Backspace):
            shortcut = QShortcut(QKeySequence(key), self.gallery)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(self._delete_selected)
        layout.addWidget(self.gallery, stretch=1)

        # Barre du bas : progression.
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setVisible(False)
        layout.addWidget(self.progress)

    # -- Chargement -------------------------------------------------------

    def reload(self) -> None:
        """(Re)lance la détection + import + génération des miniatures."""
        if self._worker is not None and self._worker.isRunning():
            return  # un chargement est déjà en cours

        self.gallery.clear()
        self.refresh_button.setEnabled(False)
        self.send_button.setEnabled(False)
        self.delete_button.setEnabled(False)
        self.wipe_button.setEnabled(False)
        self.status_label.setText("Recherche de l'appareil…")
        self.progress.setVisible(False)
        self.progress.setValue(0)

        worker = LoaderWorker()
        worker.device_found.connect(self._on_device_found)
        worker.device_missing.connect(self._on_device_missing)
        worker.photo_ready.connect(self._on_photo_ready)
        worker.progress.connect(self._on_progress)
        worker.finished_loading.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.finished.connect(lambda: self.refresh_button.setEnabled(True))
        self._worker = worker
        worker.start()

    # -- Mode surveillance (watchdog) -------------------------------------

    def _setup_tray(self) -> None:
        """Icône dans la barre système : montre que la surveillance tourne."""
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self._tray = None
            return
        self._tray = QSystemTrayIcon(self._make_tray_icon(), self)
        self._tray.setToolTip("WD300-8K — surveillance active")
        menu = QMenu()
        menu.addAction("Ouvrir la fenêtre", self._reveal)
        menu.addSeparator()
        menu.addAction("Quitter", self._quit_app)
        self._tray.setContextMenu(menu)
        self._tray.activated.connect(self._on_tray_activated)
        self._tray.show()

    def _on_tray_activated(self, reason) -> None:
        # Un clic simple/double sur l'icône ouvre la fenêtre.
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._reveal()

    def _make_tray_icon(self) -> QIcon:
        """Dessine une petite icône (œil stylisé) sans fichier externe."""
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#0a84ff"))
        painter.drawEllipse(6, 16, 52, 32)   # contour de l'œil
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(24, 22, 16, 16)  # iris
        painter.setBrush(QColor("#0a2a4a"))
        painter.drawEllipse(29, 27, 6, 6)    # pupille
        painter.end()
        return QIcon(pixmap)

    def _reveal(self) -> None:
        """Affiche la fenêtre et la ramène au premier plan."""
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self) -> None:
        """Quitte réellement le programme (depuis l'icône système)."""
        self._quitting = True
        if self._watch_timer is not None:
            self._watch_timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.requestInterruption()
            self._worker.wait(2000)
        if self._tray is not None:
            self._tray.hide()
        QApplication.quit()

    def _start_watch(self) -> None:
        """Démarre la surveillance : chargement automatique dès qu'on branche."""
        self.status_label.setText(
            "Surveillance active — branchez l'appareil WD300-8K pour démarrer."
        )
        self._watch_timer = QTimer(self)
        self._watch_timer.timeout.connect(self._poll_device)
        self._watch_timer.start(WATCH_INTERVAL_MS)
        # Vérifie tout de suite (l'appareil est peut-être déjà branché).
        self._poll_device()

    def _poll_device(self) -> None:
        """Vérifie périodiquement la présence de l'appareil."""
        if self._worker is not None and self._worker.isRunning():
            return  # un chargement est déjà en cours

        present = device.find_device_mount() is not None
        if present and not self._device_present:
            # L'appareil vient d'être branché : on lance le programme.
            self._device_present = True
            self.raise_()
            self.activateWindow()
            self.reload()
        elif not present and self._device_present:
            # L'appareil a été retiré : on garde les photos déjà chargées.
            self._device_present = False
            self.status_label.setText(
                "Appareil retiré. En attente d'un nouvel appareil…"
            )

    # -- Réactions aux signaux du thread ----------------------------------

    def _on_device_found(self, mount: str) -> None:
        self.status_label.setText(f"Appareil détecté : {mount}")
        self.progress.setVisible(True)
        # En mode surveillance, c'est ici que la fenêtre apparaît.
        if self._watch:
            self._reveal()

    def _on_device_missing(self) -> None:
        self.status_label.setText(
            "Appareil non détecté. Branchez le WD300-8K puis cliquez sur « Rafraîchir »."
        )
        self.progress.setVisible(False)

    def _on_photo_ready(self, photo: LoadedPhoto) -> None:
        item = QListWidgetItem(QIcon(str(photo.thumbnail)), photo.name)
        item.setSizeHint(QSize(CELL_WIDTH, CELL_HEIGHT))
        item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        # On mémorise le chemin de la copie de travail (recadrage / envoi).
        item.setData(Qt.UserRole, str(photo.original))
        self.gallery.addItem(item)
        self._update_actions_state()

    def _on_progress(self, done: int, total: int) -> None:
        self.progress.setMaximum(total)
        self.progress.setValue(done)
        self.progress.setFormat(f"Chargement… {done}/{total}")

    def _on_finished(self, count: int) -> None:
        self.progress.setVisible(False)
        if count == 0:
            self.status_label.setText("Aucune photo trouvée sur l'appareil.")
        else:
            self.status_label.setText(f"{count} photo(s) chargée(s).")
        self._update_actions_state()

    def _on_failed(self, message: str) -> None:
        self.progress.setVisible(False)
        self.status_label.setText(f"Erreur : {message}")

    # -- Recadrer / supprimer une photo -----------------------------------

    def _selected_items(self) -> list[QListWidgetItem]:
        return list(self.gallery.selectedItems())

    def _show_context_menu(self, pos) -> None:
        clicked = self.gallery.itemAt(pos)
        if clicked is None:
            return
        # Clic droit sur une photo non sélectionnée : on la sélectionne seule.
        if clicked not in self._selected_items():
            self.gallery.setCurrentItem(clicked)
        selected = self._selected_items()

        menu = QMenu(self)
        if len(selected) == 1:
            crop_action = menu.addAction("Recadrer…")
            delete_action = menu.addAction("Supprimer")
        else:
            crop_action = None
            delete_action = menu.addAction(f"Supprimer les {len(selected)} photos")
        chosen = menu.exec(self.gallery.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen == crop_action:
            self._open_editor(selected[0])
        elif chosen == delete_action:
            self._delete_selected()

    def _open_editor(self, item: QListWidgetItem) -> None:
        working = Path(item.data(Qt.UserRole))
        editor = PhotoEditor(working, self)
        editor.exec()
        if editor.was_deleted:
            self.gallery.takeItem(self.gallery.row(item))
        elif editor.was_cropped:
            self._refresh_icon(item, working)
        self._update_actions_state()

    def _delete_selected(self) -> None:
        items = self._selected_items()
        if not items:
            return
        count = len(items)
        if count == 1:
            question = f"Supprimer « {Path(items[0].data(Qt.UserRole)).name} » du lot ?"
        else:
            question = f"Supprimer les {count} photos sélectionnées du lot ?"
        confirm = QMessageBox.question(
            self,
            "Supprimer",
            f"{question}\n(Les originaux sur l'appareil ne sont pas touchés.)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        for item in items:
            working = Path(item.data(Qt.UserRole))
            thumb = paths.thumbnail_dir() / f"{working.stem}.jpg"
            operations.delete_photo(working, thumb)
            self.gallery.takeItem(self.gallery.row(item))
        self._update_actions_state()

    def _refresh_icon(self, item: QListWidgetItem, working: Path) -> None:
        """Recharge la miniature après un recadrage (lecture fraîche du fichier)."""
        thumb = paths.thumbnail_dir() / f"{working.stem}.jpg"
        pixmap = QPixmap()
        pixmap.load(str(thumb))
        item.setIcon(QIcon(pixmap))

    # -- État des boutons -------------------------------------------------

    def _update_actions_state(self) -> None:
        loading = self._worker is not None and self._worker.isRunning()
        has_photos = self.gallery.count() > 0
        has_selection = len(self.gallery.selectedItems()) > 0
        self.send_button.setEnabled(has_photos and not loading)
        self.delete_button.setEnabled(has_selection and not loading)
        self.wipe_button.setEnabled(not loading)

    # -- Vider l'appareil -------------------------------------------------

    def _wipe_device(self) -> None:
        mount = device.find_device_mount()
        if mount is None:
            QMessageBox.information(
                self, "Vider l'appareil", "Appareil non détecté. Branchez le WD300-8K."
            )
            return
        photos = device.list_photos(mount)
        if not photos:
            QMessageBox.information(
                self, "Vider l'appareil", "Aucune photo à supprimer sur l'appareil."
            )
            return

        confirm = QMessageBox.warning(
            self,
            "Vider l'appareil",
            f"Supprimer définitivement les {len(photos)} photos de l'appareil ?\n\n"
            "Les originaux sur la carte seront effacés : cette action est "
            "IRRÉVERSIBLE.\n"
            "Pensez à « Envoyer » les photos à conserver avant de vider l'appareil.",
            QMessageBox.Yes | QMessageBox.Cancel,
            QMessageBox.Cancel,
        )
        if confirm != QMessageBox.Yes:
            return

        deleted, failed = operations.delete_device_photos(mount)
        if failed:
            details = "\n".join(f"• {path.name} : {err}" for path, err in failed)
            QMessageBox.warning(
                self,
                "Vider l'appareil",
                f"{deleted} photo(s) supprimée(s). {len(failed)} échec(s) :\n{details}",
            )
        else:
            QMessageBox.information(
                self,
                "Vider l'appareil",
                f"{deleted} photo(s) supprimée(s) de l'appareil.",
            )

    # -- Envoyer sur le Bureau --------------------------------------------

    def _send_all(self) -> None:
        files = [
            Path(self.gallery.item(i).data(Qt.UserRole))
            for i in range(self.gallery.count())
        ]
        if not files:
            return
        dest = paths.desktop_output_dir()
        try:
            exported = operations.export_all(files, dest)
        except OSError as exc:
            QMessageBox.critical(self, "Envoi impossible", str(exc))
            return

        box = QMessageBox(self)
        box.setIcon(QMessageBox.Information)
        box.setWindowTitle("Envoi terminé")
        box.setText(
            f"{len(exported)} photo(s) envoyée(s) dans le dossier "
            f"« {config.DESKTOP_OUTPUT_DIRNAME} » sur le Bureau."
        )
        open_button = box.addButton("Ouvrir le dossier", QMessageBox.AcceptRole)
        box.addButton("Fermer", QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() == open_button:
            operations.open_folder(dest)

    # -- Fermeture propre -------------------------------------------------

    def closeEvent(self, event) -> None:  # noqa: N802 (API Qt)
        # En mode surveillance, fermer la fenêtre la masque seulement : le
        # programme continue de surveiller en arrière-plan (quitter via l'icône
        # système). On ne ferme réellement que sur « Quitter ».
        if self._watch and not self._quitting:
            event.ignore()
            self.hide()
            return
        if self._watch_timer is not None:
            self._watch_timer.stop()
        if self._worker is not None and self._worker.isRunning():
            self._worker.requestInterruption()
            self._worker.wait(2000)
        super().closeEvent(event)
