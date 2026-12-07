# -*- coding: utf-8 -*-
"""Split services/farm_expansion.py into a services/farm_expansion/ package.

- _base.py      : head d'origine (imports + constantes + helpers communs
                  _is_forbidden_pork / _slugify / _f / _pos).
- <domaine>.py  : blocs de sections copiés verbatim (banner inclus), avec
                  les imports calculés (stdlib + _base + modules voisins).
- __init__.py   : ré-exporte l'intégralité de l'ancien module (contrat
                  ``from services import farm_expansion as fe`` inchangé).
"""
import re
from pathlib import Path

ROOT = Path(r"D:\Progs\gestion_troupeau\server")
SRC = ROOT / "services" / "farm_expansion.py"
OUT = ROOT / "services" / "farm_expansion"

src = SRC.read_text(encoding="utf-8")
lines = src.split("\n")
assert lines[0].startswith('"""'), lines[0]
assert lines[-1] == "", f"dernière ligne non vide : {lines[-1]!r}"

# (module, start, end, desc)  — 1-based inclusif ; le banner appartient au bloc.
SECTIONS = [
    ("migrations", 513, 854, "Migration idempotente, nettoyages & validation SQLite"),
    ("catalogs", 855, 994, "Catalogues animaux & cultures (CRUD types)"),
    ("warehouse", 995, 1398, "Warehouse core + fourrage & fournisseurs"),
    ("species", 1399, 2190, "Habitats, vue d'ensemble, liens alimentaires, réglages & production"),
    ("crops", 2191, 2502, "Culture des récoltes & export entrepôt"),
    ("dashboard", 2503, 2773, "Tableau de bord & synthèse financière"),
    ("personnel", 2774, 2819, "Personnel de la ferme"),
]

BASE_END = 511  # head + helpers communs
# vérifications de structure
assert lines[511].strip() == "", f"ligne 512 : {lines[511]!r}"
assert lines[512].startswith("def apply_expansion_migration"), lines[512]
assert re.match(r"^# -+", lines[855 - 1])
assert re.match(r"^# -+", lines[2774 - 1])
# vérifications de structure + constantes de niveau module par section
SECTION_CONSTS: dict[str, list[str]] = {}
for name, _s, _e, _d in SECTIONS:
    s, e = _s, _e
    consts = []
    for i in range(s, e + 1):
        l = lines[i - 1]
        if not l.strip() or l.startswith(("def ", "#", " ", "\t")):
            continue
        if l.startswith((")", "}")):  # fermeture d'une affectation multi-lignes
            continue
        m = re.match(r"^([A-Za-z_]\w*)\s*[:=]", l)
        assert m, (i, l[:60])
        consts.append(m.group(1))
    SECTION_CONSTS[name] = consts
print("SECTION_CONSTS:", SECTION_CONSTS)

def L(n):
    return lines[n - 1]

# ---- noms du head ----
HEAD = "\n".join(lines[0:BASE_END])
HEAD_NAMES = [
    "FORBIDDEN_PORK_TOKENS", "HABITAT_TYPES", "HABITAT_SHAPES", "ICON_CATALOG",
    "PRODUCTION_TYPES_CATALOG", "PRODUCTION_TYPE_KEYS", "WAREHOUSE_CATEGORIES",
    "PRESET_ANIMAL_TYPES", "PRESET_CROP_TYPES", "EXPANSION_SCHEMA",
    "_is_forbidden_pork", "_slugify", "_f", "_pos",
]
for n in HEAD_NAMES:
    assert re.search(r"^(?:def )?" + n + r"\b", HEAD, re.M), n

STDLIB = ["json", "math", "re", "sqlite3", "tempfile", "date", "datetime",
          "timedelta", "Path", "Any"]

def used_in(text: str, pool: list[str]) -> list[str]:
    out = []
    for n in pool:
        if re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", text):
            out.append(n)
    return out

# ---- defs de chaque section (pour les imports inter-modules) ----
section_defs: dict[str, list[str]] = {}
for name, s, e, _ in SECTIONS:
    section_defs[name] = re.findall(r"^def (\w+)", "\n".join(lines[s - 1:e]), re.M)

report = []
OUT.mkdir(exist_ok=True)
base_head = "\n".join(lines[0:BASE_END]).rstrip("\n")
(OUT / "_base.py").write_text(
    base_head + "\n", encoding="utf-8")

