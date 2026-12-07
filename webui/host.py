"""Fenêtre Qt hébergeant le frontend web (QtWebEngine + QWebChannel).

Le moteur reste dans le même processus que l'application : un seul interpréteur,
une seule boucle Qt, aucune dépendance supplémentaire hormis ``PyQt6-WebEngine``.
Le JavaScript n'a accès qu'à un objet ``bridge`` exposant UN slot, ``invoke``,
qui route vers la liste blanche de ``FarmApi``.
"""
from __future__ import annotations

from concurrent.futures import Future
import json
import logging
import os
from pathlib import Path

from PyQt6.QtCore import QMarginsF, QObject, QThread, Qt, QTimer, QUrl, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QIcon, QPageLayout, QPageSize
from PyQt6.QtPrintSupport import QPrintDialog, QPrinter
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QFileDialog, QSystemTrayIcon

from .api import FarmApi
from .mobile_server import MobileBridgeManager
from .window import AppWindow

log = logging.getLogger("webui.host")
STATIC = Path(__file__).resolve().parent / "static"
ICON = Path(__file__).resolve().parent.parent / "icon" / "Icon.png"


class Bridge(QObject):
    """Unique point d'entrée JS -> Python.

    ``invoke`` route vers la liste blanche métier de ``FarmApi``. Les quelques
    slots suivants ne concernent que la fenêtre (barre de titre HTML) : aucune
    logique métier, uniquement du comportement natif Windows.
    """

    stateChanged = pyqtSignal(str)

    def __init__(self, api: FarmApi, parent=None, host=None):
        super().__init__(parent)
        self._api = api
        self._host = host
        self._window: AppWindow | None = None

    def attach_window(self, window: AppWindow) -> None:
        self._window = window
        window.maximizedChanged.connect(
            lambda maximized: self.stateChanged.emit(json.dumps({"maximized": bool(maximized)})))

    @pyqtSlot(str, str, result=str)
    def invoke(self, name: str, args_json: str) -> str:
        return self._api.call_json(name, args_json)

    # --------------------------------------------------- barre de titre / fenêtre
    @pyqtSlot(str, result=str)
    def titlebar_regions(self, payload: str) -> str:
        """Zones de la barre HTML : bande déplaçable + rectangles interactifs (px CSS)."""
        if self._window is not None:
            self._window.set_titlebar_regions(payload)
        return "{}"

    @pyqtSlot(result=str)
    def window_state(self) -> str:
        return json.dumps({"maximized": bool(self._window and self._window.isMaximized())})

    @pyqtSlot(result=str)
    def window_minimize(self) -> str:
        if self._window is not None:
            self._window.showMinimized()
        return "{}"

    @pyqtSlot(result=str)
    def window_toggle_max(self) -> str:
        if self._window is not None:
            self._window.toggle_maximized()
        return "{}"

    @pyqtSlot(result=str)
    def window_close(self) -> str:
        if self._window is not None:
            self._window.close()
        return "{}"

    @pyqtSlot(str, result=str)
    def print_page(self, options_json: str) -> str:
        """Lance l'impression directe de la vue WebEngine (Chromium) selon le format demandé."""
        if self._host is not None:
            self._host.print_current_page(options_json)
        return "{}"

    @pyqtSlot(str, result=str)
    def print_page_pdf(self, options_json: str) -> str:
        """Exporte la vue WebEngine en PDF vectoriel avec format, orientation et marges exactes."""
        if self._host is not None:
            return json.dumps(self._host.print_current_pdf(options_json))
        return json.dumps({"cancelled": True})


class GuardedPage(QWebEnginePage):
    """Bloque toute navigation hors du dossier statique et remonte les erreurs JS."""

    def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
        if url.isLocalFile() and Path(url.toLocalFile()).resolve().is_relative_to(STATIC.resolve()):
            return True
        if url.scheme() in ("about", "qrc", "blob", "data"):
            return True
        log.warning("Navigation bloquée : %s", url.toString())
        return False

    def javaScriptConsoleMessage(self, level, message, line, source):
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            log.error("JS %s:%s %s", Path(source).name, line, message)
        elif os.environ.get("GT_DEBUG"):
            log.info("JS %s", message)


