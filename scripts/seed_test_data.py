"""Seed realistic test data into Data/troupeau.db to exercise all app logic.

Usage:
    python3 scripts/seed_test_data.py [--db Data/troupeau.db] [--reset]
"""
from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.core import logic as L
from backend.core.db import DB
from services import reports as reports_service


def iso(d: date) -> str:
    return d.isoformat()


def seed(db_path: Path, reset: bool = False) -> dict[str, int]:
    if reset and db_path.exists():
        db_path.unlink()

    db = DB(db_path)
    today = date.today()

    # Check if already populated (avoid duplicate seeding unless --reset)
    if db.count("cows") > 0 and not reset:
        print(f"Database already has {db.count('cows')} cows at {db_path}. Use --reset to re-seed.")
        return {"cows": db.count("cows")}

    # 1. Settings
    db.set_setting("language", "fr")
    db.set_setting("milk_price", 65.0)
    db.set_setting("assistant_enabled", 1)

    # 2. Cow groups (all 4 physiological phases) + pens
    db.ensure_default_cow_groups()
    if not any(g.get("physio_state") == "late_lactation" for g in db.rows("cow_groups")):
        db.insert("cow_groups", {
            "name": "Fin de lactation (12 L)",
            "weight": 630.0,
            "milk_target": 12.0,
            "intake_min": 12.0,
            "intake_max": 18.0,
            "physio_state": "late_lactation",
        })
    db.sync_group_pens()

    # Additional young-stock pens (C1..C6)
    young_pens = [
        ("PEN-01", "Nurserie veaux (0–3 mois)", "C1", 12, "available"),
        ("PEN-02", "Parc génisses 3–6 mois", "C2", 12, "available"),
        ("PEN-03", "Parc génisses 6–9 mois", "C3", 12, "available"),
        ("PEN-04", "Parc génisses 9–12 mois", "C4", 12, "available"),
        ("PEN-05", "Parc génisses reproductrices", "C5", 15, "available"),
        ("PEN-06", "Parc génisses gestantes", "C6", 10, "available"),
    ]
    pen_ids: dict[str, int] = {}
    for code, name, cat_code, cap, status in young_pens:
        existing = db.con.execute("SELECT id FROM pens WHERE code=?", (code,)).fetchone()
        if existing:
            pen_ids[cat_code] = int(existing["id"])
        else:
            pen_ids[cat_code] = db.add_pen(code, name=name, category_code=cat_code, capacity=cap, status=status)

    # 3. Foundation ancestors in unified `animals` table for 3-gen pedigree
    ancestors = [
        {"number": "V001", "birth_date": iso(today - timedelta(days=3400)), "sex": "F", "status": "retired", "current_category_code": "COW", "sire_or_semen": "HOL-ROYAL-99"},
        {"number": "V002", "birth_date": iso(today - timedelta(days=3250)), "sex": "F", "status": "retired", "current_category_code": "COW", "sire_or_semen": "MONT-OR-88"},
        {"number": "V003", "birth_date": iso(today - timedelta(days=3100)), "sex": "F", "status": "retired", "current_category_code": "COW", "sire_or_semen": "HOL-MAX-77"},
        {"number": "V004", "birth_date": iso(today - timedelta(days=2950)), "sex": "F", "status": "retired", "current_category_code": "COW", "sire_or_semen": "FLEC-ALP-55"},
    ]
    unified_ids: dict[str, int] = {}
    for anc in ancestors:
        cur = db.con.execute(
            "INSERT INTO animals(number, birth_date, sex, status, current_category_code, sire_or_semen) VALUES(?,?,?,?,?,?)",
            (anc["number"], anc["birth_date"], anc["sex"], anc["status"], anc["current_category_code"], anc["sire_or_semen"]),
        )
        unified_ids[anc["number"]] = int(cur.lastrowid)
    db.con.commit()

    # 4. Cows (14 cows covering every repro phase, breed, and alert condition)
    cows_spec = [
        # (number, race, lact, prev_calv_d, last_calv_d, heat1_d, ias_d, iaf_d, dry_d, weight, dam_num, sire, notes)
        ("V101", "H", 3, 405, 22, None, [], None, None, 655.0, "V001", "HOL-TITAN-01", "Vêlage récent sans complication"),
        ("V102", "H", 2, 460, 68, None, [], None, None, 635.0, "V001", "HOL-ATLAS-02", "En attente de première chaleur"),
        ("V103", "M", 4, 455, 75, None, [], None, None, 670.0, "V002", "MONT-JURA-03", "Forte laitière Montbéliarde"),
        ("V104", "H", 2, 430, 48, 24, [], None, None, 625.0, "V003", "HOL-TITAN-01", "Chaleur observée, prête pour IA"),
        ("V105", "F", 3, 470, 85, 42, [19], None, None, 645.0, "V004", "FLEC-ALPS-04", "Surveiller retour en chaleur (~21 j)"),
        ("V106", "H", 1, None, 125, 78, [75, 51], None, None, 595.0, "V001", "HOL-ATLAS-02", "Deuxième IA effectuée, DG à planifier"),
        ("V107", "M", 3, 520, 140, 95, [90, 60], None, None, 665.0, "V002", "MONT-JURA-03", "DG en attente (> 44 j)"),
        ("V108", "H", 4, 550, 175, 125, [115], 115, None, 660.0, "V003", "HOL-TITAN-01", "Gestation confirmée, milieu de lactation"),
        ("V109", "B A", 2, 610, 240, 195, [180], 180, None, 640.0, "V004", "BA-BRUN-05", "Fin de lactation, gestation confirmée"),
        ("V110", "H", 3, 640, 275, 230, [215], 215, None, 675.0, "V001", "HOL-ATLAS-02", "Tarissement prévu dans 7 jours"),
        ("V111", "M", 2, 650, 280, 232, [218], 218, None, 650.0, "V002", "MONT-JURA-03", "Tarissement proche"),
        ("V112", "H", 5, 700, 325, 265, [250], 250, 28, 690.0, "V003", "HOL-TITAN-01", "Tarie au box préparation"),
        ("V113", "H", 3, 710, 340, 288, [272], 272, 50, 685.0, "V001", "HOL-ATLAS-02", "Vêlage imminent (J-10)"),
        ("V114", "F", 2, 725, 350, 300, [284], 284, 55, 678.0, "V004", "FLEC-ALPS-04", "Vêlage très proche (J-6)"),
        ("V115", "M", 6, 730, 360, None, [], None, 18, 695.0, "V002", "MONT-JURA-03", "Vache tarie en fin de cycle"),
    ]

    cow_ids: dict[str, int] = {}
    cow_meta: dict[str, tuple] = {}
    for row in cows_spec:
        num, race, lact, prev_d, last_d, heat_d, ias_d, iaf_d, dry_d, wt, dam_num, sire, notes = row
        payload: dict = {
            "number": num,
            "race": race,
            "lactation_no": lact,
            "prev_calving": iso(today - timedelta(days=prev_d)) if prev_d else None,
            "last_calving": iso(today - timedelta(days=last_d)) if last_d else None,
            "heat1": iso(today - timedelta(days=heat_d)) if heat_d else None,
            "iaf": iso(today - timedelta(days=iaf_d)) if iaf_d else None,
            "dry_date": iso(today - timedelta(days=dry_d)) if dry_d else None,
            "notes": notes,
        }
        for idx, d_off in enumerate(ias_d, 1):
            payload[f"ia{idx}"] = iso(today - timedelta(days=d_off))
        cid = db.insert("cows", payload)
        cow_ids[num] = cid
        cow_meta[num] = row

        # Birth estimate based on lactation number (~26 months + 13 months/lact)
        approx_age_days = 780 + lact * 390
        cur = db.con.execute(
            "INSERT INTO animals(number, dam_id, sire_or_semen, birth_date, sex, status, current_category_code) "
            "VALUES(?,?,?,?,?,?,?)",
            (num, unified_ids.get(dam_num), sire, iso(today - timedelta(days=approx_age_days)), "F", "active", "COW"),
        )
        u_id = int(cur.lastrowid)
        unified_ids[num] = u_id

        # Unified repro_events
        if last_d:
            db.con.execute(
                "INSERT INTO repro_events(animal_id, event_type, date, notes) VALUES(?,?,?,?)",
                (u_id, "calving", iso(today - timedelta(days=last_d)), "Vêlage"),
            )
        if heat_d:
            db.con.execute(
                "INSERT INTO repro_events(animal_id, event_type, date, notes) VALUES(?,?,?,?)",
                (u_id, "heat", iso(today - timedelta(days=heat_d)), "Chaleur détectée"),
            )
        for d_off in ias_d:
            res = "Positif" if (iaf_d and d_off == iaf_d) else ("Négatif" if len(ias_d) > 1 and d_off == ias_d[0] else None)
            db.con.execute(
                "INSERT INTO repro_events(animal_id, event_type, date, sire_or_semen, inseminator, result) VALUES(?,?,?,?,?,?)",
                (u_id, "ai", iso(today - timedelta(days=d_off)), sire, "Dr. Mansouri", res),
            )
        if iaf_d:
            db.con.execute(
                "INSERT INTO repro_events(animal_id, event_type, date, result, notes) VALUES(?,?,?,?,?)",
                (u_id, "pregnancy_check", iso(today - timedelta(days=max(1, iaf_d - 38))), "Positif", "Échographie positive"),
            )

        # Cow weight
        db.add_weight("cow", cid, today - timedelta(days=5), wt, "Pesée de contrôle")

    db.con.commit()
    db.assign_cows_to_groups(today)

    # 5. Heifers (6 heifers across C2..C6)
    heifers_spec = [
        # (number, age_days, ias_d, iaf_d, dam_num, sire, notes, weights_series)
        ("G201", 155, [], None, "V108", "HOL-TITAN-01", "Croissance régulière en lot C2", [(155, 41), (95, 76), (40, 118), (4, 148)]),
        ("G202", 245, [], None, "V109", "BA-BRUN-05", "Lot C3, bonne conformation", [(245, 42), (160, 98), (75, 162), (4, 214)]),
        ("G203", 330, [], None, "V110", "HOL-ATLAS-02", "Lot C4, approche de l'âge de mise à la reproduction", [(330, 40), (220, 118), (110, 205), (4, 286)]),
        ("G204", 440, [], None, "V112", "HOL-TITAN-01", "Génisse de remplacement prête à inséminer", [(440, 42), (300, 145), (150, 260), (4, 345)]),
        ("G205", 520, [50], None, "V113", "HOL-ATLAS-02", "Inséminée il y a 50 j, diagnostic à faire", [(520, 41), (360, 158), (180, 290), (4, 392)]),
        ("G206", 670, [271], 271, "V114", "FLEC-ALPS-04", "Génisse gestante, vêlage proche (J-11)", [(670, 43), (450, 192), (240, 340), (4, 495)]),
    ]
    heifer_ids: dict[str, int] = {}
    for num, age_d, ias_d, iaf_d, dam_num, sire, notes, wt_series in heifers_spec:
        bdate = today - timedelta(days=age_d)
        payload = {"number": num, "birth": iso(bdate), "iaf": iso(today - timedelta(days=iaf_d)) if iaf_d else None, "notes": notes}
        for idx, d_off in enumerate(ias_d, 1):
            payload[f"ia{idx}"] = iso(today - timedelta(days=d_off))
        hid = db.insert("heifers", payload)
        heifer_ids[num] = hid

        cat = "C6" if iaf_d else db._category_for_legacy_record(iso(bdate))
        pen_id = pen_ids.get(cat)
        cur = db.con.execute(
            "INSERT INTO animals(number, dam_id, sire_or_semen, birth_date, sex, status, current_category_code, current_pen_id) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (num, unified_ids.get(dam_num), sire, iso(bdate), "F", "active", cat, pen_id),
        )
        u_id = int(cur.lastrowid)
        unified_ids[num] = u_id

        for d_off in ias_d:
            db.con.execute(
                "INSERT INTO repro_events(animal_id, event_type, date, sire_or_semen, inseminator, result) VALUES(?,?,?,?,?,?)",
                (u_id, "ai", iso(today - timedelta(days=d_off)), sire, "Dr. Mansouri", "Positif" if iaf_d else None),
            )
        if iaf_d:
            db.con.execute(
                "INSERT INTO repro_events(animal_id, event_type, date, result, notes) VALUES(?,?,?,?,?)",
                (u_id, "pregnancy_check", iso(today - timedelta(days=iaf_d - 40)), "Positif", "Gestation confirmée"),
            )
        for days_ago, w_kg in wt_series:
            d_w = today - timedelta(days=days_ago)
            db.con.execute(
                "INSERT OR REPLACE INTO weights(animal_type, animal_id, day, weight, date, weight_kg, details) "
                "VALUES('heifer',?,?,?,?,?,?)",
                (hid, iso(d_w), w_kg, iso(d_w), w_kg, "Pesée de suivi"),
            )
    db.con.commit()

    # 6. Calves (5 calves including C1 and weaning-due)
    calves_spec = [
        # (number, sex, mother, age_d, sire, notes, weights_series)
        ("VX301", "Femelle", "V101", 22, "HOL-TITAN-01", "Veau femelle vigoureux", [(22, 41.0), (10, 48.0), (2, 54.5)]),
        ("VX302", "Mâle", "V104", 48, "HOL-ATLAS-02", "Veau mâle d'engraissement", [(48, 43.0), (25, 58.0), (2, 74.0)]),
        ("VX303", "Femelle", "V102", 68, "HOL-TITAN-01", "Bonne croissance C1", [(68, 39.5), (35, 62.0), (2, 84.5)]),
        ("VX304", "Mâle", "V103", 78, "MONT-JURA-03", "Sevrage prévu dans 12 jours", [(78, 44.0), (40, 68.0), (2, 93.0)]),
        ("VX305", "Femelle", "V105", 105, "FLEC-ALPS-04", "Croissance légèrement sous cible (test GMQ)", [(105, 40.0), (55, 63.0), (2, 87.0)]),
    ]
    calf_ids: dict[str, int] = {}
    for num, sex, mother, age_d, sire, notes, wt_series in calves_spec:
        bdate = today - timedelta(days=age_d)
        cid = db.insert("calves", {
            "number": num,
            "sex": sex,
            "mother": mother,
            "birth": iso(bdate),
            "notes": notes,
        })
        calf_ids[num] = cid
        cat = "C2" if age_d >= 90 else "C1"
        sex_short = "F" if sex.startswith("F") else "M"
        pen_id = pen_ids.get(cat)
        cur = db.con.execute(
            "INSERT INTO animals(number, dam_id, sire_or_semen, birth_date, sex, status, current_category_code, current_pen_id) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (num, unified_ids.get(mother), sire, iso(bdate), sex_short, "active", cat, pen_id),
        )
        u_id = int(cur.lastrowid)
        unified_ids[num] = u_id
        for days_ago, w_kg in wt_series:
            d_w = today - timedelta(days=days_ago)
            db.con.execute(
                "INSERT OR REPLACE INTO weights(animal_type, animal_id, day, weight, date, weight_kg, details) "
                "VALUES('calf',?,?,?,?,?,?)",
                (cid, iso(d_w), w_kg, iso(d_w), w_kg, "Pesée veau"),
            )
    db.con.commit()

    # Sample pen movements & category history
    db.con.execute(
        "INSERT INTO category_history(animal_id, from_code, to_code, date) VALUES(?,?,?,?)",
        (unified_ids["VX305"], "C1", "C2", iso(today - timedelta(days=15))),
    )
    db.con.execute(
        "INSERT INTO pen_movements(animal_id, from_pen_id, to_pen_id, date, reason) VALUES(?,?,?,?,?)",
        (unified_ids["VX305"], pen_ids["C1"], pen_ids["C2"], iso(today - timedelta(days=15)), "Passage en lot 3–6 mois"),
    )
    db.con.commit()

    # 7. Daily herd milk (60 days) & individual cow milk (35 days)
    for d_off in range(59, -1, -1):
        d = today - timedelta(days=d_off)
        lactating = 11 if d_off < 30 else 12
        # Smooth realistic milk curve + slight day-to-day variation
        base_per_cow = 26.8 + 1.4 * ((d_off % 7) - 3) / 3.0 + (0.6 if d_off < 20 else 0.0)
        total_produced = round(lactating * base_per_cow, 1)
        calves_cnt = 4 if d_off < 22 else 3
        calves_milk = round(calves_cnt * 6.0, 1)
        self_milk = 4.0
        delivered = round(max(total_produced - calves_milk - self_milk, 0.0), 1)
        db.con.execute(
            "INSERT OR REPLACE INTO milk(day, lactating, delivered, calves_count, calves_milk, self_milk) "
            "VALUES(?,?,?,?,?,?)",
            (iso(d), lactating, delivered, calves_cnt, calves_milk, self_milk),
        )

    cow_yields = {
        "V101": 34.5, "V102": 32.0, "V103": 30.5, "V104": 33.0, "V105": 29.0,
        "V106": 26.5, "V107": 25.0, "V108": 24.0, "V109": 18.5, "V110": 15.0, "V111": 14.0,
    }
    for num, base_l in cow_yields.items():
        for d_off in range(34, -1, -1):
            d = today - timedelta(days=d_off)
            jitter = ((hash((num, d_off)) % 15) - 7) * 0.25
            liters = round(max(6.0, base_l + jitter), 1)
            # Deliberate drop on V106 today to exercise sudden-milk-drop detection
            if num == "V106" and d_off == 0:
                liters = 16.0
            fat = round(3.85 + ((hash((num, d_off, 1)) % 7) - 3) * 0.08, 2)
            prot = round(3.25 + ((hash((num, d_off, 2)) % 5) - 2) * 0.05, 2)
            scc = 420.0 if (num == "V106" and d_off <= 3) else round(120.0 + (hash((num, d_off, 3)) % 90), 0)
            db.con.execute(
                "INSERT OR REPLACE INTO cow_milk(cow_number, day, liters, fat, protein, somatic_cell_count) "
                "VALUES(?,?,?,?,?,?)",
                (num, iso(d), liters, fat, prot, scc),
            )
    db.con.commit()

    # 8. Health events & campaigns
    db.add_health_event(
        "cow", cow_ids["V106"], "mastitis", today - timedelta(days=2),
        details="Mammite quartier arrière droit — traitement intramammaire",
        withdrawal_until=today + timedelta(days=4), somatic_cell_count=480.0,
    )
    db.add_health_event(
        "cow", cow_ids["V104"], "treatment", today - timedelta(days=1),
        details="Antibiotique suite blessure onglon",
        withdrawal_until=today + timedelta(days=3),
    )
    db.add_health_event(
        "cow", cow_ids["V101"], "vet_visit", today - timedelta(days=18),
        details="Contrôle post-partum normal",
    )
    db.add_health_event(
        "cow", cow_ids["V108"], "somatic_cell_count", today - timedelta(days=12),
        details="Contrôle laitier mensuel", somatic_cell_count=145.0,
    )
    db.add_health_event(
        "cow", cow_ids["V110"], "somatic_cell_count", today - timedelta(days=6),
        details="Contrôle avant tarissement", somatic_cell_count=190.0,
    )
    db.add_health_event(
        "heifer", heifer_ids["G204"], "vaccination", today - timedelta(days=25),
        details="Rappel BVD / IBR",
    )

    # Extra repro events in `events` table (with sire & inseminator)
    db.add_event(
        "cow", cow_ids["V105"], "insemination", today - timedelta(days=19),
        details="IA1 sur chaleur observée", sire="FLEC-ALPS-04", inseminator="Dr. Mansouri",
    )
    db.add_event(
        "cow", cow_ids["V106"], "insemination", today - timedelta(days=51),
        details="IA2", sire="HOL-ATLAS-02", inseminator="Dr. Mansouri",
    )
    db.add_event(
        "cow", cow_ids["V108"], "pregnancy_check", today - timedelta(days=75),
        details="Échographie J+40", result="Positif (gestante)",
    )

    db.add_health_campaign("Vaccination fièvre aphteuse (FMD)", "Vaccination officielle", today + timedelta(days=10), "Tout le cheptel > 3 mois")
    db.add_health_campaign("Dépistage Brucellose & Tuberculose", "Dépistage", today + timedelta(days=22), "Prises de sang annuelles")
    db.add_health_campaign("Déparasitage d'automne", "Autre", today - timedelta(days=45), "Génisses et taries")

    # 9. Care tasks
    db.add_care_task("cow", cow_ids["V107"], "Parage préventif des onglons", today - timedelta(days=2), "Sabot postérieur gauche")
    db.add_care_task("cow", cow_ids["V106"], "Contrôle mammite post-traitement", today, "Test CMT avant fin de retrait")
    db.add_care_task("heifer", heifer_ids["G205"], "Échographie de gestation (J+50)", today + timedelta(days=2), "Vérifier IA1")
    db.add_care_task("cow", cow_ids["V114"], "Préparer box de vêlage", today + timedelta(days=4), "Litière propre + surveillance")
    db.add_care_task("herd", 0, "Désinfection de la salle de traite", today + timedelta(days=7), "Nettoyage mensuel complet")
    done_task = db.add_care_task("calf", calf_ids["VX301"], "Pose boucle auriculaire", today - timedelta(days=15), "Identification effectuée")
    db.update("care_tasks", done_task, {"completed": 1})

    # 10. Fodder stock, feeds, rations, plots, suppliers
    stock_levels = {
        0: (45.0, 12.0),   # Ensilage Méteil
        1: (28.0, 8.0),    # Luzerne enrubannée
        2: (650.0, 140.0), # Paille
        3: (52.0, 15.0),   # Ensilage maïs
        4: (120.0, 35.0),  # Aliment VL 22%
        6: (80.0, 18.0),   # Maïs floconné
        7: (35.0, 6.0),    # Soja
        8: (250.0, 40.0),  # Mélasse
        10: (320.0, 75.0), # Luzerne foin
        11: (60.0, 15.0),  # Son de blé
        12: (45.0, 10.0),  # Aliment VL 18%
        16: (800.0, 280.0),# Lait
        17: (200.0, 30.0), # CMV Vaches
        18: (150.0, 20.0), # Bicarbonate
        19: (150.0, 25.0), # Carbonate de calcium
        20: (100.0, 15.0), # Phosphate monocalcique
        21: (25.0, 4.0),   # Capteur de mycotoxines
        22: (120.0, 18.0), # CMV Veaux
    }
    for fidx, (stk, cons) in stock_levels.items():
        db.con.execute(
            "UPDATE fodder_feeds SET stock_units=?, actual_consumed_units=? WHERE idx=?",
            (stk, cons, fidx),
        )
    db.con.commit()
    db.sync_fodder_feeds_to_ration()

    # Set current active ration quantities in `feeds` so Ration totals & cost/L compute out of the box
    active_ration_kg = {
        3: 18.0,  # Ensilage maïs
        0: 12.0,  # Ensilage Méteil
        10: 3.5,  # Luzerne foin
        2: 1.5,   # Paille
        4: 5.5,   # Aliment VL 22%
        6: 2.0,   # Maïs floconné
        7: 1.2,   # Soja
        17: 0.15, # CMV Vaches
    }
    for fidx, kg_qty in active_ration_kg.items():
        db.con.execute(
            "UPDATE feeds SET qty=?, analysis_date=? WHERE fodder_idx=?",
            (kg_qty, iso(today - timedelta(days=30)), fidx),
        )
    db.con.commit()

    # Save 2 historical rations (rations + ration_items)
    feed_by_fidx = {int(r["fodder_idx"]): r["id"] for r in db.rows("feeds") if r.get("fodder_idx") is not None}
    db.save_ration(
        "Haute production (30 L)",
        [{"id": feed_by_fidx[k], "kg_brut": v} for k, v in active_ration_kg.items() if k in feed_by_fidx],
        date_value=today - timedelta(days=7),
        notes="Ration pic de lactation validée",
        physio_state="early_lactation",
    )
    db.save_ration(
        "Vaches taries (0 L)",
        [{"id": feed_by_fidx[2], "kg_brut": 6.0}, {"id": feed_by_fidx[3], "kg_brut": 8.0}, {"id": feed_by_fidx[10], "kg_brut": 2.5}, {"id": feed_by_fidx[6], "kg_brut": 1.0}],
        date_value=today - timedelta(days=14),
        notes="Ration préparation vêlage",
        physio_state="dry_period",
    )

    # Fodder plots, suppliers, supply lines, and herd link
    db.fodder_seed_from_herd()
    plots = [
        {"label": "Parcelle Nord — Ensilage maïs", "crop_feed_idx": 3, "area_ha": 6.5, "sowing_date": iso(today - timedelta(days=45)), "harvest_date": iso(today + timedelta(days=55)), "yield_fresh_t_ha": 46.0, "yield_dm_t_ha": 14.7, "storage_loss_pct": 10.0},
        {"label": "Parcelle Sud — Luzerne foin", "crop_feed_idx": 10, "area_ha": 4.0, "sowing_date": iso(today - timedelta(days=210)), "harvest_date": iso(today + timedelta(days=18)), "yield_fresh_t_ha": 8.5, "yield_dm_t_ha": 7.5, "storage_loss_pct": 5.0},
        {"label": "Parcelle Est — Ensilage Méteil", "crop_feed_idx": 0, "area_ha": 7.5, "sowing_date": iso(today - timedelta(days=60)), "harvest_date": iso(today + timedelta(days=110)), "yield_fresh_t_ha": 24.0, "yield_dm_t_ha": 8.4, "storage_loss_pct": 10.0},
    ]
    for p in plots:
        db.fodder_save_plot(p)

    sup1 = db.fodder_save_supplier({"name": "Coopérative Aliments Centre", "phone": "0550 12 34 56", "payment_term_days": 30, "note": "Concentrés VL & maïs"})
    sup2 = db.fodder_save_supplier({"name": "Ferme Fourrages Mitidja", "phone": "0661 78 90 12", "payment_term_days": 15, "note": "Paille et foin de luzerne"})
    sup3 = db.fodder_save_supplier({"name": "VetAgro Minéraux", "phone": "0770 45 67 89", "payment_term_days": 45, "note": "CMV et additifs"})

    supply_lines = [
        {"supplier_id": sup1, "feed_idx": 4, "share_pct": 100.0, "agreed_price_per_kg": 54.0, "delivered_units": 120.0, "delivery_date": iso(today - timedelta(days=32)), "paid_amount": 500000.0},
        {"supplier_id": sup1, "feed_idx": 6, "share_pct": 100.0, "agreed_price_per_kg": 18.0, "delivered_units": 80.0, "delivery_date": iso(today - timedelta(days=20)), "paid_amount": 144000.0},
        {"supplier_id": sup2, "feed_idx": 2, "share_pct": 100.0, "agreed_price_per_kg": 25.0, "delivered_units": 650.0, "delivery_date": iso(today - timedelta(days=12)), "paid_amount": 200000.0},
        {"supplier_id": sup2, "feed_idx": 10, "share_pct": 100.0, "agreed_price_per_kg": 45.0, "delivered_units": 320.0, "delivery_date": iso(today - timedelta(days=25)), "paid_amount": 288000.0},
        {"supplier_id": sup3, "feed_idx": 17, "share_pct": 100.0, "agreed_price_per_kg": 220.0, "delivered_units": 200.0, "delivery_date": iso(today - timedelta(days=15)), "paid_amount": 44000.0},
    ]
    for sl in supply_lines:
        db.fodder_save_supply_line(sl)

    # 11. Milk center payments, costs, and transactions (last 90 days)
    payments = [
        (75, 4450.0, 63.0, 280350.0, "Laiterie Tell — quinzaine 1"),
        (60, 4580.0, 63.0, 288540.0, "Laiterie Tell — quinzaine 2"),
        (45, 4720.0, 65.0, 306800.0, "Laiterie Tell — quinzaine 3"),
        (30, 4810.0, 65.0, 312650.0, "Laiterie Tell — quinzaine 4"),
        (15, 4690.0, 65.0, 304850.0, "Laiterie Tell — quinzaine 5"),
        (2, 4320.0, 65.0, 200000.0, "Laiterie Tell — acompte quinzaine courante"),
    ]
    for d_off, liters, ppl, paid, details in payments:
        db.record_milk_payment(today - timedelta(days=d_off), liters, ppl, paid, details)

    cost_rows = [
        (70, "feed", 185000.0, "COW", "Achat concentré VL 22% et maïs"),
        (55, "labor", 95000.0, "COW", "Salaires vachers"),
        (42, "energy", 28500.0, None, "Électricité salle de traite & pompage"),
        (35, "feed", 142000.0, "COW", "Complément fourrages et minéraux"),
        (24, "bedding", 32000.0, "C1", "Paille litière nurserie"),
        (16, "vet", 18500.0, "COW", "Visites vétérinaires et soins"),
        (8, "labor", 95000.0, "COW", "Salaires mensuels"),
        # Heifer-specific costs for replacement cost KPI
        (65, "feed", 24000.0, "G205", "Aliment croissance génisse G205"),
        (30, "vet", 4500.0, "G205", "Insémination et suivi G205"),
        (60, "feed", 31000.0, "G206", "Ration préparation vêlage G206"),
        (20, "vet", 6200.0, "G206", "Vaccination & minéraux pré-vêlage G206"),
    ]
    for d_off, cat, amt, grp, notes in cost_rows:
        db.insert("costs", {
            "date": iso(today - timedelta(days=d_off)),
            "category": cat,
            "amount": amt,
            "animal_group_code": grp,
            "notes": notes,
        })

    tx_rows = [
        (40, "Aliment", 145000.0, "herd", 0, "Livraison concentré VL 22%"),
        (25, "Main-d'œuvre", 95000.0, "herd", 0, "Salaires équipe d'élevage"),
        (19, "Insémination", 3500.0, "cow", cow_ids["V105"], "Dose semence FLEC-ALPS-04 + acte"),
        (12, "Vétérinaire", 6800.0, "cow", cow_ids["V106"], "Traitement mammite + analyse"),
        (8, "Vétérinaire", 4200.0, "cow", cow_ids["V104"], "Soin onglon et antibiotique"),
        (18, "Insémination", 3500.0, "heifer", heifer_ids["G205"], "IA génisse G205"),
        (10, "Autre", 14500.0, "herd", 0, "Consommables salle de traite (gobelets, désinfectant)"),
    ]
    for d_off, cat, amt, a_type, a_id, desc in tx_rows:
        db.add_transaction(today - timedelta(days=d_off), cat, amt, description=desc, animal_type=a_type, animal_id=a_id)

    # 12. Effectif mensuel & expected births
    def shift_month(base: date, delta_months: int) -> str:
        y = base.year + (base.month - 1 + delta_months) // 12
        m = (base.month - 1 + delta_months) % 12 + 1
        return f"{y:04d}-{m:02d}"

    cur_month = shift_month(today, 0)
    prev1 = shift_month(today, -1)
    prev2 = shift_month(today, -2)

    db.seed_effectif_from_animals(cur_month)
    for m_str, delta_c1, delta_cow in ((prev1, -1, 0), (prev2, -2, -1)):
        hist_counts = {"C1": 3 + delta_c1, "C2": 2, "C3": 1, "C4": 1, "C5": 2, "C6": 1, "COW": 14 + delta_cow}
        for cat, cnt in hist_counts.items():
            db.set_effectif(m_str, cat, max(0, cnt), "Historique initial")

    for sug in db.expected_calving_suggestions(today):
        db.set_expected_birth(sug["date"], sug["cows"], "Vêlage prévu (suggestion)")

    # 13. Notifications & unified alerts
    cfg = db.settings()
    entries = L.alert_entries(
        db.rows("cows"), db.rows("heifers"), db.rows("calves"), today, cfg,
        health_events=db.health_events(),
        campaigns=db.rows("health_campaigns"),
        reproduction_events=db.all_events(),
        cow_milk=db.all_cow_milk(),
        tasks=db.rows("care_tasks"),
    )
    for entry in entries[:15]:
        db.add_notification(entry["key"], entry["category"], entry["severity"], entry["title"], entry["message"])

    db.add_alert("mastitis_withdrawal", "Vache V106 : lait à écarter suite mammite", animal_id=unified_ids["V106"], severity="critical", due_date=today + timedelta(days=4))
    db.add_alert("calving_soon", "Vache V114 : vêlage prévu dans 6 jours", animal_id=unified_ids["V114"], severity="warning", due_date=today + timedelta(days=6))
    db.add_alert("gmq_below_target", "Veau VX305 : GMQ en dessous de l'objectif C2", animal_id=unified_ids["VX305"], severity="info", due_date=today)

    # 14. Saved monthly report
    rep = reports_service.herd_report(db, "monthly", today)
    db.save_report(rep)

    summary = {
        "cows": db.count("cows"),
        "heifers": db.count("heifers"),
        "calves": db.count("calves"),
        "animals": db.count("animals"),
        "milk_days": db.count("milk"),
        "cow_milk_rows": db.count("cow_milk"),
        "weights": db.count("weights"),
        "events": db.count("events"),
        "care_tasks": db.count("care_tasks"),
        "costs": db.count("costs"),
        "transactions": db.count("transactions"),
        "milk_center_payments": db.count("milk_center_payments"),
        "notifications": db.count("notifications"),
        "reports": db.count("reports"),
    }
    db.con.close()
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed realistic dairy herd test data.")
    parser.add_argument("--db", default=str(ROOT / "Data" / "troupeau.db"))
    parser.add_argument("--reset", action="store_true", help="Delete existing DB and recreate from scratch")
    args = parser.parse_args()
    res = seed(Path(args.db), reset=args.reset)
    print("Seeded successfully:", res)


if __name__ == "__main__":
    main()