for name, s, e, desc in SECTIONS:
    text = "\n".join(lines[s - 1:e])
    stdlib = used_in(text, STDLIB)
    base = used_in(text, HEAD_NAMES)
    xmod: dict[str, list[str]] = {}
    local = set(section_defs[name]) | set(SECTION_CONSTS[name])
    for other, defs in section_defs.items():
        if other == name:
            continue
        for d in defs + SECTION_CONSTS[other]:
            if d in local:
                continue
            if re.search(r"(?<![\w])" + re.escape(d) + r"(?![\w])", text):
                xmod.setdefault(other, []).append(d)
    for other, ds in xmod.items():
        ds.sort()
    lines_out = [
        f'"""{desc} — extrait de services/farm_expansion.py (comportement inchangé).',
        '"""',
        "from __future__ import annotations",
        "",
    ]
    if stdlib:
        for m in ("json", "math", "re", "sqlite3", "tempfile"):
            if m in stdlib:
                lines_out.append(f"import {m}")
        if "date" in stdlib or "datetime" in stdlib or "timedelta" in stdlib:
            names = [x for x in ("date", "datetime", "timedelta") if x in stdlib]
            lines_out.append(f"from datetime import {', '.join(names)}")
        if "Path" in stdlib:
            lines_out.append("from pathlib import Path")
        if "Any" in stdlib:
            lines_out.append("from typing import Any")
        lines_out.append("")
    if base:
        bl = ", ".join(base)
        if len(bl) <= 78:
            lines_out.append(f"from ._base import {bl}")
        else:
            lines_out.append("from ._base import (")
            for i in range(0, len(base), 3):
                chunk = base[i:i + 3]
                comma = "," if i + 3 < len(base) else ""
                lines_out.append("    " + ", ".join(chunk) + comma)
            lines_out.append(")")
        lines_out.append("")
    for other, ds in xmod.items():
        lines_out.append(f"from .{other} import {', '.join(ds)}")
    if xmod:
        lines_out.append("")
    lines_out += ["", text]
    (OUT / f"{name}.py").write_text("\n".join(lines_out).rstrip("\n") + "\n", encoding="utf-8")
    report.append((name, stdlib, base, xmod, section_defs[name]))
    print(f"{name}.py : stdlib={stdlib} base={base} xmods={xmod}")

# ---- __init__.py : ré-export complet de l'ancien module ----
init = [
    '"""Multi-species livestock, habitat shapes, crop cultivation, warehouse & farm analytics services.',
    "",
    "Strict guarantees:",
    "- Backward compatible with existing cow tables (`cows`, `heifers`, `calves`, `pens`, etc.).",
    "- Strict pork/pig exclusion in all built-in presets and user-created animal catalogs.",
    "- Crop Cultivation is strictly separated from Animal Nutrition; connected cleanly via",
    "  Warehouse / Storage (`harvest_export` -> `warehouse_items` <- `feeding` / `treatment` deduction).",
    "- All SQL queries use parameterized placeholders and strict column/table whitelists.",
    "",
    "Le package est découpé par domaine (migrations, catalogs, warehouse, species, crops,",
    "dashboard, personnel) ; ce module ré-exporte l'intégralité de l'ancien module de telle",
    "sorte que ``from services import farm_expansion as fe`` et les imports explicites de",
    "``db.py`` restent validés sans changement.",
    '"""',
    "from __future__ import annotations",
    "",
]
reexports: list[str] = []
reexports += HEAD_NAMES
for name, s, e, _ in SECTIONS:
    reexports += section_defs[name] + SECTION_CONSTS[name]
init.append("from ._base import (")
for i in range(0, len(HEAD_NAMES), 3):
    chunk = HEAD_NAMES[i:i + 3]
    comma = "," if i + 3 < len(HEAD_NAMES) else ""
    init.append("    " + ", ".join(chunk) + comma)
init.append(")")
for name, _s, _e, _d in SECTIONS:
    defs = section_defs[name] + SECTION_CONSTS[name]
    if not defs:
        continue
    dl = ", ".join(defs)
    if len(dl) <= 78:
        init.append(f"from .{name} import {dl}")
    else:
        init.append(f"from .{name} import (")
        for i in range(0, len(defs), 2):
            chunk = defs[i:i + 2]
            comma = "," if i + 2 < len(defs) else ""
            init.append("    " + ", ".join(chunk) + comma)
        init.append(")")
init.append("")
init.append("__all__ = [")
for i in range(0, len(reexports), 4):
    chunk = reexports[i:i + 4]
    comma = "," if i + 4 < len(reexports) else ""
    init.append("    " + ", ".join(repr(x) for x in chunk) + comma)
init.append("]")
(OUT / "__init__.py").write_text("\n".join(init) + "\n", encoding="utf-8")
print(f"__init__.py written ({len(reexports)} names ré-exportés)")