class _MainThreadDispatcher(QObject):
    """Exécute les appels du serveur HTTP compagnon sur le thread principal Qt."""

    _invoke = pyqtSignal(object, object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._invoke.connect(self._run, Qt.ConnectionType.QueuedConnection)

    def _run(self, fn, fut: Future) -> None:
        if fut.set_running_or_notify_cancel():
            try:
                fut.set_result(fn())
            except Exception as exc:                      # noqa: BLE001
                fut.set_exception(exc)

    def call(self, fn):
        if QThread.currentThread() == self.thread():
            return fn()
        fut: Future = Future()
        self._invoke.emit(fn, fut)
        return fut.result(timeout=15.0)


class WebHost(QObject):
    ready = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, qt_app: QApplication, db):
        super().__init__()
        self.qt_app, self.db = qt_app, db
        self._done = False
        self._is_ready = False
        self._tray = None
        self._mobile_dispatcher = _MainThreadDispatcher(self)
        self.mobile_bridge: MobileBridgeManager | None = None
        hooks = {"ready": lambda: QTimer.singleShot(0, self._on_ready),
                 "backup": self._manual_backup,
                 "print_html": self._print_html,
                 "save_file": self._save_file,
                 "pick_folder": self._pick_folder,
                 "notify": self._notify,
                 "settings_changed": self._on_settings_changed,
                 "mobile_bridge_status": lambda: self.mobile_bridge.status() if self.mobile_bridge else {},
                 "mobile_bridge_sync": lambda: self.mobile_bridge.sync_from_settings() if self.mobile_bridge else {}}
        self.api = FarmApi(db, hooks, frontend="web")
        self.mobile_bridge = MobileBridgeManager(db, self.api, dispatch=self._mobile_dispatcher.call)
        self.mobile_bridge.sync_from_settings()
        qt_app.aboutToQuit.connect(self.mobile_bridge.stop)
        self.bridge = Bridge(self.api, self, host=self)
        self._active_printer = None
        self._pending_pdf_path = None

        self.window = AppWindow()
        self.bridge.attach_window(self.window)
        self.window.setWindowTitle("Animals farm")
        if ICON.exists():
            self.window.setWindowIcon(QIcon(str(ICON)))
        self.window.setMinimumSize(1060, 680)
        self._fit_window()
        self.view = QWebEngineView(self.window)
        self.page = GuardedPage(self.view)
        # Dev: Qt caches file:// resources across relaunches, serving stale JS.
        # Disable the persistent HTTP cache so edits to static/*.js load immediately.
        try:
            profile = QWebEngineProfile.defaultProfile()
            profile.setHttpCacheType(QWebEngineProfile.HttpCacheType.MemoryHttpCache)
            profile.clearHttpCache()
        except Exception:                                # noqa: BLE001
            log.exception("Cache disable failed")
        self.page.setBackgroundColor(QColor("#14281f"))
        self.view.setPage(self.page)
        self.view.setContextMenuPolicy(
            Qt.ContextMenuPolicy.NoContextMenu if not os.environ.get("GT_DEBUG")
            else Qt.ContextMenuPolicy.DefaultContextMenu)
        settings = self.page.settings()
        settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.PluginsEnabled, False)
        settings.setAttribute(QWebEngineSettings.WebAttribute.ScrollAnimatorEnabled, True)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject("bridge", self.bridge)
        self.page.setWebChannel(self.channel)
        self.window.set_content(self.view)

        self.page.loadFinished.connect(self._on_load_finished)
        self.page.featurePermissionRequested.connect(self._on_feature_permission)
        self.page.printRequested.connect(self._on_print_requested)
        self.page.renderProcessTerminated.connect(self._on_render_terminated)
        self._timeout = QTimer(self)
        self._timeout.setSingleShot(True)
        self._timeout.timeout.connect(lambda: self._fail("délai de démarrage dépassé (le pont JS n'a pas répondu)"))

    # ------------------------------------------------------------ lifecycle
    def _fit_window(self) -> None:
        """Taille par défaut adaptée à l'écran, puis fenêtre centrée."""
        screen = self.qt_app.primaryScreen()
        if screen is None:
            self.window.resize(1440, 900)
            return
        area = screen.availableGeometry()
        width = min(1440, max(1060, area.width() - 80))
        height = min(900, max(680, area.height() - 80))
        self.window.resize(width, height)
        frame = self.window.frameGeometry()
        frame.moveCenter(area.center())
        if frame.left() < area.left():
            frame.moveLeft(area.left())
        if frame.top() < area.top():
            frame.moveTop(area.top())
        if frame.right() > area.right():
            frame.moveRight(area.right())
        if frame.bottom() > area.bottom():
            frame.moveBottom(area.bottom())
        self.window.move(frame.topLeft())

    def start(self, timeout_ms: int) -> None:
        url = QUrl.fromLocalFile(str(STATIC / "index.html"))
        url.setQuery("host=qt")
        self._timeout.start(timeout_ms)
        self.view.load(url)

    def _on_load_finished(self, ok: bool) -> None:
        if not ok:
            self._fail("la page web n'a pas pu être chargée")

    def _on_feature_permission(self, origin: QUrl, feature) -> None:
        if origin.isLocalFile() and feature == QWebEnginePage.Feature.MediaVideoCapture:
            self.page.setFeaturePermission(
                origin, feature, QWebEnginePage.PermissionPolicy.PermissionGrantedByUser)
        else:
            self.page.setFeaturePermission(
                origin, feature, QWebEnginePage.PermissionPolicy.PermissionDeniedByUser)

    def _on_ready(self) -> None:
        if self._is_ready or self._done:
            return
        self._is_ready = True
        self._timeout.stop()
        log.info("Frontend web prêt")
        self.window.show()
        self.window.raise_()
        self.window.activateWindow()
        # La page a été rendue avant l'affichage dans un viewport par défaut : on
        # redemande la carte des zones cliquables une fois la taille réelle connue.
        self.page.runJavaScript("window.GT && GT.reportTitlebar && GT.reportTitlebar();")
        self.ready.emit()

    def _on_render_terminated(self, status, code) -> None:
        self._fail(f"le moteur de rendu s'est arrêté (statut {getattr(status, 'value', status)}, code {code})")

    def _fail(self, reason: str) -> None:
        if self._done:
            return
        self._done = True
        self._timeout.stop()
        log.error("Échec du frontend web : %s", reason)
        try:
            self.window.hide()
            self.view.setPage(None)
            self.page.deleteLater()
            self.window.deleteLater()
        except RuntimeError:
            pass
        self.failed.emit(reason)

    # --------------------------------------------------------------- actions
    def _manual_backup(self) -> str:
        from datetime import datetime
        default_dir = self.db.path.parent / "backups"
        default_dir.mkdir(parents=True, exist_ok=True)
        default_dest = default_dir / f"animals_farm_manuel_{datetime.now():%Y%m%d_%H%M%S}.db"
        target, _ = QFileDialog.getSaveFileName(
            self.window,
            "Enregistrer la sauvegarde",
            str(default_dest),
            "Base SQLite (*.db);;Tous les fichiers (*.*)",
        )
        if not target:
            return ""
        dest = Path(target)
        if not dest.suffix:
            dest = dest.with_suffix(".db")
        self.db.backup(dest)
        return str(dest)

    def _on_settings_changed(self) -> None:
        if self.mobile_bridge is not None:
            self.mobile_bridge.sync_from_settings()

    # ------------------------------------------------------ fichiers & notifications
    @staticmethod
    def _parse_page_layout(options_json: str) -> QPageLayout:
        try:
            opts = json.loads(options_json or "{}")
        except (ValueError, TypeError):
            opts = {}
        paper_map = {
            "A4": QPageSize.PageSizeId.A4,
            "A5": QPageSize.PageSizeId.A5,
            "Letter": QPageSize.PageSizeId.Letter,
            "Legal": QPageSize.PageSizeId.Legal,
        }
        size_id = paper_map.get(str(opts.get("paper") or "A4"), QPageSize.PageSizeId.A4)
        orient = (QPageLayout.Orientation.Landscape if opts.get("landscape")
                  else QPageLayout.Orientation.Portrait)
        margin = max(2.0, min(30.0, float(opts.get("marginMm") or 6.0)))
        return QPageLayout(
            QPageSize(size_id),
            orient,
            QMarginsF(margin, margin, margin, margin),
            QPageLayout.Unit.Millimeter,
        )

    def _on_print_requested(self) -> None:
        self.print_current_page("{}")

    def print_current_page(self, options_json: str = "{}") -> None:
        layout = self._parse_page_layout(options_json)

        def show():
            printer = QPrinter(QPrinter.PrinterMode.HighResolution)
            printer.setPageLayout(layout)
            dlg = QPrintDialog(printer, self.window)
            if dlg.exec() != QPrintDialog.DialogCode.Accepted:
                return
            self._active_printer = printer
            self.page.print(printer, lambda _ok: setattr(self, "_active_printer", None))

        QTimer.singleShot(0, show)

    def print_current_pdf(self, options_json: str = "{}") -> dict:
        try:
            opts = json.loads(options_json or "{}")
        except (ValueError, TypeError):
            opts = {}
        name = str(opts.get("filename") or "document.pdf")
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        target, _ = QFileDialog.getSaveFileName(self.window, "Enregistrer en PDF", name, "PDF (*.pdf)")
        if not target:
            return {"cancelled": True}
        layout = self._parse_page_layout(options_json)
        self._pending_pdf_path = target
        QTimer.singleShot(40, lambda: self.page.printToPdf(target, layout))
        return {"path": target}

    def _print_html(self, html_text: str, landscape: bool = False) -> None:
        """Aperçu impression Qt, différé pour laisser la réponse JSON repartir vers JS."""
        from .printing import print_html
        text, wide = str(html_text or ""), bool(landscape)

        def show():
            try:
                print_html(self.window, text, wide)
            except Exception:                              # noqa: BLE001
                log.exception("Impression impossible")
        QTimer.singleShot(0, show)

    def _save_file(self, name: str, data_base64: str) -> str:
        import base64

        target, _ = QFileDialog.getSaveFileName(self.window, "Enregistrer le fichier", name)
        if not target:
            raise ValueError("Enregistrement annulé.")
        try:
            payload = base64.b64decode(str(data_base64 or ""), validate=True)
        except Exception:                                  # noqa: BLE001
            raise ValueError("Fichier illisible.") from None
        Path(target).write_bytes(payload)
        return target

    def _pick_folder(self, start: str = "") -> str:
        folder = QFileDialog.getExistingDirectory(self.window, "Choisir un dossier", str(start or ""))
        if not folder:
            raise ValueError("Aucun dossier choisi.")
        return folder

    def _notify(self, messages) -> None:
        """Notification de test : zone de notification Windows, sans bloquer l'interface."""
        try:
            if self._tray is None:
                self._tray = QSystemTrayIcon(QIcon(str(ICON)) if ICON.exists() else QIcon(), self)
                self._tray.show()
            for item in messages or []:
                title = str(item.get("title") or "Animals farm")
                body = str(item.get("message") or "")
                self._tray.showMessage(title, body, QSystemTrayIcon.MessageIcon.Information, 6000)
        except Exception:                                  # noqa: BLE001
            log.exception("Notification indisponible")
