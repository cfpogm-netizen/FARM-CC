"""Static contract tests for the web frontend modules.

These guard the wiring between ``app/*.js`` (extrait de ``app.js`` —
``app/core.js`` crée ``globalThis.AppCommon`` et possède les helpers ``GT``
partagés), ``pages/*.js`` (les pages, découpées par domaine — ``_shared.js``
expose les helpers de portée module comme ``PageCommon``) and
``modules/*.js`` (les pages multi-espèces — ``_shared.js`` expose leurs
helpers comme ``FarmModuleCommon``).
A missing export such as ``GT.head`` / ``GT.section`` makes every animal
section render the generic error view instead of its settings page.
"""
from __future__ import annotations

import re
from pathlib import Path

STATIC = Path(__file__).resolve().parent.parent / "webui" / "static"
APP_FILES = tuple("app/" + p.name for p in sorted((STATIC / "app").glob("*.js")))
PAGE_FILES = tuple("pages/" + p.name for p in sorted((STATIC / "pages").glob("*.js")))
FARM_MODULE_FILES = tuple("modules/" + p.name for p in sorted((STATIC / "modules").glob("*.js")))
SHARED_PAGE_HELPERS = "pages/_shared.js"
SHARED_FARM_HELPERS = "modules/_shared.js"


def _read(name: str) -> str:
    return (STATIC / name).read_text(encoding="utf-8")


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
    for name in list(APP_FILES) + list(PAGE_FILES) + list(FARM_MODULE_FILES):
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
    # Les pages déstructurent leurs helpers depuis PageCommon (pages/_shared.js)
    assert "globalThis.PageCommon" in shared
    for name in PAGE_FILES:
        if name == "pages/_shared.js":
            continue
        assert re.search(r"=\s*PageCommon", _read(name)), f"{name} doit utiliser PageCommon"


def test_every_page_still_registers_on_gt_pages():
    """Chaque page d'origine reste enregistrée sur GT.pages (routing #/name intact)."""
    registered = set()
    for name in PAGE_FILES:
        registered |= set(re.findall(r"\bP\.(\w+)\s*=", _read(name)))
    for key in ("dashboard", "herd", "animal", "repro", "milk", "health", "alerts",
                "costs", "tasks", "finance", "growth", "audit", "settings", "ration",
                "effectif", "pens", "genealogy", "reports", "about", "tools",
                "fodder", "data", "developer"):
        assert key in registered, f"page manquante sur GT.pages : {key}"


def test_every_gt_helper_used_by_farm_modules_exists():
    defined = _gt_definitions()
    used: set[str] = set()
    for name in FARM_MODULE_FILES:
        used |= set(re.findall(r"\bGT\.([A-Za-z_$][\w$]*)", _read(name)))
    missing = sorted(used - defined)
    assert not missing, f"modules/*.js use undefined GT helpers: {missing}"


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
    fodder = _read("pages/fodder.js")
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
    """Les résultats/analyse sont déplacés vers Coûts de production → Animaux,
    dans une barre d'onglets unique ferme / général / espèces / cultures / frais."""
    fodder = _read("pages/fodder.js")
    costs = _read("pages/finance_tasks.js")
    assert "'4. Résultats et analyse'" not in fodder
    assert "analysisView(d)" in fodder
    assert "data-cost-tab" in costs
    assert "data-cost-animal" not in costs
    assert "data-cost-scope" not in costs
    assert "data-go=\"#/costs/cows\"" in fodder
    assert "_allView(d)" in costs
    assert "_generalView(d)" in costs
    assert "_cowsView(d)" in costs
    assert "_speciesView(d, code)" in costs
    assert "_scopeView(d, kind)" in costs
    assert "P.fodder.analysisView(d.fodder)" in costs
    i18n = _read("i18n.js")
    assert "'Général': 'عام'" in i18n
    assert "تكاليف الإنتاج ← الحيوانات ← الأبقار" in i18n
