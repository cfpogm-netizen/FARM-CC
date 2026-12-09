"""Catalogues animaux & cultures (CRUD types) — extrait de services/farm_expansion.py (comportement inchangé).
"""
from __future__ import annotations

from ._base import HABITAT_TYPES, HABITAT_SHAPES, _is_forbidden_pork, _slugify, _pos


# ------------------------------------------------------------------ catalogs
def list_animal_types(db, enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM animal_types"
    if enabled_only:
        sql += " WHERE enabled=1"
    sql += " ORDER BY sort_order, id"
    rows = [dict(r) for r in db.con.execute(sql).fetchall()]
    # Attach the *resolved* sidebar menu so nav.js always reflects the exact
    # personalisation saved in « Paramètres de l’animal » (base items,
    # production types, custom sections).
    from .species import resolve_species_menu, get_species_settings
    for item in rows:
        try:
            settings = get_species_settings(db, item["code"])
            item["menu_items"] = resolve_species_menu(db, item, settings)
            item["modules"] = settings.get("modules") or {}
            item["characteristics"] = settings.get("characteristics") or {}
        except Exception:  # noqa: BLE001 - un menu vide vaut mieux qu'une page cassée
            item["menu_items"] = []
            item["modules"] = {}
            item["characteristics"] = {}
    return rows


def save_animal_type(db, data: dict) -> dict:
    name = str(data.get("name") or data.get("name_fr") or "").strip()
    name_fr = str(data.get("name_fr") or name).strip()
    name_ar = str(data.get("name_ar") or name_fr).strip()
    if not name:
        raise ValueError("Le nom du type d'animal est obligatoire.")
    if any(_is_forbidden_pork(x) for x in (name, name_fr, name_ar, data.get("code") or "")):
        raise ValueError("Cette espèce n'est pas prise en charge dans cette ferme.")

    code = _slugify(data.get("code") or name, "species")
    # Toutes les espèces, y compris « Cows », sont désactivables : aucun silo
    # n'est verrouillé.
    enabled = 1 if data.get("enabled", True) else 0

    icon = str(data.get("icon") or "sheep").strip() or "sheep"
    habitat_type = str(data.get("habitat_type") or "pen").strip().lower()
    if habitat_type not in HABITAT_TYPES:
        habitat_type = "pen"
    unit_label = str(data.get("unit_label") or "têtes").strip() or "têtes"
    tracking_mode = str(data.get("tracking_mode") or "batch").strip()
    if tracking_mode not in ("individual", "batch", "both"):
        tracking_mode = "batch"

    existing = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    raw_shape = str(data.get("default_shape") or "").strip().lower()
    if raw_shape in HABITAT_SHAPES:
        default_shape = raw_shape
    elif existing and str(existing["default_shape"] or "").strip().lower() in HABITAT_SHAPES:
        default_shape = str(existing["default_shape"]).strip().lower()
    else:
        default_shape = "circle_oval" if habitat_type == "pond" else "rectangle"
    if existing:
        db.con.execute(
            """UPDATE animal_types SET name=?, name_fr=?, name_ar=?, icon=?, enabled=?,
               habitat_type=?, default_shape=?, unit_label=?, tracking_mode=? WHERE code=?""",
            (name, name_fr, name_ar, icon, enabled, habitat_type, default_shape, unit_label, tracking_mode, code),
        )
    else:
        max_order = db.con.execute("SELECT COALESCE(MAX(sort_order), 10) FROM animal_types").fetchone()[0]
        db.con.execute(
            """INSERT INTO animal_types(
                code, name, name_fr, name_ar, icon, is_preset, enabled,
                habitat_type, default_shape, unit_label, tracking_mode, sort_order
            ) VALUES(?,?,?,?,?,0,?,?,?,?,?,?)""",
            (code, name, name_fr, name_ar, icon, enabled, habitat_type, default_shape, unit_label, tracking_mode, int(max_order) + 1),
        )
    db.con.commit()
    if not existing:
        tpl_key = str(data.get("template_key") or "").strip()
        clone_from = str(data.get("clone_from") or "").strip()
        if tpl_key or clone_from:
            from .species import apply_species_template
            apply_species_template(
                db,
                code,
                template_key=tpl_key or None,
                mode=str(data.get("template_mode") or "replace"),
                source_code=clone_from or None,
            )
    return dict(db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone())


def toggle_animal_type(db, code: str, enabled: bool) -> dict:
    row = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    if not row:
        raise ValueError("Type d'animal introuvable.")
    db.con.execute("UPDATE animal_types SET enabled=? WHERE code=?", (1 if enabled else 0, code))
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone())


