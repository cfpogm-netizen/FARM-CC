"""Journaux de production multi-espèces, recettes et export entrepôt."""
from __future__ import annotations

import json
from typing import Any
import re
from datetime import date, timedelta

from backend.code_preload.default_values import (
    AGGREGATE_HEADCOUNT_ROW,
    BASE_MENU_ITEMS,
    BASE_MENU_KEYS,
    DEFAULT_BIOLOGY_BY_SPECIES,
    DEFAULT_PRODUCTION_BY_SPECIES,
    LIST_DISPLAY_MODES,
    LIST_DISPLAY_MODE_ALIASES,
    LIST_ORG_FLAG_KEY,
    POULTRY_PURPOSE_CHOICES,
    POULTRY_STAGE_CHOICES,
    PRODUCTION_DISPOSITIONS,
    default_sheep_program as _preload_default_sheep_program,
    get_animal_default_profile,
    get_animal_groups_profile,
    get_animal_list_profile,
    INSEMINATION_MAX_ATTEMPTS,
    STRAW_TYPE_KEYS,
    is_female_sex,
    is_male_sex,
)
from backend.code_preload import (
    apply_template_patch,
    build_neutral_settings,
    build_pedigree_tree,
    build_template_metadata,
    calculate_production_metrics,
    compute_habitat_volume,
    deep_merge,
    default_characteristics,
    entity_matches_criteria,
    evaluate_entity_groups,
    normalize_characteristics,
    normalize_custom_sections,
    normalize_custom_types,
    normalize_group_criteria,
    normalize_groups_config,
    normalize_item_prefs,
    normalize_list_config,
    normalize_menu_config,
    normalize_straw_type,
    normalize_traits,
    opt_num,
    opt_str,
    parse_age_range_days,
    parse_iso_date,
    partition_entities_by_groups,
    plan_headcount_update,
    slug_hash,
    summarize_characteristics,
    summarize_growth,
    summarize_insemination_attempts,
    unique_key,
    validate_insemination_entry,
    validate_parent_links,
)

from .._base import (
    HABITAT_TYPES, HABITAT_SHAPES, PRODUCTION_TYPES_CATALOG,
    PRODUCTION_TYPE_KEYS, PRODUCTION_CALCULATION_METHODS,
    PRODUCTION_CALCULATION_KEYS, ANIMAL_MODULE_CATALOG, ANIMAL_MODULE_KEYS,
    ANIMAL_MODULE_DEFAULT, SPECIES_TEMPLATES, SPECIES_TEMPLATE_KEYS,
    _slugify, _f, _pos,
)
from ..warehouse import adjust_warehouse_item

from .settings_menu import get_species_settings
from .records import _opt_num, _opt_str


def _production_resolution_map(db, code: str) -> tuple[dict[str, str], dict[str, set[str]], list[str]]:
    """Build lookup maps from allowed labels/keys -> canonical metric_key for enabled & custom production types."""
    prod = get_species_settings(db, code)["production"]
    enabled = set(prod.get("enabled_types") or [])
    prefs = prod.get("type_prefs") or {}
    label_to_key: dict[str, str] = {}
    aliases_by_key: dict[str, set[str]] = {}

    for p in PRODUCTION_TYPES_CATALOG:
        pk = p["key"]
        if pk in enabled:
            pref = prefs.get(pk) or {}
            names = [
                pk,
                p["name_fr"],
                p["name_ar"],
                pref.get("label_fr"),
                pref.get("label_ar"),
            ]
            pset = aliases_by_key.setdefault(pk, set())
            for lbl in names:
                s = str(lbl or "").strip()
                if s:
                    pset.add(s)
                    label_to_key.setdefault(s, pk)

    for ct in prod.get("custom_types") or []:
        ck = str(ct.get("key") or "").strip()
        if not ck:
            continue
        names = [ck, ct.get("label_fr"), ct.get("label_ar")]
        cset = aliases_by_key.setdefault(ck, set())
        for lbl in names:
            s = str(lbl or "").strip()
            if s:
                cset.add(s)
                label_to_key[s] = ck

    return label_to_key, aliases_by_key, sorted(label_to_key.keys())


def _allowed_production_labels(db, code: str) -> set[str]:
    """Valeurs de metric_type acceptées = clés du catalogue activées, leurs libellés FR/AR, et libellés des types personnalisés."""
    label_to_key, _, _ = _production_resolution_map(db, code)
    return set(label_to_key.keys())


