"""Warehouse core + fourrage & fournisseurs — extrait de services/farm_expansion.py (comportement inchangé).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from backend.code_preload import (
    compute_plot_net_yield,
    compute_stock_adjustment,
    evaluate_supply_due,
    is_low_stock,
)

from ._base import _f, _pos

from .migrations import _FODDER_MIGRATION_PREFIX


# ------------------------------------------------------------ warehouse core
def _low_stock_items(db) -> list[dict]:
    rows = db.con.execute(
        "SELECT * FROM warehouse_items WHERE min_stock_threshold > 0 AND quantity <= min_stock_threshold ORDER BY quantity ASC, name ASC"
    ).fetchall()
    return [dict(r) for r in rows]


def adjust_warehouse_item(
    db,
    item_id: int,
    quantity_delta: float,
    movement_type: str,
    reason: str = "",
    ref_type: str | None = None,
    ref_id: int | None = None,
    movement_date: str | None = None,
    created_by: str = "system",
) -> dict:
    row = db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (int(item_id),)).fetchone()
    if not row:
        raise ValueError("Article d'entrepôt introuvable.")
    delta = _f(quantity_delta, 0.0)
    new_qty = compute_stock_adjustment(row["quantity"], delta, row["name"], row["unit"] or "kg")
    mdate = movement_date or date.today().isoformat()
    db.con.execute(
        "UPDATE warehouse_items SET quantity=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
        (new_qty, int(item_id)),
    )
    db.con.execute(
        """INSERT INTO warehouse_movements(
            item_id, movement_type, quantity_delta, balance_after, unit,
            ref_type, ref_id, reason, movement_date, created_by
        ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            int(item_id), movement_type, delta, new_qty, row["unit"] or "kg",
            ref_type, ref_id, reason, mdate, created_by,
        ),
    )
    # Create/refresh low-stock notification when dropping under threshold
    thresh = float(row["min_stock_threshold"] or 0.0)
    if is_low_stock(new_qty, thresh) and delta < 0:
        db.add_notification(
            key=f"low_stock_{item_id}_{mdate}",
            category="stock",
            title=f"Stock faible — {row['name']}",
            message=f"Quantité restante : {new_qty:g} {row['unit']} (seuil minimal : {thresh:g} {row['unit']}).",
            severity="warning",
        )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (int(item_id),)).fetchone())


def warehouse_overview(db, category: str = "", low_only: bool = False, search: str = "") -> dict:
    params: list[Any] = []
    clauses = []
    if category and category != "all":
        clauses.append("category=?")
        params.append(category)
    if low_only:
        clauses.append("min_stock_threshold > 0 AND quantity <= min_stock_threshold")
    q_search = str(search or "").strip()
    if q_search:
        like = f"%{q_search}%"
        clauses.append("(name LIKE ? OR COALESCE(batch_id,'') LIKE ? OR COALESCE(location,'') LIKE ? OR COALESCE(notes,'') LIKE ?)")
        params.extend([like, like, like, like])
    where = ("WHERE " + " AND ".join(clauses)) if clauses else ""
    items = [
        dict(r)
        for r in db.con.execute(
            f"SELECT * FROM warehouse_items {where} ORDER BY category, name, id DESC", params
        ).fetchall()
    ]
    for it in items:
        q = float(it.get("quantity") or 0)
        th = float(it.get("min_stock_threshold") or 0)
        uc = float(it.get("unit_cost") or 0)
        it["is_low"] = is_low_stock(q, th)
        it["total_value"] = round(q * uc, 2)

    movements = [
        dict(r)
        for r in db.con.execute(
            """SELECT m.*, w.name AS item_name, w.batch_id AS batch_id
               FROM warehouse_movements m
               LEFT JOIN warehouse_items w ON w.id = m.item_id
               ORDER BY m.id DESC LIMIT 80"""
        ).fetchall()
    ]
    all_items = [dict(r) for r in db.con.execute("SELECT * FROM warehouse_items").fetchall()]
    low_items = [r for r in all_items if is_low_stock(r.get("quantity"), r.get("min_stock_threshold"))]
    total_value = round(sum(float(r.get("quantity") or 0) * float(r.get("unit_cost") or 0) for r in all_items), 2)
    cat_counts: dict[str, int] = {}
    for r in all_items:
        ck = str(r.get("category") or "other")
        cat_counts[ck] = cat_counts.get(ck, 0) + 1
    return {
        "items": items,
        "movements": movements,
        "low_stock": low_items,
        "summary": {
            "total_items": len(all_items),
            "low_stock_count": len(low_items),
            "total_value": total_value,
            "by_category": cat_counts,
        },
    }


