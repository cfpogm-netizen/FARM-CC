"""Démarrage du frontend WebView : détection, sonde et lancement.

L'application n'a plus d'interface de secours : si le moteur WebView
(QtWebEngine) est absent, cassé ou refuse de démarrer, l'appelant affiche un
message d'erreur avec un bouton de fermeture (voir ``app.py``).

Détection :
  1. ``preflight()`` : import de QtWebEngine (avant la création de QApplication) ;
  2. ``verify_runtime()`` : sonde dans un sous-processus (le moteur peut faire
     planter le processus principal sans qu'aucun ``try/except`` ne l'attrape) ;
  3. ``start_web()`` : fenêtre sans cadre + QWebEngineView + QWebChannel.

Résultat mémorisé 7 jours (échec non mémorisé) et sentinelle ``web_session.state``
qui détecte un démarrage interrompu par un plantage.
"""
from __future__ import annotations

import json
import logging
import logging.handlers
import os
import sqlite3
import subprocess
import sys
import time
from datetime import date
from pathlib import Path
from typing import Callable

PROBE_TIMEOUT_MS = int(os.environ.get("GT_WEB_TIMEOUT_MS", 20_000))   # attente du signal « ready »
PROBE_PROCESS_TIMEOUT_S = 20
CACHE_OK_S = 7 * 86400
log = logging.getLogger("backend")


def setup_logging() -> Path:
    root = Path(os.environ.get("GT_HOME") or Path.home() / ".animals_farm") / "logs"
    try:
        root.mkdir(parents=True, exist_ok=True)
        handler: logging.Handler = logging.handlers.RotatingFileHandler(
            root / "frontend.log", maxBytes=512_000, backupCount=2, encoding="utf-8")
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logger = logging.getLogger("backend")
    if not logger.handlers:
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return root / "frontend.log"


def _frameless_conflict() -> str:
    """Détecte le conflit PyQt5/PyQt6 sur le module partagé ``qframelesswindow``.

    ``PyQt5-Frameless-Window`` et ``PyQt6-Frameless-Window`` installent le même
    module : si la version PyQt5 écrase la version PyQt6, ``AppWindow`` est
    construite avec PyQt5 alors que l'application utilise PyQt6. Qt interrompt
    alors le processus (« QWidget: Must construct a QApplication before a
    QWidget ») après le chargement de la page : l'écran de démarrage reste
    figé sans message. On le détecte ici, avant de lancer le WebView.
    """
    try:
        import qframelesswindow
    except Exception as error:                                       # noqa: BLE001
        return f"module qframelesswindow illisible : {error}"
    init = Path(qframelesswindow.__file__).resolve().parent / "__init__.py"
    try:
        source = init.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    if "PyQt5" in source and "PyQt6" not in source:
        return ("le module qframelesswindow installé est la version PyQt5 ; "
                "désinstallez PyQt5-Frameless-Window puis réinstallez "
                "PyQt6-Frameless-Window (voir requirements.txt)")
    return ""


def preflight() -> tuple[bool, str]:
    """À appeler AVANT la création de QApplication (exigence de QtWebEngine).

    Vérifie que le runtime WebView est importable. Ne démarre aucun moteur de rendu."""
    if os.environ.get("GT_FAIL_WEB") == "import":
        return False, "échec simulé (GT_FAIL_WEB=import)"
    try:
        from PyQt6.QtCore import QCoreApplication, Qt
        from PyQt6 import QtWebChannel, QtWebEngineWidgets          # noqa: F401
        QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    except Exception as error:                                       # noqa: BLE001
        log.error("WebView indisponible (import) : %s", error)
        return False, f"import QtWebEngine impossible : {error}"
    conflict = _frameless_conflict()
    if conflict:
        log.error("Fenêtre sans cadre incompatible : %s", conflict)
        return False, conflict
    index = Path(__file__).resolve().parent.parent.parent / "frontend" / "index.html"
    if not index.exists():
        log.error("Fichiers du frontend web introuvables : %s", index)
        return False, "fichiers web manquants"
    return True, "ok"


# ------------------------------------------------------------------ sonde + sentinelle
def _home() -> Path:
    path = Path(os.environ.get("GT_HOME") or Path.home() / ".animals_farm")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _signature() -> str:
    try:
        from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
        qt = f"{QT_VERSION_STR}/{PYQT_VERSION_STR}"
    except Exception:                                    # noqa: BLE001
        qt = "none"
    return f"{qt}|{sys.platform}|{sys.version_info[:2]}|{os.environ.get('QT_QPA_PLATFORM', '')}"


def _cache_path() -> Path:
    return _home() / "frontend_probe.json"


def _sentinel_path() -> Path:
    return _home() / "web_session.state"


