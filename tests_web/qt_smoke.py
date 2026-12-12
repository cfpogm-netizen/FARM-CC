"""Test de fumée du frontend WebView dans le vrai QtWebEngine (hors écran).

    xvfb-run -a python tests_web/qt_smoke.py [chemin.db] [sortie.png]

Vérifie : import WebEngine, chargement de la page, pont QWebChannel Python<->JS, signal « ready ».
"""
import os, sys, time
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.desktop import launcher
launcher.setup_logging()
ok, why = launcher.preflight()
print("preflight:", ok, why, "|", launcher.describe_environment())
if not ok:
    sys.exit(2)
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)
from backend.core.db import DB
from backend.desktop.host import WebHost
db = DB(sys.argv[1] if len(sys.argv) > 1 else "/tmp/demo.db")
host = WebHost(app, db)
result = {}
host.ready.connect(lambda: result.setdefault("ready", time.time()))
host.failed.connect(lambda r: (result.setdefault("failed", r), app.quit()))
t0 = time.time()
host.start(20000)
out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/qt_shot.png"


def finish():
    host.view.grab().save(out)
    # relit le DOM pour vérifier que la page est vraiment rendue
    host.page.runJavaScript("document.querySelectorAll('.board-grid .tag').length + ' tags, lang=' + document.documentElement.lang",
                            lambda v: (print("DOM:", v), app.quit()))


QTimer.singleShot(8000, finish)
app.exec()
print("ready" if "ready" in result else "NOT READY", "in %.1fs" % (result.get("ready", time.time()) - t0), result.get("failed", ""))
sys.exit(0 if "ready" in result else 1)