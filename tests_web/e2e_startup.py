"""Test de bout en bout du démarrage : lance app.main() dans des conditions variées et vérifie
que l'interface web démarre, ou que le message d'erreur « WebView absent » s'affiche.

    python tests_web/e2e_startup.py        (Windows)
    xvfb-run -a python tests_web/e2e_startup.py   (Linux)

Chaque scénario s'exécute dans un sous-processus isolé avec sa propre base et son propre dossier GT_HOME.
Le rapport est interrogé toutes les 400 ms jusqu'à ce que la fenêtre web ou l'écran d'erreur apparaisse
(le démarrage à froid du moteur peut prendre plusieurs secondes).
"""
import json, os, shutil, subprocess, sys, tempfile
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

CHILD = r'''
import os, sys, json, time
sys.path.insert(0, %(root)r); os.chdir(%(root)r)
os.environ["GESTION_TROUPEAU_REEXEC"] = "1"
import app
from PyQt6.QtCore import QTimer
orig = app.QApplication.exec
def exec_():
    self = app.QApplication.instance()
    deadline = time.time() + float(os.environ.get("WAIT", "20"))
    def report():
        host = getattr(self, "_web_host", None)
        web = False
        if host is not None:
            try:
                web = bool(host.window.isVisible())
            except Exception:
                web = False
        splash = None
        for w in self.topLevelWidgets():
            if w.metaObject().className() == "LoadingScreen" and w.isVisible():
                splash = w
                break
        error = bool(splash and splash.close_btn.isVisible())
        if web or error or time.time() > deadline:
            out = {"web": web, "error": error,
                   "errorText": splash.status.text() if error else ""}
            print("RESULT " + json.dumps(out, ensure_ascii=False)); sys.stdout.flush(); self.quit()
        else:
            QTimer.singleShot(400, report)
    QTimer.singleShot(1200, report)
    return orig()
app.QApplication.exec = staticmethod(exec_)
sys.argv = ["app.py"] + %(args)r
app.main()
'''

SCENARIOS = [
    ("démarrage normal",                  [],                       {}, 20),
    ("WebView forcé",                     ["--webview"],            {}, 20),
    ("import QtWebEngine impossible",     [],                       {"GT_FAIL_WEB": "import"}, 20),
    ("sonde en échec",                    [],                       {"GT_FAIL_WEB": "probe"}, 20),
    ("plantage natif du moteur (abort)",  [],                       {"GT_FAIL_WEB": "crash"}, 20),
    ("pont JS muet (délai dépassé)",      [],                       {"GT_FAIL_WEB": "bridge", "GT_WEB_TIMEOUT_MS": "4000"}, 20),
    ("démarrage WebView précédent planté (sentinelle)", [],           {}, 20),
]
EXPECT = ["web", "web", "error", "error", "error", "error", "error"]

DEMO = r"C:\Users\OPTIPL~1\AppData\Local\Temp\gt_demo_web.db"


def run(name, args, env, expect, wait, preload=None):
    home = tempfile.mkdtemp(prefix="gt_e2e_")
    db = os.path.join(home, "troupeau.db")
    if os.path.exists(DEMO):
        shutil.copy(DEMO, db)
    e = dict(os.environ, GT_HOME=home, GESTION_TROUPEAU_DB=db, HOME=home, WAIT=str(wait),
             QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --disable-gpu")
    e.update(env)
    if preload:
        preload(home)
    p = subprocess.run([sys.executable, "-c", CHILD % {"root": ROOT, "args": args}],
                       env=e, capture_output=True, text=True, timeout=180)
    res = next((json.loads(l[7:]) for l in p.stdout.splitlines() if l.startswith("RESULT ")), None)
    got = "none"
    if res:
        got = "web" if res.get("web") else "error" if res.get("error") else "none"
    ok = got == expect
    print(("PASS" if ok else "FAIL"), "-", name, "->", got, "(attendu %s)" % expect)
    if not ok:
        print(p.stdout[-600:], p.stderr[-800:])
    shutil.rmtree(home, ignore_errors=True)
    return ok


def sentinel(home):
    open(os.path.join(home, "web_session.state"), "w").write("starting")


if __name__ == "__main__":
    results = []
    for (name, args, env, wait), expect in zip(SCENARIOS, EXPECT):
        results.append(run(name, args, env, expect, wait, sentinel if name.startswith("démarrage WebView précédent") else None))
    print("%d/%d scénarios OK" % (sum(results), len(results)))
    sys.exit(0 if all(results) else 1)