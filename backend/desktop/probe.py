"""Sonde WebView exécutée dans un PROCESSUS SÉPARÉ.

Pourquoi : un moteur de rendu qui plante au démarrage (pilote graphique, GPU, OpenGL absent...)
peut terminer brutalement le processus entier (abort natif) sans qu'aucun try/except ne puisse
le rattraper. En le testant dans un sous-processus, l'application principale reste intacte et
peut afficher un message d'erreur.

Code de sortie : 0 = tout fonctionne ; autre = échec (la cause est dans frontend.log / stderr).
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path


def run(timeout_ms: int = 12000) -> int:
    if os.environ.get("GT_FAIL_WEB") == "crash":
        os.abort()                                   # simule un plantage natif du moteur
    if os.environ.get("GT_FAIL_WEB") == "probe":
        return 3
    from . import launcher
    launcher.setup_logging()
    ok, why = launcher.preflight()
    if not ok:
        print(why, file=sys.stderr)
        return 2
    from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSlot
    from PyQt6.QtWebChannel import QWebChannel
    from PyQt6.QtWebEngineCore import QWebEnginePage
    from PyQt6.QtWebEngineWidgets import QWebEngineView
    from PyQt6.QtWidgets import QApplication

    app = QApplication(sys.argv[:1])
    state = {"code": 1}

    class Probe(QObject):
        @pyqtSlot(str, str, result=str)
        def invoke(self, name, args):
            if name == "ping":
                return json.dumps({"ok": True, "data": {"pong": True}})
            if name == "probe_ok":
                state["code"] = 0
                QTimer.singleShot(0, app.quit)
            return json.dumps({"ok": True, "data": None})

    view = QWebEngineView()
    page = QWebEnginePage(view)
    view.setPage(page)
    channel = QWebChannel(page)
    bridge = Probe()
    channel.registerObject("bridge", bridge)
    page.setWebChannel(channel)
    page.loadFinished.connect(lambda ok: None if ok else (print("chargement échoué", file=sys.stderr), app.quit()))
    page.renderProcessTerminated.connect(lambda *_: (print("rendu arrêté", file=sys.stderr), app.quit()))
    page.titleChanged.connect(lambda t: (print(t, file=sys.stderr), app.quit()) if t.startswith("PROBE_FAIL") else None)
    QTimer.singleShot(timeout_ms, app.quit)
    view.resize(320, 200)
    view.load(QUrl.fromLocalFile(str(Path(__file__).resolve().parent.parent.parent / "frontend" / "probe.html")))
    view.show()                                      # certains pilotes n'échouent qu'à l'affichage
    app.exec()
    return state["code"]


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
    sys.exit(run())