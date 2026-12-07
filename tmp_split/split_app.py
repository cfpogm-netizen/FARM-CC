# -*- coding: utf-8 -*-
"""Split webui/static/app.js into webui/static/app/*.js (behavior-preserving).

Pattern (same live-scope guarantee as the original single IIFE):
- app/core.js creates globalThis.AppCommon (AC) and registers its own names.
- every later file is a strict IIFE: it destructures the earlier-section names
  it uses from AC (stable values: functions / const), rewrites every FORWARD
  reference (name owned by a later file) to `AC.<name>`, and registers its own
  names on AC at the end of its load.
- mutable `let` state is never snapshotted: the owner section registers a live
  accessor (defineProperty get/set) and cross-section uses go through AC.<name>.

Load order = original definition order, so load-time statements see the same
bindings the original IIFE saw.
"""
import re
from pathlib import Path

STATIC = Path(r"D:\Progs\gestion_troupeau\server\webui\static")
OUT = STATIC / "app"
src = (STATIC / "app.js").read_text(encoding="utf-8")
lines = src.split("\n")
assert lines[0].startswith("/*"), lines[0]

# (file, start, end, const_names, let_names, desc)  1-based inclusive
SECTIONS = [
    ("core.js", 5, 61,
     ["GT", "ESC", "esc", "Raw", "raw", "val", "html", "t", "dual", "$", "$$",
      "loc", "parse", "fmt", "PHASE", "ALERT", "KIND"], [],
     "GT, gabarits HTML sûrs, formats, composants communs (GT.head/section/icon)"),
    ("icons.js", 63, 139, ["ICONS"], [], "Icônes SVG + GT.icon"),
    ("dialogs.js", 140, 354,
     ["SPIN_SVG", "CHECK_SVG", "swalTarget", "sleep", "nextFrame", "nextPaint",
      "hasSwal", "swalBase", "beginBtnSaving", "markBtnSaved", "endBtnSaving"],
     ["savingPopupOpen", "savingPopupToken", "saveIndTimer"],
     "SweetAlert2 : toast / alert / error + indicateur de sauvegarde animé"),
    ("forms.js", 356, 557,
     ["animalLists", "animalsOf", "fieldName", "fieldLabel", "labelText",
      "fieldOptions", "fieldKind", "fieldHTML"], [],
     "Formulaires (GT.form / GT.confirm) & cache des listes d'animaux"),
    ("printing.js", 558, 1045,
     ["PAPER_SIZES", "PRINT_PREF_KEY", "loadPrintPrefs", "savePrintPrefs",
      "base64Bytes", "backupTimestampName"],
     ["printResizeBound", "printKeyBound"],
     "Impression / aperçu / sauvegarde & dossiers (GT.printDoc, GT.saveFile, ...)"),
    ("tables.js", 1047, 1360,
     ["tableSortState", "ARABIC_DIGITS", "normalizeDigits", "localeGroupSep",
      "getMonthMap", "parseLocalizedDate", "parseNumericValue", "cellAtColumn",
      "extractCellSortValue", "isPinnedBottomRow", "tableSortKey",
      "sortTableElement", "defaultDirForColumn", "enhanceTables",
      "ensureTableObserver"],
     ["tableObserver", "tableSorting", "cachedMonths"],
     "Tri universel des tableaux (GT.enhanceTables)"),
    ("router.js", 1362, 1495,
     ["parseRoute", "unmountActive", "ensurePageLoading", "pageSkeleton",
      "beginPageLoad", "render"],
     ["renderToken", "activePage", "pageLoadSeq", "pageLoadDelay", "pageLoadHide"],
     "Routeur (#/...), transitions de pages, GT.refresh / GT.rerender"),
    ("nav.js", 1497, 1736,
     ["COW_SUB_ITEMS", "NAV_SECTIONS_KEY", "NAV_CLOSED_KEY", "getNavCollapsed",
      "saveNavCollapsed", "setGroupCollapsed", "currentNavTarget", "buildNavTree"],
     [],
     "Navigation latérale & barre de titre (GT.buildNav / GT.buildTitlebar)"),
    ("badges.js", 1737, 1839,
     ["scheduleReport", "observeTitlebar", "bindSearch"], ["reportTimer"],
     "Badges de notification, recherche, surveillance de la barre de titre"),
    ("events.js", 1840, 1964, [], ["pop"],
     "Événements délégués globaux (clic / infobulles)"),
    ("assistant.js", 1966, 3204,
     ["ASST_CONV_KEY", "ASST_CONV_MAX", "ASST_MSG_MAX", "assistantState",
      "assistantConversationTitle", "sortAssistantConversations",
      "activeAssistantConversation", "sanitizeAssistantMessages",
      "sanitizeAssistantConversation", "loadAssistantConversations",
      "saveAssistantConversations", "createAssistantConversation",
      "ensureAssistantConversation", "selectAssistantConversation",
      "newAssistantConversation", "assistantTitleFromText",
      "syncAssistantConversation", "renameAssistantConversation",
      "deleteAssistantConversation", "adviceKey", "recordAssistantAdvice",
      "refreshAssistantAdviceBadge", "openAdvicesInAssistant",
      "ensureAssistantDrawer", "buildAssistantChartHTML", "closeFsViewer",
      "openFsViewer", "openAssistantPrintDoc", "executeAssistantQuickAction",
      "applyAssistantEffects", "assistantHistoryHTML", "bindAssistantDecks",
      "renderAssistantDrawer", "sendAssistantMessage", "resolveAssistantPending"],
     [],
     "Assistant hors ligne : conversations, conseils, drawer, effets"),
    ("heartbeat.js", 3205, 3388,
     ["seenHeartbeatIds", "ensureHeartbeatStack", "showHeartbeatToast"],
     ["hbTimer"],
     "Phase 2 : heartbeat & interventions + GT.setLanguage"),
    ("theme.js", 3389, 3417, ["THEME_KEY"], [], "Thème clair / sombre"),
    ("startup.js", 3418, 3469, [], [], "Démarrage de l'application (GT.start)"),
]

