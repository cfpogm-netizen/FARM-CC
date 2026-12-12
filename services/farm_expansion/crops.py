"""Culture des récoltes & export entrepôt — extrait de services/farm_expansion.py (comportement inchangé).
"""
from __future__ import annotations

from datetime import date, timedelta

from ._base import _pos

from .warehouse import adjust_warehouse_item


# ------------------------------------------------------------ crop cultivation
def crop_overview(db, code: str) -> dict:
    crop_row = db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone()
    if not crop_row:
        raise ValueError(f"Culture introuvable : {code}")
    crop = dict(crop_row)

    cultivations = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM crop_cultivations WHERE crop_type_code=? ORDER BY status='active' DESC, id DESC",
            (code,),
        ).fetchall()
    ]
    cult_map = {c["id"]: c["field_name"] for c in cultivations}
    cult_ids = list(cult_map.keys())

    care_logs: list[dict] = []
    if cult_ids:
        ph = ",".join("?" for _ in cult_ids)
        care_logs = [
            dict(r)
            for r in db.con.execute(
                f"SELECT * FROM crop_care_logs WHERE cultivation_id IN ({ph}) ORDER BY log_date DESC, id DESC LIMIT 120",
                cult_ids,
            ).fetchall()
        ]
        for lg in care_logs:
            lg["field_name"] = cult_map.get(lg["cultivation_id"], "—")

    harvests = [
        dict(r)
        for r in db.con.execute(
            "SELECT * FROM crop_harvests WHERE crop_type_code=? ORDER BY harvest_date DESC, id DESC LIMIT 80",
            (code,),
        ).fetchall()
    ]
    for h in harvests:
        h["field_name"] = cult_map.get(h["cultivation_id"], "—")

    wh_supplies = [
        dict(r)
        for r in db.con.execute(
            "SELECT id, name, category, quantity, unit, unit_cost FROM warehouse_items WHERE quantity > 0 ORDER BY name"
        ).fetchall()
    ]
    total_area = round(sum(float(c.get("area_ha") or 0) for c in cultivations if c.get("status") != "archived"), 2)
    total_net_kg = round(sum(float(h.get("net_yield_kg") or 0) for h in harvests), 2)
    exported_kg = round(sum(float(h.get("net_yield_kg") or 0) for h in harvests if h.get("exported_to_storage")), 2)

    return {
        "crop": crop,
        "cultivations": cultivations,
        "care_logs": care_logs,
        "harvests": harvests,
        "warehouse_supplies": wh_supplies,
        "kpis": {
            "active_plots": len([c for c in cultivations if c.get("status") == "active"]),
            "total_area_ha": total_area,
            "total_net_yield_kg": total_net_kg,
            "exported_to_storage_kg": exported_kg,
            "total_cost": round(sum(float(c.get("production_cost") or 0) for c in cultivations), 2),
        },
    }


