# -*- coding: utf-8 -*-
"""Split webui/api.py into a webui/api/ package (behavior-preserving).

- _core.py      : module head (lines 1-306) verbatim + class FarmApiCore
                  (class header, docstring, __init__, dispatch, helpers, meta).
- <domain>.py   : one mixin per domain group, section blocks copied verbatim,
                  with a computed `from ._core import (...)` line.
- health.py     : special-cased — _health_engine is looked up through the
                  package namespace (webui.api._health_engine) so the
                  monkeypatch in tests/test_health_api.py keeps working.
- __init__.py   : assembles class FarmApi(FarmApiCore, *mixins) and re-exports
                  the old module contract (FarmApi, _EXPOSED, _health_engine,
                  warm_lp_engine, expose, API_VERSION).
"""
import re
import sys
import textwrap
from pathlib import Path

ROOT = Path(r"D:\Progs\gestion_troupeau\server")
API = ROOT / "webui" / "api.py"
OUT = ROOT / "webui" / "api"

src = API.read_text(encoding="utf-8")
lines = src.split("\n")

def L(n):  # 1-based line
    return lines[n - 1]

# ---- section banners inside the class body (verified by grep) ----
BANNERS = [482, 539, 683, 742, 785, 814, 954, 1159, 1174, 1238, 1455, 1643,
           1670, 1725, 1798, 1852, 2128, 2348, 2452, 2813, 2923, 3029, 3073,
           3136, 3215, 3256, 3432, 3704, 4211, 4467]
for b in BANNERS:
    assert re.match(r"^    # [-=]", L(b)), f"line {b} is not a banner: {L(b)[:60]!r}"

KEYS = ["dashboard", "herd", "milk", "repro", "health", "health_engine",
        "tasks_alerts", "costs", "records", "crud", "fiches", "lait_vache",
        "taches", "finances", "croissance", "audit", "parametres",
        "regles_ration", "rationnement", "effectif", "parcs", "genealogie",
        "rapports", "fichiers", "apropos", "fourrages", "assistant",
        "developer", "mobile", "expansion"]
assert len(KEYS) == len(BANNERS)
blocks = {}  # key -> (start, end) 1-based inclusive
for i, k in enumerate(KEYS):
    start = BANNERS[i]
    end = BANNERS[i + 1] - 1 if i + 1 < len(KEYS) else len(lines)
    blocks[k] = (start, end)
blocks["core"] = (307, 481)  # class header + docstring + __init__ + dispatch + helpers + meta

GROUPS = [
    ("dashboard",  "DashboardMixin",   "dashboard",  ["dashboard"]),
    ("animals",    "AnimalsMixin",     "Troupeau, lait, reproduction (#/herd, #/animal)",
     ["herd", "milk", "repro"]),
    ("health",     "HealthMixin",      "Santé & moteur de diagnostic (M4)",
     ["health", "health_engine"]),
    ("operations", "OperationsMixin",  "Tâches & alertes, coûts, fiches, CRUD générique",
     ["tasks_alerts", "costs", "records", "crud"]),
    ("fiches",     "FichesMixin",      "Fiches animales, lait vache, tâches, finances, croissance, audit",
     ["fiches", "lait_vache", "taches", "finances", "croissance", "audit"]),
    ("settings",   "SettingsMixin",    "Paramètres de l'application",
     ["parametres"]),
    ("ration",     "RationMixin",      "Régles de ration par phase & rationnement",
     ["regles_ration", "rationnement"]),
    ("planning",   "PlanningMixin",    "Effectif, parcs & bassins, généalogie",
     ["effectif", "parcs", "genealogie"]),
    ("reports",    "ReportsMixin",     "Rapports, fichiers / impression, à propos",
     ["rapports", "fichiers", "apropos"]),
    ("fodder",     "FodderMixin",      "Planification des fourrages",
     ["fourrages"]),
    ("assistant",  "AssistantMixin",   "Assistant hors ligne",
     ["assistant"]),
    ("developer",  "DeveloperMixin",   "Phase 4 — Developer Studio",
     ["developer"]),
    ("mobile",     "MobileMixin",      "Phase 6 — Connectivité mobile",
     ["mobile"]),
    ("expansion",  "ExpansionMixin",   "Animals Farm Expansion (enclos, bassins, personnel)",
     ["expansion"]),
]
grouped = {}
for fname, _cls, _desc, keys in GROUPS:
    for k in keys:
        grouped[k] = fname
