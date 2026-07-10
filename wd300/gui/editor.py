"""Fenêtre d'édition d'une photo : recadrer ou supprimer.

Ouverte en double-cliquant une photo (ou via le clic droit). L'utilisateur
trace un rectangle à la souris pour définir la zone à conserver, puis
« Recadrer ». Le recadrage s'applique en pleine résolution sur la copie de
travail. « Supprimer » retire la photo du lot en cours.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import operations, paths
from ..thumbnails import generate_thumbnail


def pil_to_qpixmap(img: Image.Image) -> QPixmap:
    """Convertit une image Pillow en QPixmap (via un tampon RGBA)."""
    rgba = img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format_RGBA8888)
    # .copy() détache l'image du tampon Python, qui peut alors être libéré.
    return QPixmap.fromImage(qimg.copy())


class CropView(QWidget):
    """Affiche l'aperçu d'une photo et laisse tracer un rectangle de recadrage.

    La sélection est mémorisée en coordonnées de l'aperçu, ce qui la rend
    insensible au redimensionnement de la fenêtre.
    """

    selection_changed = Signal(bool)  # True si une sélection valable existe

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pixmap = QPixmap()
        self._full_w = 1
        self._full_h = 1
        self._sel: QRectF | None = None
        self._start: QPointF | None = None
        self._dragging = False
        self.setMinimumSize(480, 360)
        self.setCursor(Qt.CrossCursor)

    def set_image(self, preview: Image.Image, full_size: tuple[int, int]) -> None:
        self._pixmap = pil_to_qpixmap(preview)
        self._full_w, self._full_h = full_size
        self._sel = None
        self.selection_changed.emit(False)
        self.update()

    # -- Géométrie d'affichage -------------------------------------------

    def _geometry(self) -> tuple[float, float, float, float, float]:
        """(échelle, décalage_x, décalage_y, largeur_affichée, hauteur_affichée)."""
        pw, ph = self._pixmap.width(), self._pixmap.height()
        if pw == 0 or ph == 0:
            return 1.0, 0.0, 0.0, 0.0, 0.0
        scale = min(self.width() / pw, self.height() / ph, 1.0)
        disp_w, disp_h = pw * scale, ph * scale
        off_x = (self.width() - disp_w) / 2
        off_y = (self.height() - disp_h) / 2
        return scale, off_x, off_y, disp_w, disp_h

    def _to_preview(self, point: QPointF) -> QPointF:
        scale, off_x, off_y, _, _ = self._geometry()
        pw, ph = self._pixmap.width(), self._pixmap.height()
        x = min(max((point.x() - off_x) / scale, 0), pw)
        y = min(max((point.y() - off_y) / scale, 0), ph)
        return QPointF(x, y)

    # -- Souris -----------------------------------------------------------

    def mousePressEvent(self, event) -> None:  # noqa: N802 (API Qt)
        if event.button() == Qt.LeftButton and not self._pixmap.isNull():
            self._dragging = True
            self._start = self._to_preview(event.position())
            self._sel = QRectF(self._start, self._start)
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._dragging and self._start is not None:
            rect = QRectF(self._start, self._to_preview(event.position())).normalized()
            self._sel = rect
            self.selection_changed.emit(rect.width() > 3 and rect.height() > 3)
            self.update()

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            rect = QRectF(self._start, self._to_preview(event.position())).normalized()
            if rect.width() > 3 and rect.height() > 3:
                self._sel = rect
            else:
                self._sel = None
            self.selection_changed.emit(self._sel is not None)
            self.update()

    # -- Dessin -----------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#2b2b2e"))
        if self._pixmap.isNull():
            painter.end()
            return

        scale, off_x, off_y, disp_w, disp_h = self._geometry()
        target = QRectF(off_x, off_y, disp_w, disp_h)
        painter.drawPixmap(target, self._pixmap, QRectF(self._pixmap.rect()))

        if self._sel is not None:
            sel = QRectF(
                off_x + self._sel.x() * scale,
                off_y + self._sel.y() * scale,
                self._sel.width() * scale,
                self._sel.height() * scale,
            )
            # Assombrit tout ce qui est hors de la sélection.
            shade = QColor(0, 0, 0, 110)
            painter.fillRect(QRectF(target.left(), target.top(), target.width(), sel.top() - target.top()), shade)
            painter.fillRect(QRectF(target.left(), sel.bottom(), target.width(), target.bottom() - sel.bottom()), shade)
            painter.fillRect(QRectF(target.left(), sel.top(), sel.left() - target.left(), sel.height()), shade)
            painter.fillRect(QRectF(sel.right(), sel.top(), target.right() - sel.right(), sel.height()), shade)
            pen = QPen(QColor("#ffffff"))
            pen.setWidth(2)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(sel)
        painter.end()

    # -- Résultat ---------------------------------------------------------

    def crop_box(self) -> tuple[int, int, int, int] | None:
        """Rectangle de recadrage en pixels de l'image réelle, ou None."""
        if self._sel is None:
            return None
        pw, ph = self._pixmap.width(), self._pixmap.height()
        fx, fy = self._full_w / pw, self._full_h / ph
        left = int(round(self._sel.left() * fx))
        top = int(round(self._sel.top() * fy))
        right = int(round(self._sel.right() * fx))
        bottom = int(round(self._sel.bottom() * fy))
        left = max(0, min(self._full_w - 1, left))
        top = max(0, min(self._full_h - 1, top))
        right = max(left + 1, min(self._full_w, right))
        bottom = max(top + 1, min(self._full_h, bottom))
        return (left, top, right, bottom)


