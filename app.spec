# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Gestion de Troupeau Laitier (one-file Windows build).

Build with the project virtualenv (Python 3.11-3.14), never with a global
Python whose binary wheels are missing:

    .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean app.spec

The web frontend (webui/static) and the application icon are bundled as data
files; the runtime code resolves them through ``Path(__file__)``, which points
inside PyInstaller's extraction directory (``sys._MEIPASS``) when frozen.
"""

datas = [
    ("webui/static", "webui/static"),
    ("icon/Icon.png", "icon"),
    ("icon/Icon.ico", "icon"),
    # Read at runtime by asstant/farm_bot.py: the single release bundle now
    # carries the compiled+encrypted knowledge payload (dataset.enc) — the
    # plain-text JSON knowledge files are dev-only and no longer shipped.
    ("asstant/assistant.bin", "asstant"),
]

hiddenimports = [
    # QtWebEngine / Qt features imported lazily by webui.launcher and host.
    "PyQt6.QtWebEngineWidgets",
    "PyQt6.QtWebEngineCore",
    "PyQt6.QtWebChannel",
    "PyQt6.QtPrintSupport",
    # Windows native title bar helpers (webui/window.py).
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
    ["app.py"],
    pathex=[],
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
    icon="icon/Icon.ico",
)
