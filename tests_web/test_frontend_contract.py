"""Static contract tests for the web frontend modules.

These guard the wiring between ``app/*.js`` (extrait de ``app.js`` —
``app/core.js`` crée ``globalThis.AppCommon`` et possède les helpers ``GT``
partagés), ``shared/page_common.js`` (helpers de portée module — ``PageCommon``),
``shared/module_common.js`` (helpers multi-espèces — ``FarmModuleCommon``) and
``shared/blocks.js`` (blocs Lego), puis les ``sections/**/*.js`` qui portent les
pages et vues par domaine (pilotage, animals, crops, farm, extensions, system).
A missing export such as ``GT.head`` / ``GT.section`` makes every animal
section render the generic error view instead of its settings page.
"""
from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "frontend"
APP_FILES = tuple("app/" + p.name for p in sorted((STATIC / "app").glob("*.js")))
SECTION_FILES = tuple(
    p.relative_to(STATIC).as_posix()
    for p in sorted((STATIC / "sections").rglob("*.js"))
)
SHARED_PAGE_HELPERS = "shared/page_common.js"
SHARED_FARM_HELPERS = "shared/module_common.js"


def _read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


def _is_page_file(name: str) -> bool:
    return bool(re.search(r"\bP\.(\w+)\s*=", _read(name)))


PAGE_FILES = tuple(name for name in SECTION_FILES if _is_page_file(name))


def _object_keys(src: str, pattern: str) -> set[str]:
    """Top-level keys of object literals matched by ``pattern`` (one nesting level)."""
    keys: set[str] = set()
    for body in re.findall(pattern, src):
        for part in re.split(r",(?![^{\[]*[}\]])", body):
            part = part.strip()
            if not part:
                continue
            m = re.match(r"([A-Za-z_$][\w$]*)\s*[:=]", part)
            if m:
                keys.add(m.group(1))
            elif re.fullmatch(r"[A-Za-z_$][\w$]*", part):
                keys.add(part)
    return keys


def _gt_definitions() -> set[str]:
    names: set[str] = set()
    for name in list(APP_FILES) + list(SECTION_FILES) + [SHARED_PAGE_HELPERS, SHARED_FARM_HELPERS]:
        src = _read(name)
        names |= set(re.findall(r"\bGT\.([A-Za-z_$][\w$]*)\s*=", src))
        names |= _object_keys(src, r"Object\.assign\(GT,\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}\)")
        names |= _object_keys(src, r"window\.GT\s*=\s*\{([^{}]*(?:\{[^{}]*\}[^{}]*)*)\}")
    return names


def test_shared_page_helpers_are_exported():
    app = _read("app/core.js")
    assert re.search(r"\bGT\.head\s*=", app), "GT.head must be defined in app/core.js"
    assert re.search(r"\bGT\.section\s*=", app), "GT.section must be defined in app/core.js"


def test_pages_reuse_shared_helpers():
    shared = _read(SHARED_PAGE_HELPERS)
    assert re.search(r"\bconst\s+head\s*=\s*GT\.head\b", shared)
    assert re.search(r"\bconst\s+section\s*=\s*GT\.section\b", shared)
    # Les pages déstructurent leurs helpers depuis PageCommon ou FarmModuleCommon.
    assert "globalThis.PageCommon" in shared
    for name in PAGE_FILES:
        src = _read(name)
        assert ("PageCommon" in src) or ("FarmModuleCommon" in src), (
            f"{name} doit utiliser PageCommon ou FarmModuleCommon"
        )


def test_every_page_still_registers_on_gt_pages():
    """Chaque page d'origine reste enregistrée sur GT.pages (routing #/name intact)."""
    registered = set()
    for name in SECTION_FILES:
        registered |= set(re.findall(r"\bP\.(\w+)\s*=", _read(name)))
    for key in ("dashboard", "herd", "animal", "repro", "milk", "health", "alerts",
                "costs", "tasks", "finance", "growth", "audit", "settings", "ration",
                "effectif", "pens", "genealogy", "reports", "about", "tools",
                "fodder", "data", "developer"):
        assert key in registered, f"page manquante sur GT.pages : {key}"


def test_every_gt_helper_used_by_farm_modules_exists():
    defined = _gt_definitions()
    used: set[str] = set()
    for name in SECTION_FILES:
        used |= set(re.findall(r"\bGT\.([A-Za-z_$][\w$]*)", _read(name)))
    missing = sorted(used - defined)
    assert not missing, f"sections/**/*.js use undefined GT helpers: {missing}"


def test_animal_settings_has_the_five_required_sections():
    src = _read(SHARED_FARM_HELPERS)
    block = re.search(r"const\s+SP_SETTINGS_TABS\s*=\s*\[(.*?)\];", src, re.S)
    assert block, "SP_SETTINGS_TABS must be declared"
    tabs = re.findall(r"\['([a-z_]+)'\s*,", block.group(1))
    assert tabs == ["general", "alerts", "production", "rations", "health_rules"]


def test_global_settings_does_not_hold_species_sections():
    pages = _read(SHARED_PAGE_HELPERS)  # SETTINGS_TABS est de portée module (ex-pages.js)
    block = re.search(r"const\s+SETTINGS_TABS\s*=\s*\[(.*?)\];", pages, re.S)
    assert block, "SETTINGS_TABS must be declared"
    tabs = re.findall(r"\['([a-z_]+)'\s*,", block.group(1))
    assert not ({"general", "alerts", "milk", "ration", "phase-rules"} & set(tabs))
    assert "animals" in tabs and "crops" in tabs


def test_fodder_estimate_tab_is_wired():
    """Le 5e onglet Fourrages expose l'estimateur, ses 3 sous-onglets et l'i18n arabe."""
    fodder = _read("sections/animals/fodder.js")
    assert "'5. Estimation des besoins du troupeau'" in fodder
    assert "estRenderTab" in fodder
    assert "data-est-tab" in fodder
    assert "data-est-herd" in fodder
    assert "data-est-ration" in fodder
    assert "data-est-sync" in fodder
    i18n = _read("i18n.js")
    assert "تقدير احتياجات القطيع من الأعلاف" in i18n
    assert "Synchroniser depuis la base" in i18n


def test_costs_page_exposes_animal_results_tabs():
    """Les résultats/analyse sont unifiés sous Gestion financière (#/finance & #/costs)
    avec onglets principaux + sous-onglets ferme / général / espèces / cultures / frais."""
    fodder = _read("sections/animals/fodder.js")
    costs = _read("sections/farm/Financial management/frontend/costs_view.js")
    finance = _read("sections/farm/Financial management/frontend/finance_view.js")
    assert "'4. Résultats et analyse'" not in fodder
    assert "analysisView(d)" in fodder
    assert "data-cost-tab" in costs
    assert "data-cost-animal" not in costs
    assert "data-cost-scope" not in costs
    assert "data-fm-tab" in finance
    assert "data-go=\"#/costs/cows\"" in fodder
    assert "_allView(d)" in costs
    assert "_generalView(d)" in costs
    assert "_cowsView(d)" in costs
    assert "_speciesView(d, code)" in costs
    assert "_scopeView(d, kind)" in costs
    i18n = _read("i18n.js")
    assert "'Général': 'عام'" in i18n
    assert "تكاليف الإنتاج ← الحيوانات ← الأبقار" in i18n
    assert "'Gestion financière': 'الإدارة المالية'" in i18n

