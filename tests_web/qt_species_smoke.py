"""Smoke test cible : menu specifique personnalise + vue reglages (hors ecran)."""
import os, sys, time, tempfile
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--no-sandbox --disable-gpu")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.desktop import launcher
launcher.setup_logging()
ok, why = launcher.preflight()
print("preflight:", ok, why)
if not ok:
    sys.exit(2)
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication
app = QApplication(sys.argv)
from backend.core.db import DB
from backend.desktop.host import WebHost

tmp = tempfile.TemporaryDirectory(prefix="af_qt_")
db = DB(os.path.join(tmp.name, "smoke.db"))
host = WebHost(app, db)
errors = []
host.ready.connect(lambda: print("READY"))
host.failed.connect(lambda r: (errors.append(r), app.quit()))
host.start(20000)

STEPS = [
    ("#/species/chicken/settings", "Personnalisation du menu"),
    ("#/species/chicken/tasks", "Tâches de suivi"),
    ("#/species/chicken/production/eggs", "Œufs"),
    ("#/species/chicken/overview", "Vue d’ensemble"),
]
state = {"i": 0, "results": []}


def evaluate(js, cb):
    host.page.runJavaScript(js, cb)


def next_step():
    i = state["i"]
    if i >= len(STEPS):
        print("RESULTS:", state["results"])
        print("ERRORS:", errors)
        host.view.grab().save(os.path.join(tmp.name, "shot.png"))
        app.quit()
        return
    h, needle = STEPS[i]
    evaluate(f"location.hash = '{h}'; 'ok'", lambda _v: QTimer.singleShot(2500, lambda: check(h, needle)))


def check(h, needle):
    evaluate(
        "JSON.stringify({txt: document.body.innerText.slice(0,4000), nav: document.querySelectorAll('#nav [data-nav]').length,"
        " cur: ((document.querySelector('#nav [aria-current]') || {}).innerText || '')})",
        lambda v: record(h, needle, v),
    )


def record(h, needle, v):
    import json
    try:
        data = json.loads(v or "{}")
    except Exception:
        data = {"txt": str(v)}
    txt = data.get("txt", "")
    state["results"].append((h, needle in txt, data.get("nav")))
    print(h, "->", needle in txt, "| nav items:", data.get("nav"), "| actif:", data.get("cur"))
    state["i"] += 1
    next_step()


QTimer.singleShot(3000, next_step)
app.exec()
try:
    db.con.close()
except Exception:
    pass
try:
    tmp.cleanup()
except Exception as exc:  # noqa: BLE001 - verrou Windows sur le fichier DB
    print("cleanup skipped:", exc)
sys.exit(0 if all(r[1] for r in state["results"]) and not errors else 1)