def _resolve_production_metric(
    db,
    code: str,
    raw_type: Any,
    raw_key: Any = None,
) -> tuple[str, str]:
    """Resolve and validate ``(metric_key, metric_type)`` against enabled catalog + custom types."""
    label_to_key, aliases_by_key, actives_sorted = _production_resolution_map(db, code)
    mt = str(raw_type or "").strip()
    mk = str(raw_key or "").strip()
    actives = " / ".join(actives_sorted) or "aucun"

    if mk:
        valid_keys = set(aliases_by_key.keys())
        if mk not in valid_keys:
            raise ValueError(f"Type de production « {mk} » non activé pour {code}. Types actifs : {actives}.")
        if mt and mt not in aliases_by_key.get(mk, set()):
            if mt not in label_to_key or label_to_key[mt] != mk:
                raise ValueError(f"Type de production « {mt} » non activé pour {code}. Types actifs : {actives}.")
        return mk, mt or mk

    if mt not in label_to_key:
        raise ValueError(f"Type de production « {mt or 'production'} » non activé pour {code}. Types actifs : {actives}.")
    return label_to_key[mt], mt


PRODUCTION_DISPOSITIONS = ("sold", "stored", "used")


def _disposition(value) -> str:
    """Destination d'un relevé : ``sold`` (défaut), ``stored`` ou ``used``."""
    d = str(value or "sold").strip().lower()
    if d not in PRODUCTION_DISPOSITIONS:
        raise ValueError(
            "Destination invalide : " + d + " (attendu : " + ", ".join(PRODUCTION_DISPOSITIONS) + ")."
        )
    return d


def _production_label(db, code: str, metric_type: str, metric_key: str = "") -> str:
    """Libellé FR d'un type de production (catalogue, préférences, types perso)."""
    prod = get_species_settings(db, code).get("production") or {}
    prefs = prod.get("type_prefs") or {}
    target_key = str(metric_key or "").strip()
    target_type = str(metric_type or "").strip()
    for p in PRODUCTION_TYPES_CATALOG:
        pref = prefs.get(p["key"]) or {}
        if p["key"] == target_key or target_type in (
            p["key"], p["name_fr"], p["name_ar"], pref.get("label_fr"), pref.get("label_ar")
        ):
            return str(pref.get("label_fr") or p["name_fr"])
    for ct in prod.get("custom_types") or []:
        if target_key and target_key == ct.get("key"):
            return str(ct.get("label_fr") or ct.get("label_ar") or target_type or target_key)
        if target_type in (ct.get("key"), ct.get("label_fr"), ct.get("label_ar")):
            return str(ct.get("label_fr") or ct.get("label_ar") or target_type)
    return target_type or target_key


def _sync_production_transaction(db, log: dict, code: str, qty: float, unit: str, rev: float) -> None:
    """Crée / met à jour / supprime la transaction liée à un relevé de production.

    Le lien est stocké dans ``species_production_logs.transaction_id`` : une
    seule source de vérité, jamais de transaction orpheline.
    """
    con = db.con
    old_id = log.get("transaction_id")
    label = _production_label(db, code, str(log.get("metric_type") or ""), str(log.get("metric_key") or ""))
    desc = f"Production {code} ({label} : {qty:g} {unit})"
    if rev > 0:
        if old_id:
            con.execute(
                """UPDATE transactions SET day=?, category='Autre', animal_type='herd', animal_id=0,
                       description=?, amount=?, animal_type_code=? WHERE id=?""",
                (log.get("log_date"), desc, rev, code, int(old_id)),
            )
            return
        cur = con.execute(
            """INSERT INTO transactions(day, category, animal_type, animal_id, description, amount, tx_type, scope, animal_type_code)
               VALUES(?,?,?,?,?,?, 'income', 'species', ?)""",
            (log.get("log_date"), "Autre", "herd", 0, desc, rev, code),
        )
        con.execute(
            "UPDATE species_production_logs SET transaction_id=? WHERE id=?",
            (int(cur.lastrowid), int(log["id"])),
        )
        return
    if old_id:
        con.execute("DELETE FROM transactions WHERE id=?", (int(old_id),))
        con.execute(
            "UPDATE species_production_logs SET transaction_id=NULL WHERE id=?", (int(log["id"]),)
        )


