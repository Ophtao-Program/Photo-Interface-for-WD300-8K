"""Interface graphique (Qt/PySide6) de l'application WD300-8K."""

import sys

from PySide6.QtWidgets import QApplication

from .main_window import MainWindow


def run(watch: bool = False, on_ready=None) -> int:
    """Lance l'application graphique.

    watch : si True, active le mode surveillance (démarrage automatique dès
    que l'appareil est branché).
    on_ready : appelé avec la fenêtre juste avant la boucle d'événements. Sert
    à l'ouvrier Ophtao-App (lancer_wd300.py), qui a besoin de la fenêtre pour
    lui relayer l'ordre « ouvrir » reçu sur stdin.
    """
    app = QApplication(sys.argv)
    app.setApplicationName("WD300-8K")
    window = MainWindow(watch=watch)
    if watch:
        # Mode surveillance : la fenêtre reste masquée jusqu'à la détection de
        # l'appareil. On empêche l'application de quitter tant qu'aucune fenêtre
        # n'est visible (elle tourne en arrière-plan via l'icône système).
        app.setQuitOnLastWindowClosed(False)
    else:
        window.show()
    if on_ready is not None:
        on_ready(window)
    return app.exec()