# ---- coverage audit: every 2-space line in 5..3469 belongs to exactly one section ----
covered = [0] * (3470)
for _, s, e, *_ in SECTIONS:
    for i in range(s, e + 1):
        covered[i] += 1
bad = []
for i in range(5, 3470):
    l = lines[i - 1]
    if re.match(r"^  \S", l):
        if covered[i] != 1:
            bad.append((i, covered[i], l[:60]))
assert not bad, bad
print("coverage OK: all 2-space lines 5..3469 covered exactly once")

# ---- ownership map ----
owner = {}   # name -> (section_idx, is_let)
for idx, (_, _, _, consts, lets, _) in enumerate(SECTIONS):
    for n in consts:
        owner[n] = (idx, False)
    for n in lets:
        owner[n] = (idx, True)
assert len(owner) == sum(len(s[3]) + len(s[4]) for s in SECTIONS)

def bare_re(name):
    if name == "$$":
        return re.compile(r"(?<![\w$])\$\$(?![\w$])")
    if name == "$":
        return re.compile(r"(?<![\w$])\$(?![\w$])")
    return re.compile(r"(?<![\w$.'" + r"`])" + re.escape(name) + r"(?![\w$])")

report = []
# Ombres locales : un nom déclaré localement dans la section ne doit PAS être
# réécrit (ni en LHS de déclaration, ni dans le corps qui résout l'ombre).
# app.js ligne 1653 : `const activePage = currentNavTarget();` dans GT.buildNav
# ombrage le `let activePage` du routeur (ligne 1368) — les 2 occurrences du
# bloc nav restent nues et résolvent la const locale ; aucun lecteur cross-
# section du let du routeur n'existe, donc pas d'accesseur live nécessaire.
SKIP = {("nav.js", "activePage")}
OUT.mkdir(exist_ok=True)
for idx, (fname, s, e, consts, lets, desc) in enumerate(SECTIONS):
    text = "\n".join(lines[s - 1:e])
    destructure = []
    rewrites = {}          # name -> count (AC.name)
    for name, (j, is_let) in owner.items():
        if j == idx:
            continue
        if (fname, name) in SKIP:
            continue
        m = bare_re(name)
        cnt = len(m.findall(text))
        if not cnt:
            continue
        if is_let:
            rewrites[name] = cnt          # always via AC (live accessor in owner)
        elif j > idx:
            rewrites[name] = cnt          # forward reference -> AC.name
        else:
            destructure.append(name)      # earlier const -> load-time snapshot
    # apply rewrites: `$$` before `$`, longest names first
    text2 = text
    for name in sorted(rewrites, key=lambda n: -len(n)):
        m = bare_re(name)
        text2, n = m.subn("AC." + name, text2)
        assert n == rewrites[name], (fname, name, n, rewrites[name])
    for name in sorted(destructure):
        assert not rewrites.get(name)

    parts = [
        f"/* {desc} — extrait de app.js (comportement inchangé).",
        " * Noms partagés via globalThis.AppCommon (AC) ; ordre de chargement = ordre",
        " * de définition d'origine (app/core.js en premier).",
        " */",
        "(function () {",
        "  'use strict';",
    ]
    if fname == "core.js":
        parts.append("  globalThis.AppCommon = {};")
    parts.append("  const AC = globalThis.AppCommon;")
    parts.append("  if (!AC) return; // app/core.js non chargé")
    if destructure:
        parts.append(f"  const {{ {', '.join(sorted(destructure))} }} = AC;")
    parts.append("")
    parts.append(text2)
    if consts:
        parts.append("")
        parts.append("  Object.assign(AC, { " + ", ".join(consts) + " });")
    parts.append("})();")
    (OUT / fname).write_text("\n".join(parts) + "\n", encoding="utf-8")
    report.append((fname, sorted(destructure), rewrites))

# ---- live accessors for lets read from other sections ----
reader_sets = {rep[0]: rep[2] for rep in report}
for idx, (fname, s, e, consts, lets, _) in enumerate(SECTIONS):
    needed = [n for n in lets
              if any(n in reader_sets[other] for other in reader_sets if other != fname)]
    if not needed:
        continue
    p = OUT / fname
    t = p.read_text(encoding="utf-8")
    add = [f"  Object.defineProperty(AC, '{n}', {{ get() {{ return {n}; }}, set(v) {{ {n} = v; }}, configurable: true }});"
           for n in needed]
    t = t.replace("\n})();", "\n" + "\n".join(add) + "\n\n})();")
    p.write_text(t, encoding="utf-8")
    print(f"{fname}: live accessors for {needed}")

print("\n== destructure / rewrite report ==")
for fname, destr, rew in report:
    rd = ", ".join(f"{k}x{v}" for k, v in sorted(rew.items()))
    print(f"{fname:14s} destructure={destr}  rewrites=[{rd}]")