def save_warehouse_item(db, data: dict) -> dict:
    name = str(data.get("name") or "").strip()
    if not name:
        raise ValueError("Le nom de l'article est obligatoire.")
    row_id = data.get("id")
    category = str(data.get("category") or "feed").strip()
    qty = _pos(data.get("quantity"), "Quantité", 0.0)
    unit = str(data.get("unit") or "kg").strip() or "kg"
    thresh = _pos(data.get("min_stock_threshold"), "Seuil d'alerte", 0.0)
    unit_cost = _pos(data.get("unit_cost"), "Coût unitaire", 0.0)
    batch_id = str(data.get("batch_id") or "").strip() or None
    crop_type_code = str(data.get("crop_type_code") or "").strip() or None
    animal_type_code = str(data.get("animal_type_code") or "").strip() or None
    harvest_date = str(data.get("harvest_date") or "").strip() or None
    expiry_date = str(data.get("expiry_date") or "").strip() or None
    location = str(data.get("location") or "").strip() or None
    notes = str(data.get("notes") or "").strip() or None

    if row_id not in (None, "", 0, "0"):
        existing = db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (int(row_id),)).fetchone()
        if not existing:
            raise ValueError("Article introuvable.")
        old_qty = float(existing["quantity"] or 0.0)
        db.con.execute(
            """UPDATE warehouse_items SET batch_id=?, name=?, category=?, crop_type_code=?, animal_type_code=?,
               quantity=?, unit=?, min_stock_threshold=?, unit_cost=?, harvest_date=?, expiry_date=?,
               location=?, notes=?, updated_at=CURRENT_TIMESTAMP WHERE id=?""",
            (
                batch_id, name, category, crop_type_code, animal_type_code,
                qty, unit, thresh, unit_cost, harvest_date, expiry_date,
                location, notes, int(row_id),
            ),
        )
        delta = round(qty - old_qty, 3)
        if abs(delta) > 1e-6:
            db.con.execute(
                """INSERT INTO warehouse_movements(
                    item_id, movement_type, quantity_delta, balance_after, unit, reason, movement_date
                ) VALUES(?,?,?,?,?,?,?)""",
                (int(row_id), "adjustment", delta, qty, unit, "Mise à jour manuelle", date.today().isoformat()),
            )
        new_id = int(row_id)
    else:
        cur = db.con.execute(
            """INSERT INTO warehouse_items(
                batch_id, name, category, crop_type_code, animal_type_code,
                quantity, unit, min_stock_threshold, unit_cost, harvest_date, expiry_date,
                location, notes
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                batch_id, name, category, crop_type_code, animal_type_code,
                qty, unit, thresh, unit_cost, harvest_date, expiry_date,
                location, notes,
            ),
        )
        new_id = int(cur.lastrowid)
        if qty > 0:
            db.con.execute(
                """INSERT INTO warehouse_movements(
                    item_id, movement_type, quantity_delta, balance_after, unit, reason, movement_date
                ) VALUES(?,?,?,?,?,?,?)""",
                (new_id, "in", qty, qty, unit, "Entrée initiale en stock", date.today().isoformat()),
            )
    db.con.commit()
    return dict(db.con.execute("SELECT * FROM warehouse_items WHERE id=?", (new_id,)).fetchone())


# ------------------------------------------------------------ forage & suppliers (warehouse side)
# Consolidation 3.0 : les parcelles fourragères et les fournisseurs s'exportent
# dans l'entrepôt central (marques de lot « fodder-plot-<id> » et
# « fodder-migration-<feed_idx> »). Idempotent : un appel répété ne duplique
# jamais un article — un second appel sans quantité explicite est un no-op.
_FODDER_PLOT_PREFIX = "fodder-plot-"


def _fodder_plot_net_fresh_kg(plot: dict) -> float:
    """Rendement brut net (kg) d'une parcelle — même formule que le moteur
    (``fodder_engine.farm``) : surface × rendement × 1000 × pertes de stockage."""
    return compute_plot_net_yield(
        plot.get("area_ha"),
        plot.get("yield_fresh_t_ha"),
        plot.get("storage_loss_pct") or 0.0,
    )


def export_fodder_plot_harvest(db, plot_id: int, fresh_kg: float | None = None) -> dict:
    """Exporter la récolte d'une parcelle fourragère dans l'entrepôt central.

    Crée/réapprovisionne un article ``warehouse_items`` (marque
    ``fodder-plot-<id>``, catégorie ``feed``, vaches), un mouvement ``in``
    (``ref_type='plot_harvest'``) et le lien ``species_feed_links``. La
    parcelle est marquée ``exported_to_warehouse`` : un second appel sans
    quantité explicite est un no-op (``already_exported``) ; une quantité
    explicite ajoute au stock (récolte supplémentaire).
    """
    con = db.con
    plot = con.execute("SELECT * FROM fodder_plots WHERE id=?", (int(plot_id),)).fetchone()
    if not plot:
        raise ValueError("Parcelle introuvable.")
    plot = dict(plot)
    batch_id = f"{_FODDER_PLOT_PREFIX}{int(plot['id'])}"
    if plot.get("exported_to_warehouse") and fresh_kg in (None, ""):
        item = con.execute("SELECT * FROM warehouse_items WHERE batch_id=?", (batch_id,)).fetchone()
        return {"already_exported": True, "exported_kg": 0.0, "item": dict(item) if item else None}
    if fresh_kg in (None, ""):
        fresh_kg = _fodder_plot_net_fresh_kg(plot)
    kg = round(float(fresh_kg), 1)
    if kg <= 0:
        raise ValueError("Aucune récolte à exporter : renseignez la surface et le rendement brut de la parcelle.")
    label = str(plot.get("label") or f"Parcelle #{plot['id']}")
    reason = f"Récolte « {label} »"
    mdate = str(plot.get("harvest_date") or date.today().isoformat())
    existing = con.execute("SELECT id, quantity FROM warehouse_items WHERE batch_id=?", (batch_id,)).fetchone()
    if existing:
        item_id = int(existing["id"])
        new_qty = round(float(existing["quantity"] or 0.0) + kg, 1)
        con.execute(
            "UPDATE warehouse_items SET quantity=?, updated_at=CURRENT_TIMESTAMP WHERE id=?",
            (new_qty, item_id),
        )
        status = "topped_up"
    else:
        cur = con.execute(
            """INSERT INTO warehouse_items(batch_id, name, category, animal_type_code, quantity, unit, notes)
               VALUES(?,?, 'feed', 'cows', ?, 'kg', ?)""",
            (batch_id, label, kg, f"Récolte de la parcelle « {label} » (fodder_plots #{plot['id']})"),
        )
        item_id = int(cur.lastrowid)
        new_qty = kg
        status = "created"
    con.execute(
        """INSERT INTO warehouse_movements(
            item_id, movement_type, quantity_delta, balance_after, unit, ref_type, ref_id, reason, movement_date
        ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (item_id, "in", kg, new_qty, "kg", "plot_harvest", int(plot["id"]), reason, mdate),
    )
    con.execute(
        """INSERT INTO species_feed_links(animal_type_code, warehouse_item_id, is_active)
           VALUES('cows', ?, 1)
           ON CONFLICT(animal_type_code, warehouse_item_id) DO NOTHING""",
        (item_id,),
    )
    con.execute(
        "UPDATE fodder_plots SET exported_to_warehouse=1, warehouse_item_id=? WHERE id=?",
        (item_id, int(plot["id"])),
    )
    db.con.commit()
    item = dict(con.execute("SELECT * FROM warehouse_items WHERE id=?", (item_id,)).fetchone())
    return {"already_exported": False, "status": status, "exported_kg": kg, "item": item}


def record_supplier_delivery(db, line_id: int, units: float, delivery_date: str | None = None) -> dict:
    """Enregistrer une livraison fournisseur dans l'entrepôt central.

    Les unités livrées de la ligne (``delivered_units × kg_per_unit`` de
    ``fodder_feeds``) sont ajoutées à l'article de l'aliment (marque
    ``fodder-migration-<feed_idx>``, créé si absent) avec un mouvement ``in``
    (``ref_type='supplier_delivery'``). La ligne est mise à jour
    (unités livrées + date). Chaque appel ajoute une entrée — le prix convenu
    alimente le coût unitaire de l'article s'il était inconnu.
    """
    con = db.con
    line = con.execute("SELECT * FROM fodder_supply_lines WHERE id=?", (int(line_id),)).fetchone()
    if not line:
        raise ValueError("Ligne d'approvisionnement introuvable.")
    line = dict(line)
    supplier = con.execute("SELECT * FROM fodder_suppliers WHERE id=?", (int(line["supplier_id"]),)).fetchone()
    supplier = dict(supplier) if supplier else None
    feed = con.execute("SELECT * FROM fodder_feeds WHERE idx=?", (int(line["feed_idx"]),)).fetchone()
    if not feed:
        raise ValueError("Aliment introuvable pour cette ligne.")
    feed = dict(feed)
    qty = float(units or 0.0)
    if qty <= 0:
        raise ValueError("La quantité livrée doit être positive.")
    kg = round(qty * float(feed.get("kg_per_unit") or 0.0), 1)
    if kg <= 0:
        raise ValueError(f"Aliment « {feed.get('name')} » : kg par unité nul, livraison impossible.")
    price = float(line.get("agreed_price_per_kg") or 0.0)
    batch_id = f"{_FODDER_MIGRATION_PREFIX}{int(line['feed_idx'])}"
    supplier_name = str(supplier.get("name") or "fournisseur") if supplier else "fournisseur"
    feed_name = str(feed.get("name") or "").strip()
    reason = f"Livraison {supplier_name}" + (f" — {feed_name}" if feed_name else "")
    existing = con.execute("SELECT id, quantity, unit_cost FROM warehouse_items WHERE batch_id=?", (batch_id,)).fetchone()
    if existing:
        item_id = int(existing["id"])
        new_qty = round(float(existing["quantity"] or 0.0) + kg, 1)
        sql = "UPDATE warehouse_items SET quantity=?"
        params: list[Any] = [new_qty]
        if price > 0 and float(existing["unit_cost"] or 0.0) <= 0:
            sql += ", unit_cost=?"
            params.append(price)
        sql += ", updated_at=CURRENT_TIMESTAMP WHERE id=?"
        params.append(item_id)
        con.execute(sql, params)
    else:
        name = feed_name or f"Aliment #{line['feed_idx']}"
        cur = con.execute(
            """INSERT INTO warehouse_items(batch_id, name, category, animal_type_code, quantity, unit, unit_cost, notes)
               VALUES(?,?, 'feed', 'cows', ?, 'kg', ?, ?)""",
            (batch_id, name, kg, price, f"Livraison fournisseur (fodder_supply_lines #{line['id']})"),
        )
        item_id = int(cur.lastrowid)
        new_qty = kg
    mdate = str(delivery_date or date.today().isoformat())
    con.execute(
        """INSERT INTO warehouse_movements(
            item_id, movement_type, quantity_delta, balance_after, unit, ref_type, ref_id, reason, movement_date
        ) VALUES(?,?,?,?,?,?,?,?,?)""",
        (item_id, "in", kg, new_qty, "kg", "supplier_delivery", int(line["id"]), reason, mdate),
    )
    con.execute(
        "UPDATE fodder_supply_lines SET delivered_units=?, delivery_date=? WHERE id=?",
        (round(float(line.get("delivered_units") or 0.0) + qty, 3), mdate, int(line["id"])),
    )
    db.con.commit()
    return {
        "item_id": item_id,
        "delivered_kg": kg,
        "balance_after": new_qty,
        "delivery_date": mdate,
        "unit": "kg",
    }


def warehouse_forage_overview(db) -> dict:
    """Parcelles fourragères, fournisseurs et échéances du domaine fourrager.

    Lit les tables ``fodder_*`` (source de vérité du planificateur) et les
    enrichit de l'état entrepôt : statut d'export des parcelles, échéances de
    paiement (date de livraison + délai du fournisseur) et soldes par ligne.
    Sans recalcul du moteur : vue stock/entrepôt légère. Les parcelles sont
    affichées dans ``#/forage`` ; les fournisseurs dans ``#/warehouse``.
    """
    con = db.con
    plots = [dict(r) for r in con.execute("SELECT * FROM fodder_plots ORDER BY id")]
    for p in plots:
        p["net_fresh_kg"] = compute_plot_net_yield(
            p.get("area_ha"), p.get("yield_fresh_t_ha"), p.get("storage_loss_pct") or 0.0
        )
        p["net_dm_kg"] = compute_plot_net_yield(
            p.get("area_ha"), p.get("yield_dm_t_ha"), p.get("storage_loss_pct") or 0.0
        )
        p["exported"] = bool(p.get("exported_to_warehouse"))
    suppliers = [dict(r) for r in con.execute("SELECT * FROM fodder_suppliers ORDER BY name, id")]
    lines = [dict(r) for r in con.execute("SELECT * FROM fodder_supply_lines ORDER BY supplier_id, feed_idx, id")]
    feeds = {int(r["idx"]): dict(r) for r in con.execute(
        "SELECT idx, name, name_fr, name_ar, unit, kg_per_unit FROM fodder_feeds ORDER BY idx"
    )}
    sup_by_id = {int(s["id"]): s for s in suppliers}
    today = date.today().isoformat()
    for ln in lines:
        feed = feeds.get(int(ln.get("feed_idx") or 0))
        ln["feed_name"] = (feed or {}).get("name") or ""
        ln["feed_unit"] = (feed or {}).get("unit") or ""
        sup = sup_by_id.get(int(ln.get("supplier_id") or 0))
        due_info = evaluate_supply_due(
            ln.get("delivered_units"),
            (feed or {}).get("kg_per_unit") or 0.0,
            ln.get("agreed_price_per_kg"),
            ln.get("paid_amount"),
            delivery_date=ln.get("delivery_date"),
            payment_term_days=(sup or {}).get("payment_term_days") or 0,
            today=today,
        )
        ln["due_date"] = due_info["due_date"]
        ln["value"] = due_info["value"]
        ln["balance"] = due_info["balance"]
        ln["due_state"] = due_info["due_state"]
        ln["sup_name"] = (sup or {}).get("name") or ""
        ln["sup_term_days"] = int((sup or {}).get("payment_term_days") or 0)
    return {
        "plots": plots,
        "suppliers": suppliers,
        "supply_lines": lines,
        "feeds": [feeds[i] for i in sorted(feeds)],
    }
