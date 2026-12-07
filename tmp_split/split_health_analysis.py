# -*- coding: utf-8 -*-
"""Extrait _farm_context.py de asstant/farm_actions/health_analysis.py.

Déplace (verbatim) : _loc, _safe_rows, _safe_one, _calc_age_str,
_lookup_farm_context — les 5 blocs sont auto-suffisants (stdlib + _common
seulement, pas de dépendance vers le reste de health_analysis).

health_analysis.py garde les données/tables + le moteur de classement et
importe les 5 noms depuis ._farm_context. Aucun import circulaire :
_farm_context ne connaît pas health_analysis.
"""
import re
from pathlib import Path

ROOT = Path(r"D:\Progs\gestion_troupeau\server")
HA = ROOT / "asstant" / "farm_actions" / "health_analysis.py"
FC = ROOT / "asstant" / "farm_actions" / "_farm_context.py"

lines = HA.read_text(encoding="utf-8").split("\n")

# plages 1-based inclusives (vérifiées ligne à ligne)
CHUNKS = [
    ("_SPECIES_NAMES", 49, 57),
    ("_loc", 114, 119),
    ("_safe_rows", 132, 139),
    ("_safe_one", 142, 144),
    ("_calc_age_str", 158, 172),
    ("_lookup_farm_context", 175, 580),
]
for name, s, e in CHUNKS:
    assert lines[s - 1].startswith(name), (name, lines[s - 1][:50])
assert lines[580 - 1].strip() == "}", lines[580 - 1]

body = "\n".join("\n".join(lines[s - 1:e + 1]) for _, s, e in CHUNKS)
new_module = "\n".join([
    "'''Lecture seule du contexte d'élevage pour le moteur d'analyse santé.",
    "",
    "Extrait de ``health_analysis.py`` (comportement inchangé) : résolution de",
    "l'animal / enclos / espèce, historique récent et stock d'entrepôt, consommé",
    "par ``analyze_animal_health``.",
    "'''",
    "from __future__ import annotations",
    "",
    "import sqlite3",
    "from datetime import date, timedelta",
    "from typing import Any",
    "",
    "from ._common import _find_cow_row",
    "",
    "_SPECIES_NAMES: dict[str, dict[str, str]] = {",
    '    "cows": {"en": "Cattle / Cow", "fr": "Bovins / Vache", "ar": "الأبقار"},',
    '    "sheep": {"en": "Sheep", "fr": "Ovins / Mouton", "ar": "الأغنام"},',
    '    "chicken": {"en": "Chicken / Poultry", "fr": "Poulet / Volaille", "ar": "الدجاج / الدواجن"},',
    '    "camels": {"en": "Camel", "fr": "Chameau / Dromadaire", "ar": "الإبل / الجمل"},',
    '    "turkey": {"en": "Turkey", "fr": "Dinde", "ar": "الديك الرومي"},',
    '    "pigeons": {"en": "Pigeon", "fr": "Pigeon", "ar": "الحمام"},',
    '    "fish": {"en": "Fish / Aquaculture", "fr": "Poisson / Pisciculture", "ar": "الأسماك"},',
    "}",
    "",
    "",
    body,
]) + "\n"

# ---- suppression des blocs d'abord (ordre decreissant, indices 1-based stables) ----
for name, s, e in sorted(CHUNKS, key=lambda c: -c[1]):
    del lines[s - 1:e]
# repli des 3+ lignes blanches consecutives en 2
out, run = [], 0
for l in lines:
    if l.strip() == "":
        run += 1
        if run > 2:
            continue
    else:
        run = 0
    out.append(l)
lines = out

# ---- bloc imports d'origine (retrouve par contenu apres suppressions) ----
import_start = next(i for i, l in enumerate(lines) if l.startswith("from __future__ import"))
import_end = next(i for i, l in enumerate(lines) if l.startswith("from .diagnosis import")) + 1
rest = "\n".join(lines[:import_start] + lines[import_end:])
needed = {
    "re": re.search(r"\bre\.", rest) is not None,
    "sqlite3": re.search(r"(?<![\w])sqlite3\.", rest) is not None,
    "date": re.search(r"(?<![\w])date(?![\w])", rest) is not None,
    "timedelta": re.search(r"(?<![\w])timedelta(?![\w])", rest) is not None,
    "Any": re.search(r"(?<![\w])Any(?![\w])", rest) is not None,
}
print("stdlib encore utilisees dans health_analysis :",
      {k: v for k, v in needed.items() if v})

new_imports = ["from __future__ import annotations", ""]
if needed["re"]:
    new_imports.append("import re")
if needed["sqlite3"]:
    new_imports.append("import sqlite3")
dt = [x for x in ("date", "timedelta") if needed[x]]
if dt:
    new_imports.append(f"from datetime import {', '.join(dt)}")
if needed["Any"]:
    new_imports.append("from typing import Any")
new_imports += [
    "",
    "from ._common import _detect_lang, _find_cow_row, _render, _resolve_today",
    "from ._farm_context import _SPECIES_NAMES, _calc_age_str, _loc, _lookup_farm_context, _safe_one, _safe_rows",
    "from .diagnosis import _DISCLAIMERS, _engine, _engine_paths, _kb_query",
]
lines = lines[:import_start] + new_imports + lines[import_end:]
text = "\n".join(lines)

HA.write_text(text, encoding="utf-8")
FC.write_text(new_module, encoding="utf-8")
print(f"_farm_context.py ecrit ({new_module.count(chr(10))} lignes)")
print(f"health_analysis.py : {text.count(chr(10)) + 1} lignes")
