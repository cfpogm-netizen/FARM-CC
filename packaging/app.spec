# -*- mode: python ; coding: utf-8 -*-
r"""PyInstaller spec for Gestion de Troupeau Laitier (one-file Windows build).

Build with the project virtualenv (Python 3.11-3.14), never with a global
Python whose binary wheels are missing:

    .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean packaging\app.spec

The web frontend (frontend/) and the application icon are bundled as data
files; the runtime code resolves them through ``Path(__file__)``, which points
inside PyInstaller's extraction directory (``sys._MEIPASS``) when frozen.
"""
from pathlib import Path

ROOT = Path(SPECPATH).resolve().parent

datas = [
    (str(ROOT / "frontend"), "frontend"),
    (str(ROOT / "backend" / "code_preload" / "helpers.js"), "backend/code_preload"),
    (str(ROOT / "Addons" / "_templates"), "Addons/_templates"),
    (str(ROOT / "icon" / "Icon.png"), "icon"),
    (str(ROOT / "icon" / "Icon.ico"), "icon"),
    # Read at runtime by asstant/farm_bot.py: the single release bundle now
    # carries the compiled+encrypted knowledge payload (dataset.enc) — the
    # plain-text JSON knowledge files are dev-only and no longer shipped.
    (str(ROOT / "asstant" / "assistant.bin"), "asstant"),
]

# The asstant.farm_bot facade (asstant/farm_bot.py) is a plain module, not a
# package: it sets ``__path__`` to the sibling folder asstant/farm_bot/ and
# imports its implementation modules via importlib at runtime. PyInstaller's
# static analysis cannot see that folder (it has no __init__.py, and the
# facade file wins the name), so ship the implementation modules as data
# files: at runtime the standard import machinery resolves the facade's
# __path__ against _MEIPASS/asstant/farm_bot/.
_FARM_BOT_MODULES = (
    "_common.py",
    "_knowledge_mixin.py",
    "_classify_mixin.py",
    "_entities_mixin.py",
    "_followup_mixin.py",
    "_memory_mixin.py",
    "_ask_mixin.py",
    "router.py",
    "assistant.py",
    "validation.py",
    "api.py",
)
for _fname in _FARM_BOT_MODULES:
    datas.append((str(ROOT / "asstant" / "farm_bot" / _fname), "asstant/farm_bot"))

hiddenimports = [
    # QtWebEngine / Qt features imported lazily by backend/desktop/launcher.py and host.py.
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebChannel",
    "PyQt6.QtPrintSupport",
    # Windows native title bar helpers (backend/desktop/window.py).
    "win32gui",
    "win32con",
    "qframelesswindow",
    # Optional report/export dependencies imported inside functions.
    "openpyxl",
    "openpyxl.styles",
    "reportlab",
    "reportlab.pdfbase.ttfonts",
    "reportlab.platypus",
    "arabic_reshaper",
    "bidi",
    "bidi.algorithm",
    # scipy.optimize is imported lazily by services/nutrition.py.
    "scipy.optimize",
    # Offline assistant package (asstant/): pure NumPy + stdlib at runtime,
    # plus the Fernet-encrypted dataset payload (cryptography, lazy import).
    "asstant",
    "asstant.farm_bot",
    "asstant.farm_actions",
    "asstant.farm_actions._common",
    "asstant.farm_actions._farm_context",
    "asstant.farm_actions._groups",
    "asstant.farm_actions._herd_metrics",
    "asstant.farm_actions._labels",
    "asstant.farm_actions._nutrition",
    "asstant.farm_actions._registry",
    "asstant.farm_actions.alerts",
    "asstant.farm_actions.charts",
    "asstant.farm_actions.compare",
    "asstant.farm_actions.cows",
    "asstant.farm_actions.diagnosis",
    "asstant.farm_actions.farm_report",
    "asstant.farm_actions.feed_calcs",
    "asstant.farm_actions.greetings",
    "asstant.farm_actions.health_analysis",
    "asstant.farm_actions.health_reports",
    "asstant.farm_actions.herd_calcs",
    "asstant.farm_actions.printable_report",
    "asstant.farm_actions.profits",
    "asstant.farm_actions.science",
    "asstant.farm_actions.settings",
    "asstant.farm_actions.static_answers",
    "asstant.farm_query_engine",
    "asstant.farm_query_engine._common",
    "asstant.farm_query_engine.dispatch",
    "asstant.farm_query_engine.finance",
    "asstant.farm_query_engine.fodder",
    "asstant.farm_query_engine.health",
    "asstant.farm_query_engine.herd",
    "asstant.farm_query_engine.milk",
    "asstant.farm_query_engine.repro",
    "asstant.farm_query_engine.soil",
    "asstant.dialogue_planner",
    "asstant.dialogue_planner._common",
    "asstant.dialogue_planner.clarification",
    "asstant.dialogue_planner.context",
    "asstant.dialogue_planner.filters",
    "asstant.dialogue_planner.formatting",
    "asstant.dialogue_planner.localize",
    "asstant.dialogue_planner.parsing",
    "asstant.dialogue_planner.queries",
    "asstant.binary_bundle",
    "asstant.bundle_crypto",
    "asstant.dataset_loader",
    "cryptography",
    "cryptography.fernet",
    "cffi",
    "_cffi_backend",
    "numpy",
]

a = Analysis(
    [str(ROOT / "app.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Not imported by the application. matplotlib in particular made the
        # PyInstaller hook crash on the Python 3.15 beta interpreter.
        "matplotlib",
        "mpl_toolkits",
        "contourpy",
        "customtkinter",
        "qfluentwidgets",
        "tkinter",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="GestionTroupeau",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "icon" / "Icon.ico"),
)
