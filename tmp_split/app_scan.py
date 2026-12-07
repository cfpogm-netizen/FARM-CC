# -*- coding: utf-8 -*-
import re, pathlib
src = pathlib.Path("D:/Progs/gestion_troupeau/server/webui/static/app.js").read_text(encoding="utf-8").split("\n")
print("total lines:", len(src))
for i, l in enumerate(src, 1):
    s = l.strip()
    # top-level (2-space indent inside the IIFE) declarations
    if re.match(r"^  (function|const|let|var)\s", l) or re.match(r"^  function ", l):
        m = re.match(r"^  (?:function (\w+)|const (\w+)|let (\w+)|var (\w+))", l)
        name = next(g for g in m.groups() if g)
        kind = "fn " if l.startswith("  function") else "const/let"
        print(f"{i:5d} {kind} {name}")
