"""Animals farm — application de bureau WebView (PyQt6 + QtWebEngine + SQLite).

Une seule interface : le frontend HTML/CSS/JS hébergé dans QtWebEngine
(``backend/``). Si le moteur WebView est absent ou refuse de démarrer,
l'application affiche un message d'erreur avec un bouton « Quitter
l'application » : il n'y a plus d'interface de secours.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


MIN_SUPPORTED_PYTHON = (3, 11)
MAX_SUPPORTED_PYTHON = (3, 14)


def _is_supported_python(path: Path) -> bool:
    """Retourne vrai uniquement pour une version compatible avec les roues Qt."""
    try:
        if path.resolve() == Path(sys.executable).resolve():
            version = sys.version_info[:2]
        else:
            result = subprocess.run(
                [str(path), "-c", "import sys; print('.'.join(map(str, sys.version_info[:2])))"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            if result.returncode != 0:
                return False
            version = tuple(int(part) for part in result.stdout.strip().split("."))
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return MIN_SUPPORTED_PYTHON <= version <= MAX_SUPPORTED_PYTHON


def _ensure_project_interpreter() -> None:
    """Relance l'application avec le Python du venv du projet.

    Le Python global de la machine peut être une version incompatible avec les
    roues binaires installées (PyQt6/Qt6, scipy...), ce qui faisait planter le
    processus au démarrage sans afficher d'erreur. Dans ce cas on se relance avec
    l'interpréteur du venv du projet avant d'importer PyQt.
    """
    if os.environ.get("GESTION_TROUPEAU_REEXEC") == "1" or getattr(sys, "frozen", False):
        return
    module_file = globals().get("__file__")
    if not module_file:
        return
    script = Path(module_file).resolve()
    try:
        entry = Path(sys.argv[0]).resolve() if sys.argv and sys.argv[0] else None
    except OSError:
        entry = None
    if entry != script:                    # app.py importé par un autre script : ne rien relancer
        return
    root = script.parent
    candidates = (
        root / ".venv" / "Scripts" / "python.exe",
        root / "venv" / "Scripts" / "python.exe",
        root / ".venv" / "bin" / "python",
        root / "venv" / "bin" / "python",
    )
    target = next((path for path in candidates if path.exists() and _is_supported_python(path)), None)
    if target is None:
        if sys.version_info[:2] > MAX_SUPPORTED_PYTHON:
            if sys.stderr is not None:
                print(
                    "Python 3.15 n'est pas compatible avec les roues Qt6 de cette application. "
                    "Créez le venv avec Python 3.12 : py -3.12 -m venv .venv",
                    file=sys.stderr,
                    flush=True,
                )
            sys.exit(1)
        return
    try:
        if Path(sys.executable).resolve() == target.resolve():
            return
    except OSError:
        return
    env = dict(os.environ, GESTION_TROUPEAU_REEXEC="1")
    if sys.stderr is not None:
        print(f"Environnement Python incompatible ({sys.version.split()[0]}), relance avec {target}...",
              file=sys.stderr, flush=True)
    try:
        import subprocess
        result = subprocess.run([str(target), str(script), *sys.argv[1:]], env=env)
    except KeyboardInterrupt:
        sys.exit(130)
    except OSError as error:
        if sys.stderr is not None:
            print(f"Impossible de relancer avec le venv ({error}); démarrage avec le Python courant.",
                  file=sys.stderr, flush=True)
        return
    sys.exit(result.returncode)


_ensure_project_interpreter()

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QApplication, QLabel, QProgressBar, QPushButton,
                             QMessageBox, QVBoxLayout, QWidget)

ICON_PATH = Path(__file__).resolve().parent / "icon" / "Icon.png"
ERROR_TITLE = "L'application n'a pas pu démarrer."
ERROR_DETAIL = "Veuillez installer QtWebEngine (PyQt6-WebEngine) pour utiliser l'application."

# Statuts de l'écran de chargement (l'interface complète est déjà traduite côté JS).
STATUS = {
    "Préparation de la base de données": "تجهيز قاعدة البيانات",
    "Chargement des pages": "جارٍ تحميل الصفحات",
}


def app_icon() -> QIcon:
    return QIcon(str(ICON_PATH)) if ICON_PATH.exists() else QIcon()


def _status_text(text: str, language: str) -> str:
    return STATUS.get(text, text) if language == "ar" else text


class LoadingScreen(QWidget):
    """Écran de démarrage ; affiche aussi l'erreur « WebView absent »."""

    def __init__(self):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(520, 330)
        self.setWindowIcon(app_icon())
        self.setStyleSheet("background:#f7fbf5;border:1px solid #d5e6cf;border-radius:16px;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(10)

        self.logo = QLabel(self)
        self.logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        image = QPixmap(str(ICON_PATH))
        if not image.isNull():
            self.logo.setPixmap(image.scaled(96, 96, Qt.AspectRatioMode.KeepAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation))
        layout.addWidget(self.logo)

        self.title = QLabel("Animals farm", self)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("border:0;font-size:19px;font-weight:600;color:#285b36")
        layout.addWidget(self.title)

        self.status = QLabel("Préparation de la base de données", self)
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setStyleSheet("border:0;color:#52624e")
        layout.addWidget(self.status)

        self.detail = QLabel("", self)
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        self.detail.setStyleSheet("border:0;color:#6d7e73;font-size:12px")
        self.detail.hide()
        layout.addWidget(self.detail)

        self.progress = QProgressBar(self)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(12)
        self.progress.setStyleSheet(
            "QProgressBar{border:0;background:#e4ecdf;border-radius:6px}"
            "QProgressBar::chunk{background:#8DC152;border-radius:6px}")
        layout.addWidget(self.progress)

        self.close_btn = QPushButton("Quitter l'application", self)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setStyleSheet(
            "QPushButton{border:1.5px solid #b3261e;background:#b3261e;color:#fff;border-radius:6px;"
            "padding:8px 18px;font-weight:600}"
            "QPushButton:hover{background:#9c1f18}")
        self.close_btn.clicked.connect(QApplication.instance().quit)
        self.close_btn.hide()
        layout.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        self._dots = 0
        self.language = "fr"
        self._timer = QTimer(self)
        self._timer.timeout.connect(self.animate)
        self._timer.start(350)
        self._center()

    def _center(self):
        screen = QApplication.primaryScreen()
        if screen:
            self.move(screen.availableGeometry().center() - self.rect().center())

    def animate(self):
        self._dots = (self._dots + 1) % 4
        title = "مزرعة الحيوانات" if self.language == "ar" else "Animals farm"
        self.title.setText(title + "." * self._dots)

    def set_progress(self, value: int, status: str):
        self.progress.setValue(value)
        self.status.setText(_status_text(status, self.language))
        QApplication.processEvents()

    def set_language(self, language: str):
        self.language = language
        self.setLayoutDirection(Qt.LayoutDirection.RightToLeft if language == "ar"
                                else Qt.LayoutDirection.LeftToRight)
        self.animate()

    def show_error(self, detail: str = ""):
        """Remplace l'écran de chargement par le message d'erreur + bouton de fermeture."""
        self._timer.stop()
        self.progress.hide()
        self.title.setText("Animals farm")
        self.status.setText(ERROR_TITLE)
        self.status.setStyleSheet("border:0;color:#b3261e;font-size:16px;font-weight:600")
        self.detail.setText(detail or ERROR_DETAIL)
        self.detail.show()
        self.close_btn.show()
        self.raise_()


def main():
    if "--backend-probe" in sys.argv:                  # sonde WebView exécutée par le lanceur (sous-processus)
        from backend.desktop.probe import run as _probe
        sys.exit(_probe())
    from backend.desktop import launcher
    launcher.setup_logging()

    web_ok, why = launcher.preflight()               # avant QApplication (exigence QtWebEngine)
    launcher.log.info("Démarrage : webview=%s (%s)", web_ok, why)

    # Qt 6 active toujours le scaling HiDPI et les pixmaps HiDPI.
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    qt_app = QApplication(sys.argv)

    splash = LoadingScreen()
    splash.set_progress(2, "Préparation de la base de données")
    splash.show()
    qt_app.processEvents()

    def fail(reason: str = ""):
        launcher.log.error("Démarrage impossible : %s", reason)
        detail = reason or ERROR_DETAIL
        if splash.isVisible():
            splash.show_error(detail)
        else:
            QMessageBox.critical(None, "Animals farm",
                                 f"{ERROR_TITLE}\n\n{detail}", QMessageBox.StandardButton.Ok)

    if web_ok:
        splash.set_progress(4, "Chargement des pages")
        web_ok, why = launcher.verify_runtime(qt_app.processEvents)   # sonde en sous-processus
        launcher.log.info("Vérification WebView : %s (%s)", web_ok, why)
    if web_ok:
        from backend.core.db import DB
        qt_app.setQuitOnLastWindowClosed(False)
        launcher.start_web(qt_app, splash, db_factory=DB, on_error=fail)
    else:
        fail(why)
    sys.exit(qt_app.exec())


if __name__ == "__main__":
    main()