def save_crop_cultivation(db, data: dict) -> dict:
    code = str(data.get("crop_type_code") or "").strip()
    crop = db.con.execute("SELECT * FROM crop_types WHERE code=?", (code,)).fetchone()
    if not crop:
        raise ValueError("Culture introuvable.")
    field_name = str(data.get("field_name") or "").strip()
    if not field_name:
        raise ValueError("Le nom de la parcelle / champ est obligatoire.")
    area = _pos(data.get("area_ha"), "Surface (ha)", 1.0)
    if area <= 0:
        raise ValueError("La surface doit être supérieure à 0.")
    planting_date = str(data.get("planting_date") or "").strip() or None
    exp_harvest = str(data.get("expected_harvest_date") or "").strip() or None
    if planting_date and not exp_harvest:
        try:
            pd = date.fromisoformat(planting_date[:10])
            exp_harvest = (pd + timedelta(days=int(crop["growth_days"] or 90))).isoformat()
        except ValueError:
            pass
    stage = str(data.get("growth_stage") or "seeded").strip()
    rate = _pos(data.get("expected_yield_rate"), "Rendement estimé (kg/ha)", float(crop["expected_yield_per_ha"] or 0))
    status = str(data.get("status") or "active").strip()
    cost = _pos(data.get("production_cost"), "Coût de production", 0.0)
    notes = str(data.get("notes") or "").strip() or None

    row_id = data.get("id")
    if row_id not in (None, "", 0, "0"):
        db.con.execute(
            """UPDATE crop_cultivations SET field_name=?, area_ha=?, planting_date=?, expected_harvest_date=?,
               growth_stage=?, expected_yield_rate=?, status=?, production_cost=?, notes=? WHERE id=?""",
            (field_name, area, planting_date, exp_harvest, stage, rate, status, cost, notes, int(row_id)),
        )
        new_id = int(row_id)
    else:
        cur = db.con.execute(
            """INSERT INTO crop_cultivations(
                crop_type_code, field_name, area_ha, planting_date, expected_harvest_date,
                growth_stage, expected_yield_rate, status, production_cost, notes
            ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (code, field_name, area, planting_date, exp_harvest, stage, rate, status, cost, notes),
        )
        new_id = int(cur.lastrowid)
        if cost > 0:
            db.con.execute(
                """INSERT INTO transactions(day, category, animal_type, animal_id, description, amount, tx_type, scope, crop_type_code)
                   VALUES(?,?,?,?,?,?, 'expense', 'crop', ?)""",
                (planting_date or date.today().isoformat(), "Autre", "herd", 0, f"Culture {crop['name_fr']} — {field_name}", cost, code),
            )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM crop_cultivations WHERE id=?", (new_id,)).fetchone())


def save_crop_care(db, data: dict) -> dict:
    cult_id = int(data.get("cultivation_id") or 0)
    cult = db.con.execute("SELECT * FROM crop_cultivations WHERE id=?", (cult_id,)).fetchone()
    if not cult:
        raise ValueError("Parcelle de culture introuvable.")
    log_type = str(data.get("log_type") or "irrigation").strip()
    log_date = str(data.get("log_date") or date.today().isoformat()).strip()
    product = str(data.get("product_used") or "").strip()
    qty = _pos(data.get("quantity"), "Quantité", 0.0)
    unit = str(data.get("unit") or "kg").strip() or "kg"
    cost = _pos(data.get("cost"), "Coût", 0.0)
    wh_id = int(data["warehouse_item_id"]) if data.get("warehouse_item_id") not in (None, "", 0, "0") else None
    notes = str(data.get("notes") or "").strip() or None

    cur = db.con.execute(
        """INSERT INTO crop_care_logs(
            cultivation_id, log_type, log_date, product_used, quantity, unit, cost, warehouse_item_id, notes
        ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (cult_id, log_type, log_date, product, qty, unit, cost, wh_id, notes),
    )
    new_id = int(cur.lastrowid)
    if wh_id and qty > 0 and data.get("deduct_stock"):
        adjust_warehouse_item(
            db, wh_id, -qty, "out",
            reason=f"Soin culture ({cult['crop_type_code']} · {cult['field_name']})",
            ref_type="crop_care_logs", ref_id=new_id, movement_date=log_date,
        )
    if cost > 0:
        db.con.execute(
            "UPDATE crop_cultivations SET production_cost = COALESCE(production_cost,0) + ? WHERE id=?",
            (cost, cult_id),
        )
        db.con.execute(
            """INSERT INTO transactions(day, category, animal_type, animal_id, description, amount, tx_type, scope, crop_type_code)
               VALUES(?,?,?,?,?,?, 'expense', 'crop', ?)""",
            (log_date, "Autre", "herd", 0, f"Soin {log_type} ({cult['field_name']})", cost, cult["crop_type_code"]),
        )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM crop_care_logs WHERE id=?", (new_id,)).fetchone())


from backend.code_preload import compute_yield_harvest
from backend.code_preload.default_values import CROP_DEFAULTS


def calculate_harvest_yield(data: dict) -> dict:
    return compute_yield_harvest(
        data,
        moisture_threshold_pct=CROP_DEFAULTS["moisture_threshold_pct"],
        max_moisture_pct=CROP_DEFAULTS["max_moisture_pct"],
        max_loss_pct=CROP_DEFAULTS["max_loss_pct"],
    )


def export_harvest_to_storage(db, harvest_id: int, location: str = "", min_stock_threshold: float = 0.0) -> dict:
    h = db.con.execute("SELECT * FROM crop_harvests WHERE id=?", (int(harvest_id),)).fetchone()
    if not h:
        raise ValueError("Lot de récolte introuvable.")
    if h["exported_to_storage"] and h["warehouse_item_id"]:
        item = db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (h["warehouse_item_id"],)).fetchone()
        if item:
            return {"harvest": dict(h), "warehouse_item": dict(item), "already_exported": True}

    crop = db.con.execute("SELECT * FROM crop_types WHERE code=?", (h["crop_type_code"],)).fetchone()
    crop_name = crop["name_fr"] if crop else h["crop_type_code"]
    qty = float(h["net_yield_kg"] or 0.0)
    if qty <= 0:
        raise ValueError("Le rendement net doit être supérieur à 0 pour être exporté vers le stockage.")
    unit_cost = round(float(h["production_cost"] or 0.0) / qty, 4) if float(h["production_cost"] or 0.0) > 0 else 0.0

    cur = db.con.execute(
        """INSERT INTO warehouse_items(
            batch_id, name, category, crop_type_code, source_harvest_id,
            quantity, unit, min_stock_threshold, unit_cost, harvest_date, location, notes
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            h["batch_id"],
            f"{crop_name} — {h['batch_id']}",
            "harvested_crop",
            h["crop_type_code"],
            int(harvest_id),
            qty,
            h["unit"] or "kg",
            _pos(min_stock_threshold, "Seuil", 0.0),
            unit_cost,
            h["harvest_date"],
            location.strip() or "Magasin principal",
            f"Exporté depuis Culture {crop_name} (lot {h['batch_id']})",
        ),
    )
    wh_id = int(cur.lastrowid)
    db.con.execute(
        """INSERT INTO warehouse_movements(
            item_id, movement_type, quantity_delta, balance_after, unit,
            ref_type, ref_id, reason, movement_date
        ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (
            wh_id, "harvest_export", qty, qty, h["unit"] or "kg",
            "crop_harvests", int(harvest_id), f"Export récolte {crop_name} ({h['batch_id']})", h["harvest_date"],
        ),
    )
    db.con.execute(
        "UPDATE crop_harvests SET exported_to_storage=1, warehouse_item_id=? WHERE id=?",
        (wh_id, int(harvest_id)),
    )
    db.con.commit()
    return {
        "harvest": dict(db.con.execute("SELECT * FROM crop_harvests WHERE id=?", (int(harvest_id),)).fetchone()),
        "warehouse_item": dict(db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (wh_id,)).fetchone()),
        "already_exported": False,
    }


