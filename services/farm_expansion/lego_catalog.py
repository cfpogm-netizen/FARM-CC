"""Catalogue Lego & modèles de départ vierges (blocs réutilisables, thèmes & panneaux).

Définit les types de blocs de construction (``templates``, ``pages``, ``sections``,
``widgets``, ``calculation_panels``, ``charts``, ``tables``, ``forms``, ``addons``),
amorce leurs modèles vides ainsi que les références vers ``Addons/_templates/``
(``animated_widget``, ``function_panel``, ``themes/glass``, ``themes/_theme_starter``)
et gère la composition de blocs par page (``lego_page_blocks``).

Zéro import Qt ; requêtes SQL paramétrées uniquement.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from ._base import _slugify

LEGO_BLOCK_TYPES: tuple[dict[str, Any], ...] = (
    {
        "code": "templates",
        "name_fr": "Modèles",
        "name_ar": "القوالب",
        "description_fr": "Modèles de départ vierges et thèmes réutilisables (dont glass).",
        "description_ar": "قوالب البداية الفارغة والسمات القابلة لإعادة الاستخدام.",
        "supports_animation": 1,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"category": "starter", "empty_first": True},
        "sort_order": 10,
    },
    {
        "code": "pages",
        "name_fr": "Pages",
        "name_ar": "الصفحات",
        "description_fr": "Coquilles de pages vierges composables à partir de sections et blocs.",
        "description_ar": "صفحات فارغة قابلة للتركيب من الأقسام والعناصر.",
        "supports_animation": 1,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"layout": "stack", "sections": []},
        "sort_order": 20,
    },
    {
        "code": "sections",
        "name_fr": "Sections",
        "name_ar": "الأقسام",
        "description_fr": "Sections modulaires vides pour découper une page sans la surcharger.",
        "description_ar": "أقسام معيارية فارغة لتنظيم الصفحة دون ازدحام.",
        "supports_animation": 0,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"collapsible": True, "blocks": []},
        "sort_order": 30,
    },
    {
        "code": "widgets",
        "name_fr": "Widgets",
        "name_ar": "الأدوات",
        "description_fr": "Widgets compacts et animés (style Android TV / mobile) avec emplacements vides.",
        "description_ar": "أدوات مدمجة ومتحركة مع فتحات فارغة جاهزة للتخصيص.",
        "supports_animation": 1,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"animated": True, "focusable": True, "slots": ["header", "body", "footer"]},
        "sort_order": 40,
    },
    {
        "code": "calculation_panels",
        "name_fr": "Panneaux de calcul",
        "name_ar": "لوحات الحساب",
        "description_fr": "Panneaux fonctionnels dynamiques et responsifs pour pages existantes.",
        "description_ar": "لوحات وظائف وحساب ديناميكية متجاوبة للصفحات الحالية.",
        "supports_animation": 1,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"slot_container": ".gt-fn-slots", "no_overlap": True, "inputs": [], "outputs": []},
        "sort_order": 50,
    },
    {
        "code": "charts",
        "name_fr": "Graphiques",
        "name_ar": "الرسوم البيانية",
        "description_fr": "Conteneurs de courbes, barres et anneaux vides prêts à alimenter.",
        "description_ar": "حاويات رسوم بيانية فارغة جاهزة لربط البيانات.",
        "supports_animation": 1,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"chart_type": "line", "smooth": True, "series": []},
        "sort_order": 60,
    },
    {
        "code": "tables",
        "name_fr": "Tableaux",
        "name_ar": "الجداول",
        "description_fr": "Tableaux triables/filtrables démarrant avec colonnes et lignes vides.",
        "description_ar": "جداول قابلة للفرز تبدأ بأعمدة وصفوف فارغة.",
        "supports_animation": 0,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"columns": [], "rows": [], "sortable": True},
        "sort_order": 70,
    },
    {
        "code": "forms",
        "name_fr": "Formulaires",
        "name_ar": "النماذج",
        "description_fr": "Formulaires déclaratifs vierges à champs modulables et validation.",
        "description_ar": "نماذج فارغة بحقول معيارية قابلة للتوسيع.",
        "supports_animation": 0,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"fields": [], "submit_action": ""},
        "sort_order": 80,
    },
    {
        "code": "addons",
        "name_fr": "Addons",
        "name_ar": "الإضافات",
        "description_fr": "Extensions isolées (page dédiée, widget tableau de bord ou panneau page).",
        "description_ar": "إضافات معزولة لصفحة مستقلة أو أداة أو لوحة صفحة.",
        "supports_animation": 1,
        "supports_theme": 1,
        "supports_responsive_slot": 1,
        "default_config": {"permissions": ["read_farm"], "slots": []},
        "sort_order": 90,
    },
)

LEGO_BLOCK_TYPE_KEYS: tuple[str, ...] = tuple(b["code"] for b in LEGO_BLOCK_TYPES)

LEGO_EMPTY_STARTERS: tuple[dict[str, Any], ...] = (
    {
        "template_key": "empty_template",
        "block_type": "templates",
        "name_fr": "Modèle vierge",
        "name_ar": "قالب فارغ",
        "description_fr": "Point de départ minimal vide pour composer un bloc ou thème.",
        "description_ar": "نقطة بداية فارغة لبناء قالب جديد.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "none",
        "slot_mode": "responsive_flow",
        "source_path": "",
        "schema": {"slots": [], "tokens": {}},
        "default_props": {"title": "", "subtitle": ""},
        "sort_order": 10,
    },
    {
        "template_key": "theme_glass",
        "block_type": "templates",
        "name_fr": "Thème Verre (Glass)",
        "name_ar": "سمة الزجاج (Glass)",
        "description_fr": "Thème translucide clair/sombre rangé dans Addons/_templates/themes/glass.",
        "description_ar": "سمة زجاجية متوافقة مع الوضعين الفاتح والداكن.",
        "is_empty_starter": 1,
        "theme": "glass",
        "animation_mode": "smooth_focus",
        "slot_mode": "theme_tokens",
        "source_path": "Addons/_templates/themes/glass",
        "schema": {
            "category": "theme",
            "css_class": "is-theme-glass",
            "supports_light_dark": True,
            "migrated_from": "Addons/widget_template_1",
        },
        "default_props": {"theme": "glass"},
        "sort_order": 12,
    },
    {
        "template_key": "theme_starter",
        "block_type": "templates",
        "name_fr": "Modèle vierge de thème",
        "name_ar": "قالب سمة فارغ",
        "description_fr": "Gabarit vide de thème compatible clair/sombre (Addons/_templates/themes/_theme_starter).",
        "description_ar": "قالب سمة فارغ متوافق مع الوضعين الفاتح والداكن.",
        "is_empty_starter": 1,
        "theme": "custom",
        "animation_mode": "none",
        "slot_mode": "theme_tokens",
        "source_path": "Addons/_templates/themes/_theme_starter",
        "schema": {"category": "theme", "css_class": "is-theme-custom", "supports_light_dark": True, "tokens": {}},
        "default_props": {"theme": "custom"},
        "sort_order": 14,
    },
    {
        "template_key": "empty_page",
        "block_type": "pages",
        "name_fr": "Page vierge",
        "name_ar": "صفحة فارغة",
        "description_fr": "Page vide sans contenu prérempli prête à recevoir des sections Lego.",
        "description_ar": "صفحة فارغة جاهزة لإضافة الأقسام والعناصر.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "page_enter",
        "slot_mode": "responsive_flow",
        "source_path": "",
        "schema": {"sections": [], "toolbar": []},
        "default_props": {"title": "", "subtitle": "", "sections": []},
        "sort_order": 20,
    },
    {
        "template_key": "empty_section",
        "block_type": "sections",
        "name_fr": "Section vierge",
        "name_ar": "قسم فارغ",
        "description_fr": "Section vide avec en-tête et corps extensibles.",
        "description_ar": "قسم فارغ قابل للتوسيع.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "none",
        "slot_mode": "responsive_flow",
        "source_path": "",
        "schema": {"slots": ["head", "body", "foot"], "items": []},
        "default_props": {"title": "", "collapsible": True, "items": []},
        "sort_order": 30,
    },
    {
        "template_key": "empty_widget",
        "block_type": "widgets",
        "name_fr": "Widget vierge",
        "name_ar": "أداة فارغة",
        "description_fr": "Carte widget vide sans métriques pré-codées.",
        "description_ar": "بطاقة أداة فارغة جاهزة للتخصيص.",
        "is_empty_starter": 1,
        "theme": "glass",
        "animation_mode": "smooth_focus",
        "slot_mode": "responsive_grid",
        "source_path": "",
        "schema": {"slots": ["header", "body", "footer"], "metrics": []},
        "default_props": {"title": "", "metrics": []},
        "sort_order": 40,
    },
    {
        "template_key": "animated_widget",
        "block_type": "widgets",
        "name_fr": "Widget animé vierge (TV / Mobile)",
        "name_ar": "أداة متحركة فارغة",
        "description_fr": "Modèle de widget animé à entrée fluide, focus/hover et emplacements vides.",
        "description_ar": "قالب أداة متحركة سلسة بفتحات فارغة ودعم تقليل الحركة.",
        "is_empty_starter": 1,
        "theme": "glass",
        "animation_mode": "android_tv_focus",
        "slot_mode": "responsive_grid",
        "source_path": "Addons/_templates/widgets/animated_widget",
        "schema": {
            "slots": ["header", "body", "footer"],
            "animated": True,
            "focusable": True,
            "prefers_reduced_motion": True,
        },
        "default_props": {"theme": "glass", "animated": True, "focusable": True, "metrics": []},
        "sort_order": 42,
    },
    {
        "template_key": "empty_calculation_panel",
        "block_type": "calculation_panels",
        "name_fr": "Panneau de calcul vierge",
        "name_ar": "لوحة حساب فارغة",
        "description_fr": "Conteneur vide pour calculs dynamiques sans chevauchement.",
        "description_ar": "حاوية فارغة للحسابات الديناميكية دون تداخل.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "smooth_reveal",
        "slot_mode": "auto_adapt_container",
        "source_path": "",
        "schema": {"inputs": [], "outputs": [], "slots": ["body", "foot"]},
        "default_props": {"inputs": [], "outputs": [], "compact": False},
        "sort_order": 50,
    },
    {
        "template_key": "function_panel",
        "block_type": "calculation_panels",
        "name_fr": "Panneau fonctionnel dynamique (Auto-adaptatif)",
        "name_ar": "لوحة وظائف ديناميكية متكيفة",
        "description_fr": "Panneau responsive (.gt-fn-slots / .gt-fn-panel) qui s'adapte sans écraser la page hôte.",
        "description_ar": "لوحة متجاوبة تتكيف تلقائياً داخل الصفحة الحالية دون تشويه العناصر.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "smooth_reveal",
        "slot_mode": "auto_adapt_container",
        "source_path": "Addons/_templates/panels/function_panel",
        "schema": {
            "container_class": "gt-fn-slots",
            "panel_class": "gt-fn-panel",
            "slots": ["actions", "body", "foot"],
            "no_overlap": True,
        },
        "default_props": {"theme": "surface", "collapsible": True, "compact": False},
        "sort_order": 52,
    },
    {
        "template_key": "empty_chart",
        "block_type": "charts",
        "name_fr": "Graphique vierge",
        "name_ar": "رسم بياني فارغ",
        "description_fr": "Emplacement graphique vide prêt pour courbes, barres ou anneaux.",
        "description_ar": "قالب رسم بياني فارغ للخطوط أو الأعمدة أو الحلقات.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "smooth_reveal",
        "slot_mode": "responsive_flow",
        "source_path": "",
        "schema": {"chart_type": "line", "labels": [], "series": []},
        "default_props": {"chart_type": "line", "labels": [], "series": []},
        "sort_order": 60,
    },
    {
        "template_key": "empty_table",
        "block_type": "tables",
        "name_fr": "Tableau vierge",
        "name_ar": "جدول فارغ",
        "description_fr": "Tableau vide à colonnes et filtres déclaratifs.",
        "description_ar": "جدول فارغ بأعمدة وفلاتر قابلة للتعريف.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "none",
        "slot_mode": "responsive_flow",
        "source_path": "",
        "schema": {"columns": [], "rows": [], "sortable": True},
        "default_props": {"columns": [], "rows": []},
        "sort_order": 70,
    },
    {
        "template_key": "empty_form",
        "block_type": "forms",
        "name_fr": "Formulaire vierge",
        "name_ar": "نموذج فارغ",
        "description_fr": "Formulaire vide sans champs figés.",
        "description_ar": "نموذج إدخال فارغ جاهز لإضافة الحقول.",
        "is_empty_starter": 1,
        "theme": "surface",
        "animation_mode": "none",
        "slot_mode": "responsive_flow",
        "source_path": "",
        "schema": {"fields": [], "actions": []},
        "default_props": {"fields": []},
        "sort_order": 80,
    },
    {
        "template_key": "empty_addon",
        "block_type": "addons",
        "name_fr": "Addon vierge",
        "name_ar": "إضافة فارغة",
        "description_fr": "Structure minimale d'extension prête à être personnalisée.",
        "description_ar": "هيكل إضافة فارغ جاهز للتخصيص.",
        "is_empty_starter": 1,
        "theme": "glass",
        "animation_mode": "smooth_focus",
        "slot_mode": "responsive_flow",
        "source_path": "Addons/_templates",
        "schema": {"slots": [], "permissions": ["read_farm"]},
        "default_props": {"slots": [], "enabled": False},
        "sort_order": 90,
    },
)

_DEFAULT_EMPTY_KEY_BY_TYPE: dict[str, str] = {
    "templates": "empty_template",
    "pages": "empty_page",
    "sections": "empty_section",
    "widgets": "empty_widget",
    "calculation_panels": "empty_calculation_panel",
    "charts": "empty_chart",
    "tables": "empty_table",
    "forms": "empty_form",
    "addons": "empty_addon",
}


def _parse_json_obj(raw: Any, fallback: dict[str, Any] | None = None) -> dict[str, Any]:
    base = dict(fallback or {})
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                return loaded
        except Exception:  # noqa: BLE001
            return base
    return base


def _row_to_block_type(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["supports_animation"] = bool(int(d.get("supports_animation") or 0))
    d["supports_theme"] = bool(int(d.get("supports_theme") or 0))
    d["supports_responsive_slot"] = bool(int(d.get("supports_responsive_slot") or 0))
    d["default_config"] = _parse_json_obj(d.pop("default_config_json", "{}"), {})
    return d


def _row_to_template(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["is_empty_starter"] = bool(int(d.get("is_empty_starter") or 0))
    d["is_system"] = bool(int(d.get("is_system") or 0))
    d["enabled"] = bool(int(d.get("enabled") or 0))
    d["schema"] = _parse_json_obj(d.pop("schema_json", "{}"), {})
    d["default_props"] = _parse_json_obj(d.pop("default_props_json", "{}"), {})
    return d


def _row_to_page_block(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["visible"] = bool(int(d.get("visible") or 0))
    d["props"] = _parse_json_obj(d.pop("props_json", "{}"), {})
    d["config"] = _parse_json_obj(d.pop("config_json", "{}"), {})
    return d


def seed_lego_catalog(db, *, commit: bool = False) -> dict[str, Any]:
    """Idempotently seed all 9 Lego building-block types and empty starter templates."""
    con = db.con
    types_seeded = 0
    templates_seeded = 0

    for bt in LEGO_BLOCK_TYPES:
        con.execute(
            """INSERT INTO lego_block_types(
                code, name_fr, name_ar, description_fr, description_ar,
                supports_animation, supports_theme, supports_responsive_slot,
                default_config_json, sort_order
            ) VALUES(?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(code) DO UPDATE SET
                name_fr=excluded.name_fr,
                name_ar=excluded.name_ar,
                description_fr=excluded.description_fr,
                description_ar=excluded.description_ar,
                supports_animation=excluded.supports_animation,
                supports_theme=excluded.supports_theme,
                supports_responsive_slot=excluded.supports_responsive_slot,
                default_config_json=excluded.default_config_json,
                sort_order=excluded.sort_order""",
            (
                bt["code"],
                bt["name_fr"],
                bt["name_ar"],
                bt.get("description_fr") or "",
                bt.get("description_ar") or "",
                int(bt.get("supports_animation") or 0),
                int(bt.get("supports_theme") or 0),
                int(bt.get("supports_responsive_slot") or 0),
                json.dumps(bt.get("default_config") or {}, ensure_ascii=False),
                int(bt.get("sort_order") or 50),
            ),
        )
        types_seeded += 1

    for tpl in LEGO_EMPTY_STARTERS:
        cur = con.execute(
            """INSERT INTO lego_templates(
                template_key, block_type, name_fr, name_ar, description_fr, description_ar,
                is_empty_starter, is_system, theme, animation_mode, slot_mode, source_path,
                schema_json, default_props_json, enabled, sort_order
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(template_key) DO NOTHING""",
            (
                tpl["template_key"],
                tpl["block_type"],
                tpl["name_fr"],
                tpl["name_ar"],
                tpl.get("description_fr") or "",
                tpl.get("description_ar") or "",
                int(tpl.get("is_empty_starter", 1)),
                1,
                str(tpl.get("theme") or "surface"),
                str(tpl.get("animation_mode") or "none"),
                str(tpl.get("slot_mode") or "responsive_flow"),
                str(tpl.get("source_path") or ""),
                json.dumps(tpl.get("schema") or {}, ensure_ascii=False),
                json.dumps(tpl.get("default_props") or {}, ensure_ascii=False),
                1,
                int(tpl.get("sort_order") or 50),
            ),
        )
        if cur.rowcount:
            templates_seeded += 1

    if commit:
        con.commit()
    return {"block_types": types_seeded, "templates_added": templates_seeded}


def list_lego_block_types(db) -> list[dict[str, Any]]:
    rows = db.con.execute(
        "SELECT * FROM lego_block_types ORDER BY sort_order, code"
    ).fetchall()
    return [_row_to_block_type(r) for r in rows]


def list_lego_templates(
    db, block_type: str = "", *, include_disabled: bool = False
) -> list[dict[str, Any]]:
    bt = str(block_type or "").strip().lower()
    if bt and bt not in LEGO_BLOCK_TYPE_KEYS:
        raise ValueError(f"Type de bloc Lego inconnu : {bt}")
    sql = "SELECT * FROM lego_templates WHERE 1=1"
    params: list[Any] = []
    if bt:
        sql += " AND block_type=?"
        params.append(bt)
    if not include_disabled:
        sql += " AND enabled=1"
    sql += " ORDER BY sort_order, id"
    rows = db.con.execute(sql, params).fetchall()
    return [_row_to_template(r) for r in rows]


def save_lego_template(db, data: dict[str, Any]) -> dict[str, Any]:
    d = dict(data or {})
    bt = str(d.get("block_type") or "").strip().lower()
    if bt not in LEGO_BLOCK_TYPE_KEYS:
        raise ValueError(f"Type de bloc Lego invalide : {bt or '(vide)'}")
    raw_key = str(d.get("template_key") or d.get("name_fr") or "").strip()
    if not raw_key:
        raise ValueError("L'identifiant (template_key) du modèle est obligatoire.")
    tkey = _slugify(raw_key, fallback="tpl").replace("-", "_")
    name_fr = str(d.get("name_fr") or tkey).strip()
    name_ar = str(d.get("name_ar") or name_fr).strip()
    desc_fr = str(d.get("description_fr") or "").strip()
    desc_ar = str(d.get("description_ar") or desc_fr).strip()
    theme = str(d.get("theme") or "surface").strip().lower() or "surface"
    animation_mode = str(d.get("animation_mode") or "none").strip() or "none"
    slot_mode = str(d.get("slot_mode") or "responsive_flow").strip() or "responsive_flow"
    source_path = str(d.get("source_path") or "").strip()
    schema_obj = _parse_json_obj(d.get("schema") if "schema" in d else d.get("schema_json"), {})
    props_obj = _parse_json_obj(
        d.get("default_props") if "default_props" in d else d.get("default_props_json"), {}
    )
    is_empty = 1 if d.get("is_empty_starter", True) else 0
    enabled = 1 if d.get("enabled", True) else 0
    sort_order = int(d.get("sort_order") or 100)

    con = db.con
    con.execute(
        """INSERT INTO lego_templates(
            template_key, block_type, name_fr, name_ar, description_fr, description_ar,
            is_empty_starter, is_system, theme, animation_mode, slot_mode, source_path,
            schema_json, default_props_json, enabled, sort_order, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(template_key) DO UPDATE SET
            block_type=excluded.block_type,
            name_fr=excluded.name_fr,
            name_ar=excluded.name_ar,
            description_fr=excluded.description_fr,
            description_ar=excluded.description_ar,
            is_empty_starter=excluded.is_empty_starter,
            theme=excluded.theme,
            animation_mode=excluded.animation_mode,
            slot_mode=excluded.slot_mode,
            source_path=excluded.source_path,
            schema_json=excluded.schema_json,
            default_props_json=excluded.default_props_json,
            enabled=excluded.enabled,
            sort_order=excluded.sort_order,
            updated_at=CURRENT_TIMESTAMP""",
        (
            tkey,
            bt,
            name_fr,
            name_ar,
            desc_fr,
            desc_ar,
            is_empty,
            0,
            theme,
            animation_mode,
            slot_mode,
            source_path,
            json.dumps(schema_obj, ensure_ascii=False),
            json.dumps(props_obj, ensure_ascii=False),
            enabled,
            sort_order,
        ),
    )
    con.commit()
    row = con.execute("SELECT * FROM lego_templates WHERE template_key=?", (tkey,)).fetchone()
    return _row_to_template(row)


def list_lego_page_blocks(
    db, page_route: str = "", *, include_hidden: bool = False
) -> list[dict[str, Any]]:
    route = str(page_route or "").strip().lower().lstrip("#/")
    sql = "SELECT * FROM lego_page_blocks WHERE 1=1"
    params: list[Any] = []
    if route:
        sql += " AND page_route=?"
        params.append(route)
    if not include_hidden:
        sql += " AND visible=1"
    sql += " ORDER BY page_route, sort_order, id"
    rows = db.con.execute(sql, params).fetchall()
    return [_row_to_page_block(r) for r in rows]


def save_lego_page_block(db, data: dict[str, Any]) -> dict[str, Any]:
    d = dict(data or {})
    route = str(d.get("page_route") or "").strip().lower().lstrip("#/")
    if not route:
        raise ValueError("La route cible (page_route) est obligatoire.")
    bt = str(d.get("block_type") or "widgets").strip().lower()
    if bt not in LEGO_BLOCK_TYPE_KEYS:
        raise ValueError(f"Type de bloc Lego invalide : {bt}")
    tpl_key = str(d.get("template_key") or _DEFAULT_EMPTY_KEY_BY_TYPE.get(bt, "empty_template")).strip()
    con = db.con
    tpl_row = con.execute(
        "SELECT * FROM lego_templates WHERE template_key=?", (tpl_key,)
    ).fetchone()
    if tpl_row is None:
        raise ValueError(f"Modèle Lego introuvable : {tpl_key}")
    raw_bkey = str(d.get("block_key") or f"{bt}_{route.replace('/', '_')}").strip()
    block_key = _slugify(raw_bkey, fallback="block").replace("-", "_")
    section_key = str(d.get("section_key") or "main").strip() or "main"
    title_fr = str(d.get("title_fr") or tpl_row["name_fr"] or block_key).strip()
    title_ar = str(d.get("title_ar") or tpl_row["name_ar"] or title_fr).strip()
    theme = str(d.get("theme") or tpl_row["theme"] or "surface").strip().lower()
    animation_mode = str(d.get("animation_mode") or tpl_row["animation_mode"] or "none").strip()
    layout_slot = str(d.get("layout_slot") or "flow").strip() or "flow"
    props_obj = _parse_json_obj(d.get("props") if "props" in d else d.get("props_json"), {})
    config_obj = _parse_json_obj(d.get("config") if "config" in d else d.get("config_json"), {})
    sort_order = int(d.get("sort_order") or 100)
    visible = 1 if d.get("visible", True) else 0
    created_by = str(d.get("created_by") or "user").strip() or "user"

    con.execute(
        """INSERT INTO lego_page_blocks(
            page_route, section_key, block_key, block_type, template_key,
            title_fr, title_ar, theme, animation_mode, layout_slot,
            props_json, config_json, sort_order, visible, created_by, updated_at
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,CURRENT_TIMESTAMP)
        ON CONFLICT(page_route, block_key) DO UPDATE SET
            section_key=excluded.section_key,
            block_type=excluded.block_type,
            template_key=excluded.template_key,
            title_fr=excluded.title_fr,
            title_ar=excluded.title_ar,
            theme=excluded.theme,
            animation_mode=excluded.animation_mode,
            layout_slot=excluded.layout_slot,
            props_json=excluded.props_json,
            config_json=excluded.config_json,
            sort_order=excluded.sort_order,
            visible=excluded.visible,
            updated_at=CURRENT_TIMESTAMP""",
        (
            route,
            section_key,
            block_key,
            bt,
            tpl_key,
            title_fr,
            title_ar,
            theme,
            animation_mode,
            layout_slot,
            json.dumps(props_obj, ensure_ascii=False),
            json.dumps(config_obj, ensure_ascii=False),
            sort_order,
            visible,
            created_by,
        ),
    )
    con.commit()
    row = con.execute(
        "SELECT * FROM lego_page_blocks WHERE page_route=? AND block_key=?",
        (route, block_key),
    ).fetchone()
    return _row_to_page_block(row)


def delete_lego_page_block(db, block_id_or_key: int | str, page_route: str = "") -> bool:
    con = db.con
    if isinstance(block_id_or_key, int) or str(block_id_or_key or "").strip().isdigit():
        cur = con.execute("DELETE FROM lego_page_blocks WHERE id=?", (int(block_id_or_key),))
        con.commit()
        return cur.rowcount > 0
    bkey = str(block_id_or_key or "").strip()
    route = str(page_route or "").strip().lower().lstrip("#/")
    if not bkey or not route:
        raise ValueError("Identifiant de bloc et route cible requis.")
    cur = con.execute(
        "DELETE FROM lego_page_blocks WHERE page_route=? AND block_key=?",
        (route, bkey),
    )
    con.commit()
    return cur.rowcount > 0


def lego_catalog_state(db, page_route: str = "") -> dict[str, Any]:
    """Return full Lego building-block catalog, empty starter templates, and page blocks."""
    block_types = list_lego_block_types(db)
    templates = list_lego_templates(db, include_disabled=True)
    page_blocks = list_lego_page_blocks(db, page_route=page_route, include_hidden=True)
    counts: dict[str, int] = {bt["code"]: 0 for bt in block_types}
    for tpl in templates:
        counts[tpl["block_type"]] = counts.get(tpl["block_type"], 0) + 1
    try:
        from backend.agents import addons_loader
        addon_templates = addons_loader.discover_templates()
    except Exception:  # noqa: BLE001
        addon_templates = {"widgets": [], "themes": [], "panels": []}
    return {
        "block_types": block_types,
        "templates": templates,
        "page_blocks": page_blocks,
        "counts_by_type": counts,
        "addon_templates": addon_templates,
    }
