"""Idempotent, non-destructive realistic demo seeding for Livestock & Cows alignment.

Preserves all existing cattle (`cows`, `heifers`, `calves`), `pens` 1..12,
`warehouse_items` 1..18, and existing `care_tasks` without modification or stock deduction.
Safe to run multiple times: checks natural keys before inserting any record.
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.core.db import DB  # noqa: E402
from services import farm_expansion as fe  # noqa: E402
from services.farm_expansion.species import BASE_MENU_ITEMS  # noqa: E402


def _wh_by_hint(db: DB, *hints: str) -> dict | None:
    rows = [dict(r) for r in db.con.execute("SELECT * FROM warehouse_items ORDER BY id").fetchall()]
    for hint in hints:
        h = hint.lower()
        for r in rows:
            if h in (r.get("name") or "").lower() or h in (r.get("notes") or "").lower():
                return r
    return None


def _ensure_habitat(db: DB, spec: dict) -> dict:
    row = db.con.execute("SELECT * FROM pens WHERE code=?", (spec["code"],)).fetchone()
    if row:
        return dict(row)
    return fe.save_habitat(db, spec)


def _ensure_animal(db: DB, code: str, spec: dict) -> dict:
    row = db.con.execute(
        "SELECT * FROM species_animals WHERE animal_type_code=? AND tag_or_batch=?",
        (code, spec["tag_or_batch"]),
    ).fetchone()
    if row:
        return dict(row)
    return fe.save_species_animal(db, {**spec, "animal_type_code": code})


def _ensure_group(db: DB, code: str, spec: dict) -> dict:
    row = db.con.execute(
        "SELECT * FROM animal_groups WHERE animal_type_code=? AND name=?",
        (code, spec["name"]),
    ).fetchone()
    if row:
        return dict(row)
    return fe.save_animal_group(db, code, spec)


def _ensure_weight(db: DB, code: str, animal_id: int, day_iso: str, weight: float, notes: str) -> None:
    exists = db.con.execute(
        "SELECT 1 FROM weights WHERE animal_type=? AND animal_id=? AND day=?",
        (code, int(animal_id), day_iso),
    ).fetchone()
    if exists:
        return
    fe.save_species_weight(db, code, {
        "animal_id": int(animal_id),
        "day": day_iso,
        "weight": float(weight),
        "notes": notes,
    })


def _ensure_nutrition(db: DB, code: str, spec: dict) -> None:
    exists = db.con.execute(
        "SELECT 1 FROM species_nutrition_logs WHERE animal_type_code=? AND log_date=? AND feed_name=?",
        (code, spec["log_date"], spec["feed_name"]),
    ).fetchone()
    if exists:
        return
    fe.save_species_nutrition(db, {**spec, "animal_type_code": code, "deduct_stock": 0})


def _ensure_health(db: DB, code: str, spec: dict) -> None:
    exists = db.con.execute(
        "SELECT 1 FROM species_health_logs WHERE animal_type_code=? AND event_date=? AND title=?",
        (code, spec["event_date"], spec["title"]),
    ).fetchone()
    if exists:
        return
    fe.save_species_health(db, {**spec, "animal_type_code": code, "deduct_stock": 0})


def _ensure_production(db: DB, code: str, spec: dict) -> None:
    exists = db.con.execute(
        "SELECT 1 FROM species_production_logs WHERE animal_type_code=? AND log_date=? AND metric_type=? AND COALESCE(lot_or_batch,'')=?",
        (code, spec["log_date"], spec["metric_type"], spec.get("lot_or_batch") or ""),
    ).fetchone()
    if exists:
        return
    fe.save_species_production(db, {**spec, "animal_type_code": code})


def _ensure_custom_log(db: DB, code: str, spec: dict) -> None:
    exists = db.con.execute(
        "SELECT 1 FROM species_custom_logs WHERE animal_type_code=? AND section_key=? AND log_date=? AND COALESCE(title,'')=?",
        (code, spec["section_key"], spec["log_date"], spec.get("title") or ""),
    ).fetchone()
    if exists:
        return
    fe.save_species_custom_log(db, {**spec, "animal_type_code": code})


def _ensure_task(db: DB, code: str, title: str, due_iso: str, details: str, completed: int = 0) -> None:
    exists = db.con.execute(
        "SELECT 1 FROM care_tasks WHERE animal_type=? AND title=?",
        (code, title),
    ).fetchone()
    if exists:
        return
    tid = db.add_care_task(code, 0, title, due_iso, details)
    if completed:
        db.con.execute("UPDATE care_tasks SET completed=1 WHERE id=?", (int(tid),))
        db.con.commit()


def _seed_cows_alignment(db: DB) -> None:
    """Align cows settings, canonical base menu labels, characteristics, modules & starter groups."""
    cur = fe.get_species_settings(db, "cows")
    cur_menu = dict(cur.get("menu_config") or {})
    cur_base = cur_menu.get("base_items") or []
    canonical_by_key = {b["key"]: b for b in BASE_MENU_ITEMS}
    updated_base = []
    for item in cur_base:
        canon = canonical_by_key.get(item.get("key"))
        if canon:
            updated_base.append({
                **item,
                "label_fr": canon["label_fr"],
                "label_ar": canon["label_ar"],
                "icon": canon["icon"],
            })
        else:
            updated_base.append(item)

    prod_enabled = list((cur.get("production") or {}).get("enabled_types") or [])
    for k in ("milk", "hides_leather"):
        if k not in prod_enabled:
            prod_enabled.append(k)

    chars = dict(cur.get("characteristics") or {})
    if not chars.get("traits"):
        chars["traits"] = [
            {"key": "systeme_laitier", "label_fr": "Système laitier", "label_ar": "نظام الحليب", "value": "Stabulation libre & traite 2×/j"},
            {"key": "races_principales", "label_fr": "Races principales", "label_ar": "السلالات الرئيسية", "value": "Prim'Holstein & Montbéliarde"},
        ]
    if not chars.get("notes"):
        chars["notes"] = "Troupeau laitier bovin avec suivi individuel, lots INRA, reproduction et production laitière."

    fe.save_species_settings(db, "cows", {
        "characteristics": chars,
        "modules": {
            "resting_place": True,
            "groups": True,
            "genealogy": True,
            "growth": True,
            "habitats": True,
            "rations": True,
            "phase_rules": True,
            "tasks": True,
        },
        "production": {
            "enabled_types": prod_enabled,
        },
        "menu_config": {
            "base_items": updated_base,
            "custom_sections": cur_menu.get("custom_sections") or [],
        },
    })

    _ensure_group(db, "cows", {
        "name": "Femelles laitières & génisses",
        "description": "Projection automatique des femelles bovines du troupeau.",
        "is_manual": False,
        "criteria": {"sex": "Femelle"},
    })
    _ensure_group(db, "cows", {
        "name": "Jeunes veaux (< 120 j)",
        "description": "Jeunes sujets en phase lactée / nurserie.",
        "is_manual": False,
        "criteria": {"max_age_days": 120},
    })


def _seed_sheep(db: DB, today: date) -> None:
    fe.toggle_animal_type(db, "sheep", True)

    s1 = _ensure_habitat(db, {
        "animal_type_code": "sheep", "code": "S1", "name": "Bergerie Principale",
        "habitat_type": "pen", "shape": "square", "capacity": 20, "status": "available",
        "length_m": 10.0, "width_m": 8.0, "notes": "Lot lutte & béliers",
    })
    s2 = _ensure_habitat(db, {
        "animal_type_code": "sheep", "code": "S2", "name": "Bergerie Allaitantes",
        "habitat_type": "pen", "shape": "rectangle", "capacity": 25, "status": "available",
        "length_m": 12.0, "width_m": 7.5, "notes": "Brebis suitées et nouveau-nés",
    })
    s3 = _ensure_habitat(db, {
        "animal_type_code": "sheep", "code": "S3", "name": "Parc Agneaux",
        "habitat_type": "corral", "shape": "rectangle", "capacity": 30, "status": "available",
        "length_m": 14.0, "width_m": 8.0, "notes": "Croissance & engraissement agneaux",
    })

    fe.save_species_settings(db, "sheep", {
        "characteristics": {
            "activity_seasonal": False,
            "breeding_seasonal": True,
            "breeding_season_months": [4, 5, 6, 9, 10],
            "production_seasonal": True,
            "production_season_months": [5, 6, 11, 12],
            "traits": [
                {"key": "race_dominante", "label_fr": "Race principale", "label_ar": "السلالة الرئيسية", "value": "Ouled Djellal & Rembi"},
                {"key": "prolificite", "label_fr": "Prolificité cible", "label_ar": "هدف الخصوبة", "value": "150 % (3 agnelages / 2 ans)"},
                {"key": "rusticite", "label_fr": "Adaptation", "label_ar": "التأقلم", "value": "Climat semi-aride & steppique"},
            ],
            "notes": "Élevage ovin mixte viande / laine conduit selon le programme accéléré 3 agnelages en 2 ans.",
        },
        "modules": {
            "resting_place": True,
            "groups": True,
            "genealogy": True,
            "growth": True,
            "habitats": True,
            "rations": True,
            "phase_rules": True,
            "tasks": True,
            "sheep_program": True,
        },
        "production": {
            "enabled_types": ["live_production", "meat", "fur", "milk", "hides_leather", "organic_waste"],
            "type_prefs": {
                "live_production": {"calculation_method": "per_head", "unit": "kg", "unit_weight": 38.0, "default_price": 1350.0, "show_in_menu": True},
                "meat": {"calculation_method": "per_kg_gain", "unit": "kg", "default_price": 2200.0, "show_in_menu": True},
                "fur": {"label_fr": "Laine / Toison", "label_ar": "الصوف", "calculation_method": "per_animal", "unit": "kg", "default_price": 420.0, "show_in_menu": True},
                "milk": {"calculation_method": "per_animal", "unit": "L", "default_price": 150.0, "show_in_menu": True},
                "hides_leather": {"calculation_method": "per_head", "unit": "pièces", "default_price": 1800.0, "show_in_menu": False},
                "organic_waste": {"calculation_method": "per_head", "unit": "kg", "default_price": 18.0, "show_in_menu": False},
            },
        },
        "feed_rations": {
            "daily_ration_per_head_kg": 1.9,
            "feeding_frequency_per_day": 2,
            "protein_target_pct": 15.5,
            "energy_target": 0.92,
            "dry_matter_pct": 68.0,
            "water_liters_per_day": 5.5,
            "notes": "Foin de luzerne + orge/maïs aplati + son de blé et pierre à lécher.",
        },
        "menu_config": {
            "custom_sections": [
                {
                    "key": "tonte",
                    "label_fr": "Tonte & Toison",
                    "label_ar": "جز الصوف",
                    "icon": "fur",
                    "template": "log",
                    "unit": "kg",
                    "show_in_menu": True,
                },
            ],
        },
        "sheep_program": {
            "cycle_days": 243,
            "lots_count": 3,
            "stagger_days": 81,
            "mating_start": (today - timedelta(days=20)).isoformat(),
            "flushing_days": 21,
            "lambing_offset_days": 152,
            "weaning_offset_days": 212,
            "ewe_count": 4,
            "kpis": {"exp": 12, "lam": 11, "born": 16, "wean": 15, "interval_days": 243},
        },
    })

    # Reproducteurs fondateurs
    bel1 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "BEL-01", "name": "Atlas", "breed": "Ouled Djellal", "sex": "Mâle",
        "pen_id": s1["id"], "count": 1, "avg_weight_kg": 79.5, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=920)).isoformat(),
        "lot": "ram", "color": "Blanc uni", "bw_kg": 4.4, "w30_kg": 13.0, "w90_kg": 31.8,
        "group_name": "Reproducteurs élite",
        "notes": "Bélier reproducteur principal, excellente conformation bouchère.",
    })
    bel2 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "BEL-02", "name": "Aurès", "breed": "Rembi", "sex": "Mâle",
        "pen_id": s1["id"], "count": 1, "avg_weight_kg": 74.0, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=780)).isoformat(),
        "lot": "ram", "color": "Roux pie", "bw_kg": 4.2, "w30_kg": 12.2, "w90_kg": 29.5,
        "group_name": "Reproducteurs élite",
        "notes": "Bélier Rembi rustique, bonne fertilité de lutte.",
    })

    ov1 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "OV-101", "name": "Yasmine", "breed": "Ouled Djellal", "sex": "Femelle",
        "pen_id": s2["id"], "count": 1, "avg_weight_kg": 58.0, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=860)).isoformat(),
        "lot": "nurs", "milk_yield": 1.65, "color": "Blanc",
        "notes": "Très bonne laitière, double portée précédente.",
    })
    ov2 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "OV-102", "name": "Kenza", "breed": "Ouled Djellal", "sex": "Femelle",
        "pen_id": s2["id"], "count": 1, "avg_weight_kg": 54.5, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=740)).isoformat(),
        "lot": "nurs", "milk_yield": 1.48, "color": "Blanc",
        "notes": "Brebis calme, bonne aptitude maternelle.",
    })
    ov3 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "OV-103", "name": "Safa", "breed": "Rembi", "sex": "Femelle",
        "pen_id": s1["id"], "count": 1, "avg_weight_kg": 53.0, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=680)).isoformat(),
        "lot": "flush", "milk_yield": 1.32, "color": "Fauve clair",
        "notes": "Lot flushing B — préparation lutte.",
    })
    ov4 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "OV-104", "name": "Nour", "breed": "Ouled Djellal", "sex": "Femelle",
        "pen_id": s1["id"], "count": 1, "avg_weight_kg": 56.2, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=610)).isoformat(),
        "lot": "dry", "milk_yield": 1.55, "color": "Blanc",
        "notes": "Tarie en fin de cycle, état corporel 3.5/5.",
    })

    agn1 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "AGN-201", "name": "Fares", "breed": "Ouled Djellal", "sex": "Mâle",
        "pen_id": s3["id"], "count": 1, "avg_weight_kg": 31.8, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=96)).isoformat(),
        "lot": "lamb", "dam_id": ov1["id"], "sire_id": bel1["id"],
        "dam_ref": ov1["tag_or_batch"], "sire_ref": bel1["tag_or_batch"],
        "bw_kg": 4.1, "w30_kg": 12.6, "w90_kg": 30.2, "color": "Blanc",
        "notes": "Agneau sevré à fort GMQ.",
    })
    agn2 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "AGN-202", "name": "Lina", "breed": "Ouled Djellal", "sex": "Femelle",
        "pen_id": s3["id"], "count": 1, "avg_weight_kg": 28.4, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=92)).isoformat(),
        "lot": "elamb", "dam_id": ov2["id"], "sire_id": bel1["id"],
        "dam_ref": ov2["tag_or_batch"], "sire_ref": bel1["tag_or_batch"],
        "bw_kg": 3.8, "w30_kg": 11.7, "w90_kg": 27.9, "color": "Blanc",
        "notes": "Agnelle retenue pour renouvellement.",
    })
    agn3 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "AGN-203", "name": "Rayan", "breed": "Rembi", "sex": "Mâle",
        "pen_id": s3["id"], "count": 1, "avg_weight_kg": 19.6, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=52)).isoformat(),
        "lot": "lamb", "dam_id": ov3["id"], "sire_id": bel2["id"],
        "dam_ref": ov3["tag_or_batch"], "sire_ref": bel2["tag_or_batch"],
        "bw_kg": 4.0, "w30_kg": 12.3, "color": "Roux clair",
        "notes": "Croissance régulière sous la mère.",
    })
    agn4 = _ensure_animal(db, "sheep", {
        "tag_or_batch": "AGN-204", "name": "Amira", "breed": "Ouled Djellal × Rembi", "sex": "Femelle",
        "pen_id": s2["id"], "count": 1, "avg_weight_kg": 14.8, "status": "active",
        "birth_or_stock_date": (today - timedelta(days=36)).isoformat(),
        "lot": "elamb", "dam_id": ov1["id"], "sire_id": bel2["id"],
        "dam_ref": ov1["tag_or_batch"], "sire_ref": bel2["tag_or_batch"],
        "bw_kg": 3.9, "w30_kg": 11.8, "color": "Blanc tacheté",
        "notes": "Jeune agnelle en lactation.",
    })

    # Pesées de suivi croissance
    _ensure_weight(db, "sheep", agn1["id"], (today - timedelta(days=35)).isoformat(), 21.4, "Pesée post-sevrage")
    _ensure_weight(db, "sheep", agn1["id"], (today - timedelta(days=5)).isoformat(), 31.8, "Pesée 90 j+")
    _ensure_weight(db, "sheep", agn2["id"], (today - timedelta(days=32)).isoformat(), 19.1, "Contrôle sevrage")
    _ensure_weight(db, "sheep", agn2["id"], (today - timedelta(days=4)).isoformat(), 28.4, "Contrôle mensuel")
    _ensure_weight(db, "sheep", agn3["id"], (today - timedelta(days=20)).isoformat(), 12.3, "Pesée 30 j")
    _ensure_weight(db, "sheep", agn3["id"], (today - timedelta(days=2)).isoformat(), 19.6, "Contrôle croissance")
    _ensure_weight(db, "sheep", agn4["id"], (today - timedelta(days=6)).isoformat(), 14.8, "Pesée 30 j")

    # Groupes (conditionnels + manuel)
    _ensure_group(db, "sheep", {
        "name": "Reproducteurs élite",
        "description": "Béliers sélectionnés pour la lutte dirigée.",
        "is_manual": True,
    })
    _ensure_group(db, "sheep", {
        "name": "Brebis productives",
        "description": "Femelles adultes >= 40 kg.",
        "is_manual": False,
        "criteria": {"sex": "Femelle", "min_weight_kg": 40.0},
    })
    _ensure_group(db, "sheep", {
        "name": "Agneaux en croissance",
        "description": "Jeunes sujets <= 38 kg en suivi GMQ.",
        "is_manual": False,
        "criteria": {"max_weight_kg": 38.0},
    })
    fe.evaluate_animal_groups(db, "sheep", apply_assignments=True, today=today)

    # Liens aliments depuis le stock existant
    luzerne = _wh_by_hint(db, "luzerne foin", "فصة جافة", "luzerne")
    son = _wh_by_hint(db, "son de blé", "نخالة")
    mais = _wh_by_hint(db, "maïs floconné", "ذرة")
    paille = _wh_by_hint(db, "paille", "تبن")
    for wh, cname, note in (
        (luzerne, "Foin de luzerne (ovins)", "Fourrage de base : 1.1 kg/tête/j"),
        (son, "Son de blé (ovins)", "Complément allaitement & flushing : 0.35 kg/j"),
        (mais, "Maïs floconné (engraissement)", "Finition agneaux : 0.40 kg/j"),
        (paille, "Paille d'orge / blé", "Fibre & litière : 0.5 kg/j"),
    ):
        if wh:
            fe.link_species_feed(db, "sheep", wh["id"], custom_name=cname, ration_share_note=note)

    # Journaux nutritionnels (deduct_stock=0 pour préserver le stock existant)
    _ensure_nutrition(db, "sheep", {
        "pen_id": s2["id"], "log_date": (today - timedelta(days=5)).isoformat(),
        "feed_name": luzerne["name"] if luzerne else "Foin de luzerne",
        "warehouse_item_id": luzerne["id"] if luzerne else None,
        "quantity": 18.0, "unit": "kg", "cost": 810.0,
        "notes": "Distribution matin & soir — bergerie allaitantes",
    })
    _ensure_nutrition(db, "sheep", {
        "pen_id": s3["id"], "log_date": (today - timedelta(days=3)).isoformat(),
        "feed_name": mais["name"] if mais else "Maïs floconné",
        "warehouse_item_id": mais["id"] if mais else None,
        "quantity": 12.0, "unit": "kg", "cost": 216.0,
        "notes": "Ration croissance agneaux sevrés",
    })
    _ensure_nutrition(db, "sheep", {
        "pen_id": s1["id"], "log_date": (today - timedelta(days=1)).isoformat(),
        "feed_name": son["name"] if son else "Son de blé",
        "warehouse_item_id": son["id"] if son else None,
        "quantity": 9.5, "unit": "kg", "cost": 218.5,
        "notes": "Flushing brebis & entretien béliers",
    })

    # Journaux sanitaires (deduct_stock=0)
    _ensure_health(db, "sheep", {
        "pen_id": s3["id"], "animal_ref_id": agn1["id"], "event_type": "vaccination",
        "event_date": (today - timedelta(days=18)).isoformat(),
        "title": "Vaccin entérotoxémie (rappel 60 j)", "treatment": "Coglavax 2 ml SC",
        "dosage_qty": 4, "unit": "doses", "cost": 680.0, "vet_name": "Dr. Mansouri",
        "notes": "Lot agneaux immunisés sans réaction.",
    })
    _ensure_health(db, "sheep", {
        "pen_id": s2["id"], "animal_ref_id": ov1["id"], "event_type": "deworming",
        "event_date": (today - timedelta(days=9)).isoformat(),
        "title": "Déparasitage interne & externe", "treatment": "Ivermectine 1 %",
        "dosage_qty": 6, "unit": "ml", "cost": 540.0, "withdrawal_until": (today + timedelta(days=19)).isoformat(),
        "vet_name": "Dr. Mansouri",
        "notes": "Traitement préventif printemps.",
    })

    # Journaux de production
    _ensure_production(db, "sheep", {
        "pen_id": s3["id"], "log_date": (today - timedelta(days=12)).isoformat(),
        "metric_type": "live_production", "calculation_method": "per_head",
        "quantity": 1, "head_count": 3, "unit": "kg", "unit_weight": 39.5,
        "unit_price": 1350.0, "disposition": "sold", "lot_or_batch": "LOT-AGN-V01",
        "quality_notes": "Agneaux lourds 105 j", "notes": "Vente directe marché local",
    })
    _ensure_production(db, "sheep", {
        "pen_id": s1["id"], "log_date": (today - timedelta(days=7)).isoformat(),
        "metric_type": "fur", "calculation_method": "per_animal",
        "quantity": 2.8, "head_count": 6, "unit": "kg",
        "unit_price": 420.0, "disposition": "stored", "lot_or_batch": "LAINE-2026-A",
        "quality_notes": "Toison blanche propre triée", "notes": "Stockée au hangar laine",
    })
    _ensure_production(db, "sheep", {
        "pen_id": s2["id"], "log_date": (today - timedelta(days=2)).isoformat(),
        "metric_type": "milk", "calculation_method": "per_animal",
        "quantity": 3.1, "head_count": 2, "unit": "L",
        "unit_price": 150.0, "disposition": "used", "lot_or_batch": "LAIT-OV-01",
        "quality_notes": "Excédent trait pour fromage fermier", "notes": "Transformation interne",
    })

    # Section personnalisée Tonte & Toison
    _ensure_custom_log(db, "sheep", {
        "section_key": "tonte", "log_date": (today - timedelta(days=7)).isoformat(),
        "title": "Tonte pré-estivale lot Adultes", "value_num": 16.8, "unit": "kg",
        "status": "Terminé", "cost": 1200.0, "revenue": 0.0,
        "notes": "6 adultes tondus, qualité de fibre homogène.",
    })
    _ensure_custom_log(db, "sheep", {
        "section_key": "tonte", "log_date": (today - timedelta(days=1)).isoformat(),
        "title": "Tri & conditionnement ballots laine", "value_num": 16.8, "unit": "kg",
        "status": "En stock", "cost": 0.0, "revenue": 7056.0,
        "notes": "2 ballots prêts pour vente artisanale.",
    })

    # Tâches ovines
    _ensure_task(db, "sheep", "Parage des onglons — lot Béliers & Brebis", (today + timedelta(days=4)).isoformat(), "Vérifier boiteries en S1 et S2.")
    _ensure_task(db, "sheep", "Contrôle pesée 90 j — AGN-203 & AGN-204", (today + timedelta(days=9)).isoformat(), "Saisir le poids dans Croissance & GMQ.")


def _seed_chicken(db: DB, today: date) -> None:
    fe.toggle_animal_type(db, "chicken", True)

    coop_a = _ensure_habitat(db, {
        "animal_type_code": "chicken", "code": "COOP-A", "name": "Poulailler Pondeuses",
        "habitat_type": "coop", "shape": "rectangle", "capacity": 250, "status": "available",
        "length_m": 16.0, "width_m": 6.0, "notes": "120 pondoirs + ventilation automatisée",
    })
    coop_b = _ensure_habitat(db, {
        "animal_type_code": "chicken", "code": "COOP-B", "name": "Bâtiment Chair",
        "habitat_type": "coop", "shape": "rectangle", "capacity": 350, "status": "available",
        "length_m": 18.0, "width_m": 7.0, "notes": "Élevage bandes de chair sur litière sèche",
    })

    fe.save_species_settings(db, "chicken", {
        "characteristics": {
            "activity_seasonal": False,
            "breeding_seasonal": False,
            "production_seasonal": False,
            "traits": [
                {"key": "souche_ponte", "label_fr": "Souche ponte", "label_ar": "سلالة البيض", "value": "Isa Brown (pic 92 %)"},
                {"key": "souche_chair", "label_fr": "Souche chair", "label_ar": "سلالة اللحم", "value": "Cobb 500 (cycle 42 j)"},
                {"key": "eclairage", "label_fr": "Photopériode", "label_ar": "الإضاءة", "value": "16 h / jour (pondeuses)"},
            ],
            "notes": "Double atelier avicole : pondeuses en cycle continu et bandes de poulets de chair.",
        },
        "modules": {
            "resting_place": True,
            "groups": True,
            "genealogy": False,
            "growth": True,
            "habitats": True,
            "rations": True,
            "phase_rules": True,
            "tasks": True,
            "sheep_program": False,
        },
        "production": {
            "enabled_types": ["eggs", "meat", "organic_waste"],
            "type_prefs": {
                "eggs": {"calculation_method": "unit_weight", "unit": "unités", "unit_weight": 0.06, "default_price": 18.0, "daily_target": 155.0, "show_in_menu": True},
                "meat": {"calculation_method": "per_head", "unit": "kg", "unit_weight": 2.25, "default_price": 460.0, "show_in_menu": True},
                "organic_waste": {"calculation_method": "manual", "unit": "kg", "default_price": 14.0, "show_in_menu": False},
            },
        },
        "feed_rations": {
            "daily_ration_per_head_kg": 0.125,
            "feeding_frequency_per_day": 3,
            "protein_target_pct": 19.5,
            "energy_target": 2850.0,
            "dry_matter_pct": 88.0,
            "water_liters_per_day": 0.28,
            "notes": "Maïs concassé, tourteau de soja, carbonate de calcium et CMV volaille.",
        },
        "menu_config": {
            "custom_sections": [
                {
                    "key": "ambiance_poulailler",
                    "label_fr": "Ambiance poulailler",
                    "label_ar": "مناخ العنبر",
                    "icon": "water_drop",
                    "template": "log",
                    "unit": "°C",
                    "show_in_menu": True,
                },
            ],
        },
    })

    lot1 = _ensure_animal(db, "chicken", {
        "tag_or_batch": "LOT-POND-01", "name": "Bande Pondeuses Alpha", "breed": "Isa Brown",
        "sex": "Femelle", "pen_id": coop_a["id"], "count": 180, "avg_weight_kg": 1.88,
        "status": "active", "birth_or_stock_date": (today - timedelta(days=210)).isoformat(),
        "color": "Roux", "notes": "Taux de ponte actuel 87 %, mortalité < 1.2 %.",
    })
    lot2 = _ensure_animal(db, "chicken", {
        "tag_or_batch": "LOT-CHAIR-02", "name": "Bande Chair Finition", "breed": "Cobb 500",
        "sex": "Mixte", "pen_id": coop_b["id"], "count": 220, "avg_weight_kg": 2.18,
        "status": "active", "birth_or_stock_date": (today - timedelta(days=38)).isoformat(),
        "color": "Blanc", "notes": "Prêts pour enlèvement dans 4 jours.",
    })
    lot3 = _ensure_animal(db, "chicken", {
        "tag_or_batch": "LOT-DEM-03", "name": "Bande Démarrage B2", "breed": "Cobb 500",
        "sex": "Mixte", "pen_id": coop_b["id"], "count": 110, "avg_weight_kg": 0.74,
        "status": "active", "birth_or_stock_date": (today - timedelta(days=19)).isoformat(),
        "color": "Blanc", "notes": "Phase croissance J19 sous poussinière.",
    })

    _ensure_weight(db, "chicken", lot2["id"], (today - timedelta(days=14)).isoformat(), 1.22, "Pesée moyenne J24")
    _ensure_weight(db, "chicken", lot2["id"], (today - timedelta(days=2)).isoformat(), 2.18, "Pesée moyenne J36")
    _ensure_weight(db, "chicken", lot3["id"], (today - timedelta(days=5)).isoformat(), 0.48, "Pesée moyenne J14")
    _ensure_weight(db, "chicken", lot3["id"], (today - timedelta(days=1)).isoformat(), 0.74, "Pesée moyenne J18")

    _ensure_group(db, "chicken", {
        "name": "Pondeuses (Isa Brown)",
        "description": "Poules en production d'œufs de consommation.",
        "is_manual": False,
        "criteria": {"sex": "Femelle", "breed": "Isa Brown"},
    })
    _ensure_group(db, "chicken", {
        "name": "Poulets de chair (Cobb 500)",
        "description": "Bandes d'engraissement chair.",
        "is_manual": False,
        "criteria": {"breed": "Cobb 500"},
    })
    fe.evaluate_animal_groups(db, "chicken", apply_assignments=True, today=today)

    mais = _wh_by_hint(db, "maïs floconné", "ذرة")
    soja = _wh_by_hint(db, "soja", "صويا")
    son = _wh_by_hint(db, "son de blé", "نخالة")
    calc = _wh_by_hint(db, "كربونات الكالسيوم")
    for wh, cname, note in (
        (mais, "Maïs énergétique volaille", "Base énergétique 58 % de la ration"),
        (soja, "Tourteau de soja 48", "Apport protéique ponte & chair"),
        (son, "Son de blé fin", "Régulation digestive"),
        (calc, "Carbonate de calcium", "Solidité des coquilles d'œufs"),
    ):
        if wh:
            fe.link_species_feed(db, "chicken", wh["id"], custom_name=cname, ration_share_note=note)

    _ensure_nutrition(db, "chicken", {
        "pen_id": coop_a["id"], "log_date": (today - timedelta(days=2)).isoformat(),
        "feed_name": mais["name"] if mais else "Maïs concassé",
        "warehouse_item_id": mais["id"] if mais else None,
        "quantity": 24.0, "unit": "kg", "cost": 432.0,
        "notes": "Distribution pondeuses COOP-A",
    })
    _ensure_nutrition(db, "chicken", {
        "pen_id": coop_b["id"], "log_date": (today - timedelta(days=1)).isoformat(),
        "feed_name": soja["name"] if soja else "Tourteau de soja",
        "warehouse_item_id": soja["id"] if soja else None,
        "quantity": 14.0, "unit": "kg", "cost": 1344.0,
        "notes": "Complément protéique finition chair",
    })

    _ensure_health(db, "chicken", {
        "pen_id": coop_b["id"], "animal_ref_id": lot3["id"], "event_type": "vaccination",
        "event_date": (today - timedelta(days=6)).isoformat(),
        "title": "Rappel Gumboro & Newcastle (eau de boisson)", "treatment": "Vaccin buvable + vitamine C",
        "dosage_qty": 110, "unit": "doses", "cost": 950.0, "vet_name": "Dr. Mansouri",
        "notes": "Bonne prise hydrique sur toute la bande.",
    })

    _ensure_production(db, "chicken", {
        "pen_id": coop_a["id"], "log_date": (today - timedelta(days=3)).isoformat(),
        "metric_type": "eggs", "calculation_method": "unit_weight",
        "quantity": 158, "head_count": 180, "unit": "unités", "unit_weight": 0.06,
        "unit_price": 18.0, "disposition": "sold", "lot_or_batch": "OEUFS-A-01",
        "quality_notes": "Calibre moyen 60 g — plateau alvéolé", "notes": "Livraison supérette locale",
    })
    _ensure_production(db, "chicken", {
        "pen_id": coop_a["id"], "log_date": (today - timedelta(days=1)).isoformat(),
        "metric_type": "eggs", "calculation_method": "unit_weight",
        "quantity": 162, "head_count": 180, "unit": "unités", "unit_weight": 0.06,
        "unit_price": 18.0, "disposition": "sold", "lot_or_batch": "OEUFS-A-02",
        "quality_notes": "Taux de ponte 90 %", "notes": "Vente ferme",
    })
    _ensure_production(db, "chicken", {
        "pen_id": coop_b["id"], "log_date": (today - timedelta(days=8)).isoformat(),
        "metric_type": "meat", "calculation_method": "per_head",
        "quantity": 2.25, "head_count": 40, "unit": "kg",
        "unit_price": 460.0, "disposition": "sold", "lot_or_batch": "CHAIR-LOT-01",
        "quality_notes": "Lot vif homogène 2.25 kg", "notes": "Enlèvement partiel COOP-B",
    })

    _ensure_custom_log(db, "chicken", {
        "section_key": "ambiance_poulailler", "log_date": (today - timedelta(days=1)).isoformat(),
        "title": "Relevé température & hygrométrie COOP-A", "value_num": 21.5, "unit": "°C",
        "status": "Optimal (HR 62 %)", "cost": 0.0, "revenue": 0.0,
        "notes": "Ventilation conforme, litière sèche.",
    })

    _ensure_task(db, "chicken", "Désinfection abreuvoir & contrôle ponte COOP-A", (today + timedelta(days=2)).isoformat(), "Nettoyage hebdomadaire complet.")
    _ensure_task(db, "chicken", "Enlèvement bande finition LOT-CHAIR-02", (today + timedelta(days=4)).isoformat(), "Préparer mise à jeun 8 h avant départ.")


def run_seed(db_path: str | Path = "Data/animals_farm.db") -> dict:
    db = DB(db_path)
    today = date.today()
    _seed_cows_alignment(db)
    _seed_sheep(db, today)
    _seed_chicken(db, today)
    summary = {
        "cows_tables": dict(db.con.execute(
            "SELECT (SELECT COUNT(*) FROM cows) cows, (SELECT COUNT(*) FROM heifers) heifers, "
            "(SELECT COUNT(*) FROM calves) calves, (SELECT COUNT(*) FROM warehouse_items) warehouse_items"
        ).fetchone()),
        "sheep_animals": db.con.execute("SELECT COUNT(*) FROM species_animals WHERE animal_type_code='sheep'").fetchone()[0],
        "chicken_batches": db.con.execute("SELECT COUNT(*) FROM species_animals WHERE animal_type_code='chicken'").fetchone()[0],
        "groups_total": db.con.execute("SELECT COUNT(*) FROM animal_groups").fetchone()[0],
        "habitats_total": db.con.execute("SELECT COUNT(*) FROM pens").fetchone()[0],
    }
    db.con.close()
    return summary


if __name__ == "__main__":
    print("Seed result:", run_seed())
