"""Fenêtre principale sans cadre natif, pilotée par la barre de titre HTML.

Le frontend web dessine la barre de titre (identité visuelle de l'interface).
Le comportement Windows reste entièrement natif : ``WM_NCHITTEST`` renvoie
``HTCAPTION`` au-dessus de la bande de titre, sauf sur les zones interactives
déclarées par le JavaScript (boutons, recherche, cloche, avatar). Déplacement,
double-clic agrandir/restaurer, Aero Snap, menu système, redimensionnement par
les bords et animation DWM sont donc gérés par Windows lui-même.

Le reste (bords redimensionnables, ``WM_NCCALCSIZE``, ombre, Alt+F4) est fourni
par ``qframelesswindow.FramelessWindow`` : la classe enveloppe la fenêtre Qt en
lui donnant les styles ``WS_THICKFRAME`` et en traitant ``WM_NCCALCSIZE`` pour
que la zone cliente couvre toute la fenêtre (pas de bordure peinte par Qt).
"""
from __future__ import annotations

import ctypes
import json
import logging
from ctypes import wintypes

import win32con
import win32gui
from PyQt6.QtCore import QEvent, QRect, QTimer, pyqtSignal
from PyQt6.QtWidgets import QVBoxLayout
from qframelesswindow import FramelessWindow

log = logging.getLogger("backend.window")

HTCAPTION = 2


class AppWindow(FramelessWindow):
    """Fenêtre Qt sans cadre dont la barre de titre est dessinée par le WebView."""

    maximizedChanged = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.titleBar.hide()                      # barre Qt remplacée par la barre HTML
        self._band_h = 0.0                        # hauteur logique de la bande (0 = pas encore reçue)
        self._hit_rects: list[tuple[float, float, float, float]] = []
        self._last_max = self.isMaximized()
        self._restore_rect: QRect | None = None
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(0)

    def set_content(self, widget) -> None:
        """Installe le contenu unique de la fenêtre (le QWebEngineView)."""
        self._layout.addWidget(widget)
        # Applique la mise en page tout de suite : le WebView doit déjà occuper la
        # taille réelle de la fenêtre avant le premier rendu (voir aussi le rapport
        # de zones redemandé après ``show()`` dans ``WebHost``).
        self._layout.activate()

    # ------------------------------------------------------------- géométrie JS
    def set_titlebar_regions(self, payload: str) -> None:
        """Reçoit ``{"height": px, "rects": [[x, y, w, h], ...]}`` en pixels CSS."""
        try:
            data = json.loads(payload)
            height = max(0.0, float(data.get("height") or 0.0))
            rects = []
            for item in data.get("rects") or []:
                if len(item) != 4:
                    continue
                x, y, w, h = (float(v) for v in item)
                if w > 0 and h > 0:
                    rects.append((x, y, x + w, y + h))
            self._band_h, self._hit_rects = height, rects
        except (ValueError, TypeError):
            log.warning("Géométrie de barre de titre illisible : %r", payload[:200])

    def _is_titleband(self, x: float, y: float) -> bool:
        """Vrai si le point logique est dans la bande mais hors zone interactive."""
        if y < 0 or y > self._band_h:
            return False
        for x1, y1, x2, y2 in self._hit_rects:
            if x1 <= x <= x2 and y1 <= y <= y2:
                return False
        return True

    # --------------------------------------------------------- comportement natif
    def toggle_maximized(self) -> None:
        """Agrandit/restaure avec les commandes natives de Windows.

        ``QWidget.showNormal()`` recalcule la taille restaurée en ajoutant les
        marges de cadre : à un DPI fractionnaire (125/150 %), la fenêtre
        récupérait quelques pixels de hauteur en trop. ``SW_RESTORE`` utilise la
        position normale mémorisée par Windows (``rcNormalPosition``), donc la
        géométrie d'origine est conservée exactement.
        """
        if self.isMaximized():
            win32gui.ShowWindow(int(self.winId()), win32con.SW_RESTORE)
        else:
            self.showMaximized()

    def nativeEvent(self, event_type, message):
        handled, result = super().nativeEvent(event_type, message)
        if handled:                               # bords, WM_NCCALCSIZE, Alt+F4…
            return handled, result
        try:
            msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
        except (ValueError, TypeError):
            return handled, result
        if msg.message != win32con.WM_NCHITTEST:
            return handled, result
        # lParam = coordonnées écran (physiques), signées sur 16 bits.
        sx = ctypes.c_short(msg.lParam & 0xFFFF).value
        sy = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
        try:
            x, y = win32gui.ScreenToClient(int(msg.hWnd), (sx, sy))
        except Exception:                          # noqa: BLE001
            return handled, result
        dpr = self.devicePixelRatioF() or 1.0
        if self._is_titleband(x / dpr, y / dpr):
            return True, HTCAPTION
        return handled, result

    def _native_normal_rect(self) -> QRect | None:
        """Position normale mémorisée par Windows (``rcNormalPosition``), en px logiques."""
        try:
            placement = win32gui.GetWindowPlacement(int(self.winId()))
            left, top, right, bottom = placement[4]
            if right <= left or bottom <= top:
                return None
            dpr = self.devicePixelRatioF() or 1.0
            return QRect(round(left / dpr), round(top / dpr),
                         round((right - left) / dpr), round((bottom - top) / dpr))
        except Exception:                          # noqa: BLE001
            return None

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() != QEvent.Type.WindowStateChange:
            return
        maximized = bool(self.isMaximized())
        if maximized:
            # Mémorise la géométrie normale : Qt la recalcule avec les marges de
            # cadre et, à un DPI fractionnaire, la fenêtre restaurée grandissait
            # de quelques pixels.
            self._restore_rect = self._native_normal_rect()
        elif not self.isMinimized() and self._restore_rect is not None:
            rect, self._restore_rect = self._restore_rect, None
            if self.geometry() != rect:
                QTimer.singleShot(0, lambda: self._apply_restore_rect(rect))
        if maximized != self._last_max:
            self._last_max = maximized
            self.maximizedChanged.emit(maximized)

    def _apply_restore_rect(self, rect: QRect) -> None:
        if self.isMaximized() or self.isMinimized():
            return
        if self.geometry() != rect:
            self.setGeometry(rect)