def _read_cache() -> dict:
    try:
        return json.loads(_cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_cache(ok: bool, detail: str) -> None:
    try:
        _cache_path().write_text(json.dumps({"sig": _signature(), "ok": ok, "ts": time.time(), "detail": detail}), encoding="utf-8")
    except OSError:
        pass


def forget_probe() -> None:
    """Efface le résultat mémorisé (utile après une mise à jour de pilote ou de Qt)."""
    for path in (_cache_path(), _sentinel_path()):
        try:
            path.unlink()
        except OSError:
            pass


def probe_command() -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--backend-probe"]
    return [sys.executable, "-m", "backend.desktop.probe"]


def run_probe(pump=None, timeout_s: float = PROBE_PROCESS_TIMEOUT_S) -> tuple[bool, str]:
    """Lance la sonde dans un sous-processus ; ``pump()`` garde l'écran de chargement animé."""
    env = dict(os.environ, GESTION_TROUPEAU_REEXEC="1")
    root = Path(__file__).resolve().parent.parent.parent
    try:
        proc = subprocess.Popen(probe_command(), cwd=str(root), env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.PIPE, text=True)
    except OSError as error:
        return False, f"sonde impossible à lancer : {error}"
    deadline = time.time() + timeout_s
    while proc.poll() is None:
        if time.time() > deadline:
            proc.kill()
            proc.wait()
            return False, f"sonde : délai de {timeout_s:.0f} s dépassé"
        if pump:
            pump()
        time.sleep(0.03)
    err = (proc.stderr.read() or "").strip().splitlines()
    if proc.returncode == 0:
        return True, "ok"
    return False, f"sonde terminée avec le code {proc.returncode}" + (f" : {err[-1]}" if err else "")


def verify_runtime(pump=None) -> tuple[bool, str]:
    """Décide si le WebView peut être utilisé sur CETTE machine (sans risquer le processus principal)."""
    sentinel = _sentinel_path()
    try:
        if sentinel.exists() and sentinel.read_text(encoding="utf-8").strip() == "starting":
            sentinel.unlink()
            log.error("Sentinelle « starting » trouvée : le démarrage WebView précédent a planté")
            return False, "le moteur WebView s'est arrêté au dernier démarrage (vérifiez les pilotes graphiques)"
    except OSError:
        pass
    cache = _read_cache()
    fresh = cache.get("sig") == _signature() and time.time() - cache.get("ts", 0) < CACHE_OK_S
    if fresh and cache.get("ok"):
        return True, "résultat mémorisé : " + str(cache.get("detail", ""))
    ok, detail = run_probe(pump)
    _write_cache(ok, detail)
    (log.info if ok else log.error)("Sonde WebView : %s (%s)", ok, detail)
    return ok, detail


def mark_session(state: str | None) -> None:
    try:
        if state is None:
            _sentinel_path().unlink()
        else:
            _sentinel_path().write_text(state, encoding="utf-8")
    except OSError:
        pass


def run_daily_backup(db) -> None:
    """Sauvegarde quotidienne dans ``backups`` (et copie facultative)."""
    name = f"animals_farm_{date.today():%Y%m%d}.db"
    local_path = db.path.parent / "backups" / name
    copy_dir = db.settings().get("backup_copy_dir", "").strip()
    copy_path = Path(copy_dir) / name if copy_dir else None
    try:
        if not local_path.exists():
            db.backup(local_path)
        if copy_path and copy_path.resolve() != local_path.resolve() and not copy_path.exists():
            db.backup(copy_path)
    except (OSError, sqlite3.Error) as error:
        log.error("Sauvegarde automatique impossible : %s", error)


def start_web(qt_app, splash, *, db_factory: Callable, on_error: Callable[[str], None]) -> bool:
    """Tente de lancer le frontend web. Retourne True si l'essai est en cours.

    ``on_error(reason)`` est appelé (une seule fois) si le web échoue avant ou
    après l'affichage ; l'appelant affiche alors le message d'erreur et quitte."""
    try:
        from .host import WebHost
        db = db_factory()                         # initialisation / migrations de la base
        run_daily_backup(db)
        host = WebHost(qt_app, db)
        mark_session("starting")
        host.ready.connect(lambda: (mark_session("running"), splash._timer.stop(), splash.close(),
                                    qt_app.setQuitOnLastWindowClosed(True)))
        host.failed.connect(lambda reason: (mark_session(None), _write_cache(False, reason),
                                            log.error("Échec du frontend web : %s", reason), on_error(reason)))
        qt_app.aboutToQuit.connect(lambda: mark_session(None))
        host.start(PROBE_TIMEOUT_MS)
        qt_app._web_host = host                   # garde une référence
        return True
    except Exception as error:                    # noqa: BLE001
        log.exception("échec du démarrage WebView")
        on_error(f"{type(error).__name__}: {error}")
        return False


def describe_environment() -> str:
    try:
        from PyQt6.QtCore import PYQT_VERSION_STR, QT_VERSION_STR
        return f"python {sys.version.split()[0]}, Qt {QT_VERSION_STR}, PyQt {PYQT_VERSION_STR}"
    except Exception:                             # noqa: BLE001
        return f"python {sys.version.split()[0]}, PyQt indisponible"