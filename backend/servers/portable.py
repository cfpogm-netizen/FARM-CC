"""Compléments chargés depuis le dossier de distribution (à côté de l'exécutable).

La distribution fournie est déjà autonome : Qt, QtWebEngine, Python et le runtime
Visual C++ sont livrés dans ``_internal``. Mais si une machine cliente a besoin
d'un fichier de plus (DLL manquante, module Python optionnel, variante de Qt,
pilote...), il suffit de le déposer **dans le dossier d'installation**, sans
toucher au reste de la machine :

    <dossier de l'exe>/
        GestionTroupeau.exe
        _internal/            <- livré, ne pas modifier
        Data/                 <- base de données (créée au 1er lancement)
        runtime/              <- OPTIONNEL : fichiers à ajouter
            ma_dll.dll
            Lib/site-packages/mon_module/mon_module.py
        .venv/                <- OPTIONNEL : un environnement virtuel complet

Dossiers examinés, dans cet ordre : ``runtime/``, ``.venv/``, ``venv/``.
Ils sont ajoutés **après** les fichiers livrés (``sys.path.append``), donc ils
complètent sans jamais remplacer : une DLL ou un module externe ne peut pas
casser la version livrée de l'application.

Variable d'environnement : ``GT_NO_PORTABLE=1`` désactive toute cette recherche.
"""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
from datetime import datetime
from pathlib import Path

#: Sous-dossiers du dossier d'installation pouvant contenir des compléments.
BASES = ("runtime", ".venv", "venv")

_configured = False
_used: list[Path] = []
_dll_count = 0


def app_dir() -> Path:
    """Dossier d'installation : celui de l'exe (gelé) ou la racine du projet."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def _python_dirs(base: Path) -> list[Path]:
    """Emplacements ajoutés à ``sys.path`` (modules Python)."""
    return [base, base / "Lib" / "site-packages", base / "site-packages"]


def _dll_dirs(base: Path) -> list[Path]:
    """Emplacements ajoutés à la recherche de DLL Windows (et au PATH)."""
    return [
        base,
        base / "DLLs",
        base / "PyQt6" / "Qt6" / "bin",
        base / "Lib" / "site-packages" / "PyQt6" / "Qt6" / "bin",
    ]


def existing_bases() -> list[Path]:
    root = app_dir()
    return [root / name for name in BASES if (root / name).is_dir()]


def configure() -> list[Path]:
    """Active la recherche des compléments. Idempotent, ne lève jamais."""
    global _configured, _dll_count
    if _configured:
        return _used
    _configured = True
    if os.environ.get("GT_NO_PORTABLE") == "1":
        return _used
    for base in existing_bases():
        _used.append(base)
        for folder in _python_dirs(base):
            if not folder.is_dir():
                continue
            text = str(folder)
            if text not in sys.path:
                sys.path.append(text)          # après le bundle : complète, ne remplace pas
        for folder in _dll_dirs(base):
            if not folder.is_dir():
                continue
            try:
                if hasattr(os, "add_dll_directory"):
                    os.add_dll_directory(str(folder))
                _dll_count += 1
            except OSError:
                pass
            # Certaines DLL/plugins sont cherchées via PATH par QtWebEngine.
            current = os.environ.get("PATH", "")
            if str(folder) not in current.split(os.pathsep):
                os.environ["PATH"] = str(folder) + (os.pathsep + current if current else "")
    return _used


def describe() -> str:
    """Résumé pour le journal de démarrage."""
    bases = existing_bases()
    if not bases:
        return "aucun dossier de compléments (runtime/ ou .venv/ absent)"
    names = ", ".join(f"{base.name}/" for base in bases)
    return f"{names} ({_dll_count} dossier(s) de DLL ajouté(s))"


def _import_probe(names: list[str]) -> list[str]:
    """Teste l'import de modules et indique le fichier réellement chargé."""
    lines = []
    for name in names:
        try:
            module = importlib.import_module(name)
        except Exception as error:                                # noqa: BLE001
            lines.append(f"  {name} : ECHEC ({type(error).__name__}: {error})")
            continue
        origin = getattr(module, "__file__", None) or "<intégré>"
        lines.append(f"  {name} : OK -> {origin}")
    return lines


def write_report(imports: list[str] | None = None, path: Path | None = None) -> int:
    """Écrit un rapport de diagnostic (``--portable-check``) à côté de l'exe.

    Utilisable sur une machine cliente sans console : le fichier produit
    ``portable_report.txt`` indique quels dossiers ont été pris en compte et si
    les modules demandés sont importables. Code de sortie 0 si tout est OK.
    """
    configure()
    root = app_dir()
    lines = [
        "Gestion de Troupeau Laitier — diagnostic des compléments",
        f"Date                   : {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"Dossier d'installation : {root}",
        f"Exécutable             : {sys.executable}",
        f"Mode gelé (PyInstaller): {bool(getattr(sys, 'frozen', False))}",
        f"Compléments détectés   : {describe()}",
        "",
        "Dossiers de compléments examinés (runtime/, .venv/, venv/) :",
    ]
    bases = existing_bases()
    lines += [f"  - {base} : présent" for base in bases] or ["  (aucun)"]
    lines += ["", "sys.path (dernières entrées ajoutées par l'application) :"]
    lines += [f"  - {entry}" for entry in sys.path[-8:]]
    lines += ["", "Test d'import :"]
    lines += _import_probe(imports or []) or ["  (aucun module demandé)"]
    try:
        import PyQt6.QtWebEngineWidgets                              # noqa: F401
        lines.append("  PyQt6.QtWebEngineWidgets : OK")
    except Exception as error:                                       # noqa: BLE001
        lines.append(f"  PyQt6.QtWebEngineWidgets : ECHEC ({error})")
    text = "\n".join(lines) + "\n"
    target = path or (root / "portable_report.txt")
    try:
        target.write_text(text, encoding="utf-8")
    except OSError:
        target = Path(tempfile.gettempdir()) / "portable_report.txt"
        target.write_text(text, encoding="utf-8")
    if sys.stdout is not None:
        try:
            print(text, end="", file=sys.stdout, flush=True)
            print(f"Rapport : {target}", file=sys.stdout, flush=True)
        except OSError:
            pass
    return 0 if "ECHEC" not in text else 1