def delete_animal_type(db, code: str) -> bool:
    row = db.con.execute("SELECT * FROM animal_types WHERE code=?", (code,)).fetchone()
    if not row:
        raise ValueError("Type d'animal introuvable.")
    # Supprimer l'entrée de catalogue ne supprime jamais les données métier :
    # les tables historiques (cows/heifers/calves) et les relevés d'espèce
    # restent intacts et les routes historiques continuent de fonctionner.
    db.con.execute("DELETE FROM animal_types WHERE code=?", (code,))
    db.con.commit()
    return True


def list_crop_types(db, enabled_only: bool = False) -> list[dict]:
    sql = "SELECT * FROM crop_types"
    if enabled_only:
        sql += " WHERE enabled=1"
    sql += " ORDER BY sort_order, id"
    return [dict(r) for r in db.con.execute(sql).fetchall()]


def save_crop_type(db, data: dict) -> dict:
    name = str(data.get("name") or data.get("name_fr") or "").strip()
    name_fr = str(data.get("name_fr") or name).strip()
    name_ar = str(data.get("name_ar") or name_fr).strip()
    if not name:
        raise ValueError("Le nom de la culture est obligatoire.")
    code = _slugify(data.get("code") or name, "crop")
    icon = str(data.get("icon") or "sprout").strip() or "sprout"
    enabled = 1 if data.get("enabled", True) else 0
    default_unit = str(data.get("default_unit") or "kg").strip() or "kg"
    yield_ha = _pos(data.get("expected_yield_per_ha"), "Rendement attendu / ha", 5000.0)
    growth_days = int(_pos(data.get("growth_days"), "Durée de croissance (j)", 90))
    dm_pct = min(100.0, _pos(data.get("dry_matter_pct"), "% MS", 85.0))

    existing = db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone()
    if existing:
        db.con.execute(
            """UPDATE crop_types SET name=?, name_fr=?, name_ar=?, icon=?, enabled=?,
               default_unit=?, expected_yield_per_ha=?, growth_days=?, dry_matter_pct=? WHERE code=?""",
            (name, name_fr, name_ar, icon, enabled, default_unit, yield_ha, growth_days, dm_pct, code),
        )
    else:
        max_order = db.con.execute("SELECT COALESCE(MAX(sort_order), 10) FROM crop_types").fetchone()[0]
        db.con.execute(
            """INSERT INTO crop_types(
                code, name, name_fr, name_ar, icon, is_preset, enabled,
                default_unit, expected_yield_per_ha, growth_days, dry_matter_pct, sort_order
            ) VALUES(?,?,?,?,?,0,?,?,?,?,?,?)""",
            (code, name, name_fr, name_ar, icon, enabled, default_unit, yield_ha, growth_days, dm_pct, int(max_order) + 1),
        )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone())


def toggle_crop_type(db, code: str, enabled: bool) -> dict:
    row = db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone()
    if not row:
        raise ValueError("Culture introuvable.")
    db.con.execute("UPDATE crop_types SET enabled=? WHERE code=?", (1 if enabled else 0, code))
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone())


def delete_crop_type(db, code: str) -> bool:
    row = db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone()
    if not row:
        raise ValueError("Culture introuvable.")
    if row["is_preset"]:
        raise ValueError("Les cultures prédéfinies ne peuvent pas être supprimées (désactivez-les à la place).")
    db.con.execute("DELETE FROM crop_types WHERE code=?", (code,))
    db.con.commit()
    return True