assert set(grouped) == set(KEYS), set(KEYS) ^ set(grouped)

# ---- top-level names defined by the module head (lines 1-306) ----
head_text = "\n".join(lines[0:306])
names: set[str] = set()
for m in re.finditer(r"^import (\w+)(?:\s+as\s+(\w+))?", head_text, re.M):
    names.add(m.group(2) if m.group(2) else m.group(1))
for m in re.finditer(r"^from [\w.]+ import (.*)$", head_text, re.M):
    for part in m.group(1).split(","):
        part = part.strip()
        if not part:
            continue
        m2 = re.match(r"(.+?)\s+as\s+(\w+)$", part)
        names.add(m2.group(2) if m2 else part)
for m in re.finditer(r"^([A-Za-z_]\w*)\s*=(?!=)", head_text, re.M):
    names.add(m.group(1))
for m in re.finditer(r"^def (\w+)", head_text, re.M):
    names.add(m.group(1))
names.discard("annotations")

def block_text(keys):
    parts = []
    for k in keys:
        s, e = blocks[k]
        parts.append("\n".join(lines[s - 1:e]))
    return "\n".join(parts)

def used_in(text, pool):
    out = []
    for n in sorted(pool):
        pat = r"(?<![\w$])" + re.escape(n) + r"(?![\w$])"
        if re.search(pat, text):
            out.append(n)
    return out

OUT.mkdir(exist_ok=True)

# ---- _core.py ----
core = block_text(["core"])
core = core.replace("class FarmApi:", "class FarmApiCore:", 1)
core_head = [
    '"""Noyau du package webui.api — extrait de webui/api.py (comportement inchangé).',
    "",
    "En-tête de module (imports, registres, helpers de niveau module) plus FarmApiCore",
    "(__init__, dispatch, helpers et métadonnées de la classe).",
    '"""',
    "from __future__ import annotations",
    "",
]
body = "\n".join(lines[0:306])
# drop the old module docstring (lines 1-12) — replaced by core_head
body_lines = body.split("\n")
# find end of the original docstring: the `"""` that closes it
assert body_lines[0].startswith('"""')
i = 1
while not body_lines[i].rstrip().endswith('"""'):
    i += 1
rest = "\n".join(body_lines[i + 1:])
# le package est un niveau plus profond que l'ancien webui/api.py : corriger
# les chemins relatifs à __file__ (même cible absolue qu'avant).
rest = rest.replace(
    'src = (Path(__file__).with_name("static") / "i18n.js").read_text(encoding="utf-8")',
    'src = (Path(__file__).resolve().parent.parent.with_name("static") / "i18n.js").read_text(encoding="utf-8")')
rest = rest.replace(
    '_HEALTH_SYSTEM_DIR = Path(__file__).resolve().parent.parent / "health_system"',
    '_HEALTH_SYSTEM_DIR = Path(__file__).resolve().parent.parent.parent / "asstant" / "dataset" / "health_system"')
core_f = OUT / "_core.py"
core_f.write_text("\n".join(core_head) + rest.strip("\n") + "\n\n\n" + core + "\n", encoding="utf-8")