def record_crop_harvest(db, data: dict) -> dict:
    cult_id = int(data.get("cultivation_id") or 0)
    cult = db.con.execute("SELECT * FROM crop_cultivations WHERE id=?", (cult_id,)).fetchone()
    if not cult:
        raise ValueError("Parcelle de culture introuvable.")

    harvest_date = str(data.get("harvest_date") or date.today().isoformat()).strip()
    calc_in = {
        "area_harvested_ha": data.get("area_harvested_ha") if data.get("area_harvested_ha") not in (None, "") else cult["area_ha"],
        "yield_rate": data.get("yield_rate") if data.get("yield_rate") not in (None, "") else cult["expected_yield_rate"],
        "gross_harvested_kg": data.get("gross_harvested_kg"),
        "bales_count": data.get("bales_count"),
        "moisture_pct": data.get("moisture_pct"),
        "loss_pct": data.get("loss_pct"),
        "production_cost": data.get("production_cost") if data.get("production_cost") not in (None, "") else cult["production_cost"],
    }
    calc = calculate_harvest_yield(calc_in)
    batch_id = str(data.get("batch_id") or "").strip()
    if not batch_id:
        seq = db.con.execute("SELECT COUNT(*) FROM crop_harvests").fetchone()[0] + 1
        batch_id = f"HARV-{cult['crop_type_code'].upper()[:4]}-{harvest_date.replace('-', '')}-{seq:03d}"

    cur = db.con.execute(
        """INSERT INTO crop_harvests(
            cultivation_id, crop_type_code, batch_id, harvest_date,
            area_harvested_ha, yield_rate, expected_yield_kg, gross_harvested_kg,
            bales_count, moisture_pct, loss_pct, net_yield_kg, unit,
            production_cost, exported_to_storage, notes
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)""",
        (
            cult_id, cult["crop_type_code"], batch_id, harvest_date,
            calc["area_harvested_ha"], calc["yield_rate"], calc["expected_yield_kg"], calc["gross_harvested_kg"],
            calc["bales_count"], calc["moisture_pct"], calc["loss_pct"], calc["net_yield_kg"],
            str(data.get("unit") or "kg"), calc["production_cost"], str(data.get("notes") or "").strip() or None,
        ),
    )
    harvest_id = int(cur.lastrowid)
    if data.get("mark_harvested", True):
        db.con.execute(
            "UPDATE crop_cultivations SET growth_stage='harvested', status='harvested' WHERE id=?",
            (cult_id,),
        )
    db.con.commit()

    if data.get("export_to_storage"):
        return export_harvest_to_storage(
            db, harvest_id,
            location=str(data.get("location") or "Magasin principal"),
            min_stock_threshold=_pos(data.get("min_stock_threshold"), "Seuil", 0.0),
        )
    return {
        "harvest": dict(db.con.execute("SELECT * FROM crop_harvests WHERE id=?", (harvest_id,)).fetchone()),
        "warehouse_item": None,
        "already_exported": False,
    }
