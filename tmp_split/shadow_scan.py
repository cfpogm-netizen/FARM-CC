# -*- coding: utf-8 -*-
"""Chasse les déclarations locales (const/let/var/fonction/paramètres) dans
chaque section de app.js qui ombragent (shadowent) un nom possédé par une
AUTRE section. Ces ombres sont le piège de la réécriture AC.name : la LHS
d'une déclaration locale ne doit jamais être réécrite, ni les usages qui
résolvent localement l'ombre.

Sortie : lignes « file: local 'name' ligne X (propriété de section Y) » — à
vérifier à la main occurrence par occurrence avant de rejouer le splitter.
"""
import ast
import re
from pathlib import Path

ROOT = Path(r"D:\Progs\gestion_troupeau\server")
tree = ast.parse((ROOT / "tmp_split" / "split_app.py").read_text(encoding="utf-8"))
SECTIONS = None
for node in ast.walk(tree):
    if isinstance(node, ast.Assign):
        for t in node.targets:
            if getattr(t, "id", "") == "SECTIONS":
                SECTIONS = ast.literal_eval(node.value)
assert SECTIONS, "SECTIONS pas trouvées dans split_app.py"

app = (ROOT / "webui" / "static" / "app.js").read_text(encoding="utf-8").split("\n")
owner = {}
for idx, s in enumerate(SECTIONS):
    for n in s[3] + s[4]:
        owner[n] = idx

for idx, (fname, a, b, consts, lets, desc) in enumerate(SECTIONS):
    local = {}   # nom -> première ligne (1-based dans app.js)
    for i in range(a, b + 1):
        line = app[i - 1]
        for m in re.finditer(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)", line):
            local.setdefault(m.group(1), i)
        for m in re.finditer(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(", line):
            local.setdefault(m.group(1), i)
        for m in re.finditer(r"\(([^()]*)\)\s*=>", line):
            for p in m.group(1).split(","):
                p = p.strip()
                p = re.sub(r"^(\.\.\.|\w+:)", "", p)      # rest param / défaut
                if re.fullmatch(r"[A-Za-z_$][\w$]*", p or ""):
                    local.setdefault(p, i)
    flagged = [n for n in sorted(local) if n in owner and owner[n] != idx]
    for n in flagged:
        own = SECTIONS[owner[n]][0]
        print(f"{fname}: local '{n}' ligne {local[n]} (possédé par {own})")
    if not flagged:
        pass
print("-- fin --")