# ---- mixin modules ----
imported: dict[str, list[str]] = {}
for fname, cls, desc, keys in GROUPS:
    text = block_text(keys)
    pool = set(names)
    if fname == "health":
        pool.discard("_health_engine")
        text = text.replace("eng = _health_engine()", "eng = _api_pkg._health_engine()")
        assert "eng = _health_engine()" not in text
    # les mixins sont un niveau plus profond que l'ancien webui/api.py :
    # chemins __file__ et imports relatifs corrigés vers la même cible absolue.
    text = text.replace("from . import ", "from webui import ")
    text = text.replace("Path(__file__).resolve().parent.parent",
                        "Path(__file__).resolve().parent.parent.parent")
    u = used_in(text, pool)
    imported[fname] = u
    lines_out = [
        f'"""{cls} — {desc}.',
        "",
        "Extrait de ``webui/api.py`` (comportement inchangé) ; helpers de niveau",
        "module importés depuis ``_core``.",
        '"""',
        "from __future__ import annotations",
        "",
    ]
    if fname == "health":
        lines_out.append("import webui.api as _api_pkg  # référence au moment de l'appel :")
        lines_out.append("# tests/test_health_api.py fait le monkeypatch webui.api._health_engine")
        lines_out.append("")
    if u:
        imp = ", ".join(u)
        if len(imp) <= 78:
            lines_out.append(f"from ._core import {imp}")
        else:
            lines_out.append("from ._core import (")
            per = 3
            for i in range(0, len(u), per):
                chunk = u[i:i + per]
                comma = "," if i + per < len(u) else ""
                lines_out.append("    " + ", ".join(chunk) + comma)
            lines_out.append(")")
    lines_out += ["", "", f"class {cls}:"]
    lines_out.append(f'    """{desc}."""')
    lines_out.append(text)
    (OUT / f"{fname}.py").write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    print(f"{fname}.py -> {cls} ({', '.join(keys)}); {len(u)} imported from _core")

# ---- __init__.py ----
mixin_cls = [g[1] for g in GROUPS]
init = [
    '"""Interface Python <-> frontend web.',
    "",
    "Ce module est la SEULE frontière entre le frontend WebView et l'application.",
    "Principes :",
    "  * aucun import Qt : testable sans interface graphique (voir dev_server.py) ;",
    "  * aucune règle métier nouvelle : tout calcul passe par ``logic`` / ``services`` /",
    "    ``db`` (les mêmes fonctions que l'interface PyQt5) ;",
    "  * les écritures passent par les méthodes validantes de ``DB`` (audit, annulation,",
    "    synchronisation des colonnes historiques) ;",
    "  * liste blanche : seules les méthodes décorées par ``@expose`` sont appelables ;",
    "  * réponse toujours sous forme d'enveloppe JSON ``{\"ok\": bool, \"data\"|\"error\": ...}``.",
    "",
    "Le package est découpé par domaine : chaque ``*_mixin`` regroupe les sections",
    "d'origine de ``webui/api.py`` ; ``FarmApi`` ci-dessous est l'assemblage exact",
    "de la classe d'origine (ordre sans effet : aucune méthode dupliquée).",
    '"""',
    "from __future__ import annotations",
    "",
    "from ._core import (  # noqa: F401 - contrat d'import de l'ancien webui/api.py",
    "    API_VERSION, FarmApiCore, _EXPOSED, _engine_unavailable, _health_engine,",
    "    expose, warm_lp_engine,",
    ")",
    "from .animals import AnimalsMixin",
    "from .assistant import AssistantMixin",
    "from .dashboard import DashboardMixin",
    "from .developer import DeveloperMixin",
    "from .expansion import ExpansionMixin",
    "from .fiches import FichesMixin",
    "from .fodder import FodderMixin",
    "from .health import HealthMixin",
    "from .mobile import MobileMixin",
    "from .operations import OperationsMixin",
    "from .planning import PlanningMixin",
    "from .ration import RationMixin",
    "from .reports import ReportsMixin",
    "from .settings import SettingsMixin",
    "",
    "",
    "class FarmApi(FarmApiCore, " + ", ".join(mixin_cls) + "):",
    "    \"\"\"Façade de lecture/écriture sur l'application existante (assemblage des mixins).\"\"\","
    "",
    "",
    '__all__ = ["API_VERSION", "FarmApi", "_EXPOSED", "expose", "warm_lp_engine",',
    '           "_health_engine", "_engine_unavailable"]',
]
(OUT / "__init__.py").write_text("\n".join(init) + "\n", encoding="utf-8")
print("__init__.py written")
print("top-level names in head:", len(names))