class PhotoEditor(QDialog):
    """Fenêtre d'édition d'une photo (recadrer / supprimer)."""

    def __init__(self, working_path: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.working_path = Path(working_path)
        self.was_cropped = False
        self.was_deleted = False

        self.setWindowTitle(self.working_path.name)
        self.resize(900, 720)
        self._build_ui()
        self._reload_preview()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        hint = QLabel("Tracez un rectangle sur la photo pour définir la zone à garder, puis « Recadrer ».")
        hint.setStyleSheet("color: #555; font-size: 13px;")
        layout.addWidget(hint)

        self.view = CropView()
        self.view.selection_changed.connect(self._on_selection_changed)
        layout.addWidget(self.view, stretch=1)

        buttons = QHBoxLayout()
        self.delete_button = QPushButton("Supprimer la photo")
        self.delete_button.setStyleSheet("color: #b00020;")
        self.delete_button.clicked.connect(self._delete)
        self.crop_button = QPushButton("Recadrer")
        self.crop_button.setEnabled(False)
        self.crop_button.clicked.connect(self._crop)
        self.close_button = QPushButton("Fermer")
        self.close_button.clicked.connect(self.accept)

        buttons.addWidget(self.delete_button)
        buttons.addStretch(1)
        buttons.addWidget(self.crop_button)
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    def _reload_preview(self) -> None:
        self.setCursor(Qt.WaitCursor)
        try:
            preview, full_size = operations.load_preview(self.working_path)
            self.view.set_image(preview, full_size)
        finally:
            self.unsetCursor()

    def _on_selection_changed(self, has_selection: bool) -> None:
        self.crop_button.setEnabled(has_selection)

    def _crop(self) -> None:
        box = self.view.crop_box()
        if box is None:
            return
        operations.crop_image(self.working_path, box)
        # Régénère la miniature à partir de l'image recadrée.
        thumb = paths.thumbnail_dir() / f"{self.working_path.stem}.jpg"
        thumb.unlink(missing_ok=True)
        generate_thumbnail(self.working_path, paths.thumbnail_dir())
        self.was_cropped = True
        # Referme l'éditeur : on revient directement à la galerie.
        self.accept()

    def _delete(self) -> None:
        confirm = QMessageBox.question(
            self,
            "Supprimer la photo",
            f"Supprimer « {self.working_path.name} » du lot ?\n"
            "(L'original sur l'appareil n'est pas touché.)",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return
        thumb = paths.thumbnail_dir() / f"{self.working_path.stem}.jpg"
        operations.delete_photo(self.working_path, thumb)
        self.was_deleted = True
        self.accept()