def save_species_production(db, data: dict) -> dict:
    data = dict(data or {})
    code = str(data.get("animal_type_code") or "").strip()
    if not code:
        raise ValueError("Espèce obligatoire.")
    log_date = str(data.get("log_date") or date.today().isoformat()).strip()
    raw_metric_type = str(data.get("metric_type") or "production").strip()
    raw_metric_key = data.get("metric_key")
    metric_key, metric_type = _resolve_production_metric(db, code, raw_metric_type, raw_metric_key)
    qty = _pos(data.get("quantity"), "Quantité", 0.0)
    unit = str(data.get("unit") or "kg").strip() or "kg"
    pen_id = int(data["pen_id"]) if data.get("pen_id") not in (None, "", 0, "0") else None
    disposition = _disposition(data.get("disposition"))
    lot_or_batch = str(data.get("lot_or_batch") or "").strip() or None
    quality = str(data.get("quality_notes") or "").strip() or None
    notes = str(data.get("notes") or "").strip() or None
    wh_id = int(data["warehouse_item_id"]) if data.get("warehouse_item_id") not in (None, "", 0, "0") else None

    row_id = data.get("id")
    existing = None
    if row_id not in (None, "", 0, "0"):
        existing = db.con.execute(
            "SELECT * FROM species_production_logs WHERE id=?", (int(row_id),)
        ).fetchone()
        if not existing:
            raise ValueError("Relevé de production introuvable.")

    rev_pinned_arg = data.get("revenue_pinned") if "revenue_pinned" in data else None
    rev_amount_arg = data.get("revenue_amount")
    if existing is not None and rev_pinned_arg is None:
        was_pinned = bool(existing["revenue_pinned"]) if "revenue_pinned" in existing.keys() else False
        old_rev = round(float(existing["revenue_amount"] or 0.0), 2)
        if not was_pinned:
            # Si l'édition modifie les paramètres de calcul sans changer manuellement revenue_amount,
            # ne pas laisser l'ancienne recette figée écraser le nouveau calcul.
            inputs_changed = (
                abs(float(data.get("quantity") or 0) - float(existing["quantity"] or 0)) > 1e-6
                or (
                    data.get("unit_price") not in (None, "")
                    and abs(_f(data.get("unit_price"), 0.0) - float(existing["unit_price"] or 0.0)) > 1e-6
                )
                or str(data.get("calculation_method") or "") != str(existing["calculation_method"] or "")
                or disposition != str(existing["disposition"] or "sold")
                or (
                    (_f(data.get("unit_weight"), 0.0) if data.get("unit_weight") not in (None, "") else None)
                    != existing["unit_weight"]
                )
                or (
                    (int(_pos(data.get("head_count"), "Nombre d'unités", 0)) if data.get("head_count") not in (None, "", 0, "0") else None)
                    != existing["head_count"]
                )
            )
            if rev_amount_arg in (None, ""):
                rev_pinned_arg = False
            elif inputs_changed and abs(round(_pos(rev_amount_arg, "Revenu", 0.0), 2) - old_rev) <= 0.01:
                rev_pinned_arg = False
        else:
            if rev_amount_arg in (None, ""):
                rev_pinned_arg = False
            elif abs(round(_pos(rev_amount_arg, "Revenu", 0.0), 2) - old_rev) <= 0.01:
                rev_pinned_arg = True

    # Règle de calcul + poids/unité : déléguée à backend.code_preload.calculate_production_metrics.
    calc = calculate_production_metrics(
        data.get("quantity"),
        method=data.get("calculation_method"),
        unit_weight=data.get("unit_weight"),
        head_count=data.get("head_count"),
        unit_price=data.get("unit_price"),
        revenue_amount=rev_amount_arg,
        revenue_pinned=rev_pinned_arg,
        disposition=disposition,
        allowed_methods=PRODUCTION_CALCULATION_KEYS,
    )
    qty = calc["quantity"]
    head_count = calc["head_count"]
    unit_price = calc["unit_price"]
    calc_method = calc["calculation_method"]
    unit_weight = calc["unit_weight"]
    computed_value = calc["computed_value"]
    rev = calc["revenue_amount"]
    rev_pinned_int = 1 if calc["revenue_pinned"] else 0

    if existing is not None:
        if "warehouse_item_id" not in data:
            wh_id = existing["warehouse_item_id"]
        db.con.execute(
            """UPDATE species_production_logs SET animal_type_code=?, pen_id=?, log_date=?, metric_type=?,
                   metric_key=?, quantity=?, unit=?, quality_notes=?, revenue_amount=?, revenue_pinned=?,
                   notes=?, head_count=?, unit_price=?, disposition=?, lot_or_batch=?, warehouse_item_id=?,
                   calculation_method=?, unit_weight=?, computed_value=?
               WHERE id=?""",
            (code, pen_id, log_date, metric_type, metric_key, qty, unit, quality, rev, rev_pinned_int,
             notes, head_count, unit_price, disposition, lot_or_batch, wh_id,
             calc_method, unit_weight, computed_value, int(row_id)),
        )
        log = dict(db.con.execute(
            "SELECT * FROM species_production_logs WHERE id=?", (int(row_id),)
        ).fetchone())
    else:
        cur = db.con.execute(
            """INSERT INTO species_production_logs(
                animal_type_code, pen_id, log_date, metric_type, metric_key, quantity, unit, quality_notes,
                revenue_amount, revenue_pinned, notes, head_count, unit_price, disposition, lot_or_batch, warehouse_item_id,
                calculation_method, unit_weight, computed_value
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (code, pen_id, log_date, metric_type, metric_key, qty, unit, quality, rev, rev_pinned_int,
             notes, head_count, unit_price, disposition, lot_or_batch, wh_id,
             calc_method, unit_weight, computed_value),
        )
        new_id = int(cur.lastrowid)
        log = dict(db.con.execute(
            "SELECT * FROM species_production_logs WHERE id=?", (new_id,)
        ).fetchone())

    _sync_production_transaction(db, log, code, qty, unit, rev)
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM species_production_logs WHERE id=?", (int(log["id"]),)).fetchone())


def delete_species_production(db, row_id: int) -> bool:
    """Supprime un relevé, sa transaction liée et inverse l'éventuel stock exporté à l'entrepôt."""
    rid = int(row_id)
    row = db.con.execute("SELECT * FROM species_production_logs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Relevé de production introuvable.")
    wh_id = row["warehouse_item_id"] if "warehouse_item_id" in row.keys() else None
    qty = float(row["quantity"] or 0.0)
    if wh_id and qty > 0:
        wh_item = db.con.execute("SELECT id, quantity FROM warehouse_items WHERE id=?", (int(wh_id),)).fetchone()
        if wh_item:
            avail = float(wh_item["quantity"] or 0.0)
            rev_qty = min(avail, qty) if avail > 0 else 0.0
            if rev_qty > 0:
                adjust_warehouse_item(
                    db, int(wh_id), -rev_qty, "reversal",
                    reason=f"Annulation relevé production #{rid}",
                    ref_type="species_production_logs", ref_id=rid,
                    movement_date=str(row["log_date"] or date.today().isoformat()),
                )
    tx_id = row["transaction_id"] if "transaction_id" in row.keys() else None
    if tx_id:
        db.con.execute("DELETE FROM transactions WHERE id=?", (int(tx_id),))
    db.delete("species_production_logs", rid)
    return True


def export_species_production_to_warehouse(db, log_id: int, location: str = "",
                                           min_stock_threshold: float = 0.0) -> dict:
    """Envoie un lot « stocké » vers ``warehouse_items`` et marque le relevé.

    Une seule exportation par relevé (``warehouse_item_id``) : un second appel
    échoue au lieu de dupliquer le stock.
    """
    rid = int(log_id)
    row = db.con.execute("SELECT * FROM species_production_logs WHERE id=?", (rid,)).fetchone()
    if not row:
        raise ValueError("Relevé de production introuvable.")
    if row["warehouse_item_id"]:
        raise ValueError("Ce relevé a déjà été envoyé à l'entrepôt.")
    qty = _f(row["quantity"], 0.0)
    if qty <= 0:
        raise ValueError("Quantité nulle : rien à envoyer à l'entrepôt.")
    code = str(row["animal_type_code"] or "").strip()
    label = _production_label(
        db,
        code,
        str(row["metric_type"] or ""),
        str(row["metric_key"] or "") if "metric_key" in row.keys() else "",
    )
    name = f"{label} — {row['log_date']}"
    if row["lot_or_batch"]:
        name = f"{label} — {row['lot_or_batch']}"
    cur = db.con.execute(
        """INSERT INTO warehouse_items(name, category, animal_type_code, quantity, unit,
               min_stock_threshold, location, notes)
           VALUES(?,?,?,?,?,?,?,?)""",
        (name, "other", code, qty, str(row["unit"] or "kg"),
         _f(min_stock_threshold, 0.0), str(location or "").strip() or None,
         f"Export depuis le relevé de production #{rid}"),
    )
    wh_id = int(cur.lastrowid)
    db.con.execute(
        "UPDATE species_production_logs SET warehouse_item_id=?, disposition='stored' WHERE id=?",
        (wh_id, rid),
    )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (wh_id,)).fetchone())
