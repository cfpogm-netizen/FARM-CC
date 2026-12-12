"""Tableau de bord & synthèse financière — extrait de services/farm_expansion.py (comportement inchangé).
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from .catalogs import list_animal_types, list_crop_types
from .warehouse import _low_stock_items, warehouse_overview
from .species import (
    get_species_settings,
    habitats_for_species,
    species_characteristics_summary,
    species_insemination_alerts,
)


# ------------------------------------------------------------ farm dashboard & finance
def _in_range(day_str: str | None, date_from: str | None, date_to: str | None) -> bool:
    if not day_str:
        return True
    d = str(day_str)[:10]
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def financial_summary(
    db,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
) -> dict:
    """Aggregate income, expenses, monthly curve, and species/crop/overhead breakdown."""
    rows_tx = [dict(r) for r in db.con.execute("SELECT * FROM transactions ORDER BY day, id").fetchall()]
    rows_costs = [dict(r) for r in db.con.execute("SELECT * FROM costs ORDER BY date, id").fetchall()]
    rows_milk = [dict(r) for r in db.con.execute("SELECT * FROM milk_center_payments ORDER BY day, id").fetchall()]

    def _matches(scope: str, a_code: str | None, c_code: str | None) -> bool:
        if species_code:
            return scope == "species" and a_code == species_code
        if crop_code:
            return scope == "crop" and c_code == crop_code
        if scope_filter and scope_filter != "all":
            if scope_filter in ("species", "crop", "overhead"):
                return scope == scope_filter
            if scope_filter.startswith("species:"):
                return scope == "species" and a_code == scope_filter.split(":", 1)[1]
            if scope_filter.startswith("crop:"):
                return scope == "crop" and c_code == scope_filter.split(":", 1)[1]
        return True

    total_rev = 0.0
    total_exp = 0.0
    by_month: dict[str, dict[str, float]] = {}
    by_bucket: dict[str, dict[str, Any]] = {}

    def _add(day_val: str, kind: str, amt: float, scope: str, a_code: str | None, c_code: str | None):
        nonlocal total_rev, total_exp
        if not _in_range(day_val, date_from, date_to) or not _matches(scope, a_code, c_code):
            return
        ym = str(day_val or "")[:7] or "—"
        m_entry = by_month.setdefault(ym, {"month": ym, "revenue": 0.0, "expenses": 0.0, "profit": 0.0})
        if scope == "crop" and c_code:
            bkey = f"crop:{c_code}"
        elif scope == "overhead":
            bkey = "overhead"
        else:
            bkey = f"species:{a_code or 'cows'}"
        b_entry = by_bucket.setdefault(bkey, {"key": bkey, "scope": scope, "code": a_code or c_code or "overhead", "revenue": 0.0, "expenses": 0.0, "profit": 0.0})

        if kind == "income":
            total_rev += amt
            m_entry["revenue"] += amt
            b_entry["revenue"] += amt
        else:
            total_exp += amt
            m_entry["expenses"] += amt
            b_entry["expenses"] += amt

    for p in rows_milk:
        amt = float(p.get("amount_paid") or (float(p.get("liters") or 0) * float(p.get("price_per_liter") or 0)) or 0)
        _add(p.get("day") or "", "income", amt, "species", "cows", None)

    for tx in rows_tx:
        amt = float(tx.get("amount") or 0)
        tx_type = tx.get("tx_type") or "expense"
        scope = tx.get("scope") or "species"
        a_code = tx.get("animal_type_code") or ("cows" if scope == "species" else None)
        c_code = tx.get("crop_type_code")
        _add(tx.get("day") or "", tx_type, amt, scope, a_code, c_code)

    for c in rows_costs:
        amt = float(c.get("amount") or 0)
        c_type = "income" if str(c.get("tx_type") or "expense").strip().lower() == "income" else "expense"
        scope = c.get("scope") or "species"
        a_code = c.get("animal_type_code") or ("cows" if scope == "species" else None)
        c_code = c.get("crop_type_code")
        _add(c.get("date") or "", c_type, amt, scope, a_code, c_code)

    months = []
    for ym in sorted(k for k in by_month if k != "—"):
        m = by_month[ym]
        months.append({
            "month": ym,
            "revenue": round(m["revenue"], 2),
            "expenses": round(m["expenses"], 2),
            "profit": round(m["revenue"] - m["expenses"], 2),
        })

    buckets = []
    for b in by_bucket.values():
        b["revenue"] = round(b["revenue"], 2)
        b["expenses"] = round(b["expenses"], 2)
        b["profit"] = round(b["revenue"] - b["expenses"], 2)
        buckets.append(b)
    buckets.sort(key=lambda x: -(abs(x["revenue"]) + abs(x["expenses"])))

    profit = round(total_rev - total_exp, 2)
    margin_pct = round((profit / total_rev) * 100.0, 1) if total_rev > 0 else 0.0
    return {
        "revenue": round(total_rev, 2),
        "expenses": round(total_exp, 2),
        "profit": profit,
        "margin_pct": margin_pct,
        "months": months[-12:],
        "by_bucket": buckets,
    }


def farm_dashboard(
    db,
    today: date,
    cow_dashboard: dict,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
) -> dict:
    enabled_species = list_animal_types(db, enabled_only=True)
    enabled_crops = list_crop_types(db, enabled_only=True)

    species_cards = []
    total_animals = 0
    total_cap = 0
    total_occ = 0

    for sp in enabled_species:
        code = sp["code"]
        habs = habitats_for_species(db, code)
        if code == "cows":
            c = cow_dashboard.get("counts") or {}
            headcount = int(c.get("cows", 0)) + int(c.get("heifers", 0)) + int(c.get("calves", 0))
        else:
            headcount = int(
                db.con.execute(
                    "SELECT COALESCE(SUM(count), 0) FROM species_animals WHERE animal_type_code=? AND status='active'",
                    (code,),
                ).fetchone()[0]
                or 0
            )
        sp_cap = sum(int(h.get("capacity") or 0) for h in habs)
        sp_occ = sum(int(h.get("occupied") or 0) for h in habs)
        total_animals += headcount
        total_cap += sp_cap
        total_occ += sp_occ
        char_sum = species_characteristics_summary(get_species_settings(db, code), today)
        species_cards.append({
            "code": code,
            "name": sp["name"],
            "name_fr": sp["name_fr"],
            "name_ar": sp["name_ar"],
            "icon": sp["icon"],
            "habitat_type": sp["habitat_type"],
            "unit_label": sp["unit_label"],
            "headcount": headcount,
            "habitats_count": len(habs),
            "capacity": sp_cap,
            "occupied": sp_occ,
            "occupancy_pct": round(min(100.0, (sp_occ / sp_cap) * 100.0), 1) if sp_cap > 0 else 0.0,
            "characteristics": char_sum,
        })

    # Active crops summary
    cultivations = [
        dict(r)
        for r in db.con.execute(
            """SELECT c.*, ct.name_fr AS crop_name_fr, ct.name_ar AS crop_name_ar, ct.icon AS crop_icon
               FROM crop_cultivations c
               JOIN crop_types ct ON ct.code = c.crop_type_code
               WHERE c.status='active'
               ORDER BY c.expected_harvest_date ASC, c.id DESC"""
        ).fetchall()
    ]
    total_crop_ha = round(sum(float(c.get("area_ha") or 0) for c in cultivations), 2)

    # Operational alerts
    alerts = []
    for item in _low_stock_items(db):
        alerts.append({
            "kind": "low_stock",
            "severity": "warning" if float(item["quantity"] or 0) > 0 else "critical",
            "title": f"Stock faible : {item['name']}",
            "detail": f"{float(item['quantity'] or 0):g} / {float(item['min_stock_threshold'] or 0):g} {item['unit']}",
            "route": "#/warehouse",
        })
    soon_iso = (today + timedelta(days=14)).isoformat()
    today_iso = today.isoformat()
    for c in cultivations:
        ehd = c.get("expected_harvest_date")
        if ehd and str(ehd)[:10] <= soon_iso:
            overdue = str(ehd)[:10] < today_iso
            alerts.append({
                "kind": "upcoming_harvest",
                "severity": "critical" if overdue else "info",
                "title": f"Récolte prévue : {c['crop_name_fr']} ({c['field_name']})",
                "detail": str(ehd)[:10],
                "route": f"#/crop/{c['crop_type_code']}",
            })
    # Species health withdrawals / reminders
    sp_wd = db.con.execute(
        """SELECT h.*, at.name_fr AS species_fr
           FROM species_health_logs h
           JOIN animal_types at ON at.code = h.animal_type_code
           WHERE h.withdrawal_until IS NOT NULL AND h.withdrawal_until >= ?
           ORDER BY h.withdrawal_until ASC LIMIT 20""",
        (today_iso,),
    ).fetchall()
    for w in sp_wd:
        alerts.append({
            "kind": "vet_withdrawal",
            "severity": "warning",
            "title": f"Délai sanitaire ({w['species_fr']}) : {w['title']}",
            "detail": f"Jusqu'au {w['withdrawal_until']}",
            "route": f"#/species/{w['animal_type_code']}/health",
        })
    for wd in cow_dashboard.get("withdrawals") or []:
        alerts.append({
            "kind": "cow_withdrawal",
            "severity": "critical",
            "title": f"Lait à écarter : {wd.get('animal_number')}",
            "detail": f"Jusqu'au {wd.get('withdrawal_until')}",
            "route": f"#/animal/{wd.get('animal_type')}/{wd.get('animal_id')}",
        })
    for t_item in (cow_dashboard.get("tasks") or [])[:5]:
        if t_item.get("due_date") and str(t_item["due_date"])[:10] <= today_iso:
            alerts.append({
                "kind": "cow_task",
                "severity": "warning",
                "title": f"Tâche : {t_item.get('title')}",
                "detail": str(t_item.get("due_date")),
                "route": "#/tasks",
            })

    # Active seasonal characteristics alerts per enabled species
    for sc in species_cards:
        ch = sc.get("characteristics") or {}
        for badge in ch.get("badges") or []:
            if badge.get("active_now"):
                alerts.append({
                    "kind": "characteristics_season",
                    "severity": "info",
                    "title": f"{sc['name_fr']} : {badge.get('label_fr')}",
                    "detail": f"Mois {ch.get('current_month')}",
                    "route": "#/herd" if sc["code"] == "cows" else f"#/species/{sc['code']}/overview",
                })

    # Due incomplete tasks for non-cow species
    sp_tasks = db.con.execute(
        """SELECT ct.id, ct.animal_type, ct.title, ct.due_date, at.name_fr AS species_fr
           FROM care_tasks ct
           JOIN animal_types at ON at.code = ct.animal_type
           WHERE ct.completed = 0
             AND ct.due_date <= ?
             AND ct.animal_type NOT IN ('cow', 'heifer', 'calf', 'herd')
           ORDER BY ct.due_date ASC, ct.id ASC LIMIT 20""",
        (today_iso,),
    ).fetchall()
    for st in sp_tasks:
        overdue = str(st["due_date"] or "")[:10] < today_iso
        alerts.append({
            "kind": "species_task",
            "severity": "critical" if overdue else "warning",
            "title": f"Tâche ({st['species_fr']}) : {st['title']}",
            "detail": str(st["due_date"] or ""),
            "route": f"#/species/{st['animal_type']}/tasks",
        })

    # 4+ unsuccessful inseminations across cows, heifers, and all female species animals
    for item in cow_dashboard.get("agenda") or []:
        if item.get("type") in ("ia_repeat", "heifer_ia_repeat") and item.get("id"):
            lbl = "Vache" if item.get("type") == "ia_repeat" else "Génisse"
            alerts.append({
                "kind": item["type"],
                "severity": "critical",
                "title": f"{lbl} {item.get('number')} : {item.get('n_ia') or 4}+ inséminations sans gestation",
                "detail": "Consulter le vétérinaire ou changer la paillette",
                "route": f"#/animal/{item.get('kind') or 'cow'}/{item['id']}",
            })
    for sp_a in species_insemination_alerts(db):
        alerts.append({
            "kind": "species_ia_repeat",
            "severity": "critical",
            "title": f"{sp_a['species_name_fr']} · {sp_a['number']} : {sp_a['n_ia']} inséminations sans gestation",
            "detail": "Consulter le vétérinaire ou changer la paillette",
            "route": f"#/alerts/{sp_a['species_code']}",
        })

    fin = financial_summary(db, date_from=date_from, date_to=date_to, scope_filter=scope_filter)
    wh = warehouse_overview(db)

    return {
        "kpis": {
            "active_species": len(enabled_species),
            "total_animals": total_animals,
            "occupancy_pct": round(min(100.0, (total_occ / total_cap) * 100.0), 1) if total_cap > 0 else 0.0,
            "total_habitats": sum(s["habitats_count"] for s in species_cards),
            "active_crops_count": len(enabled_crops),
            "active_plots_count": len(cultivations),
            "total_crop_ha": total_crop_ha,
            "low_stock_count": wh["summary"]["low_stock_count"],
            "warehouse_value": wh["summary"]["total_value"],
            "revenue": fin["revenue"],
            "expenses": fin["expenses"],
            "profit": fin["profit"],
            "margin_pct": fin["margin_pct"],
        },
        "species_cards": species_cards,
        "enabled_crops": enabled_crops,
        "cultivations": cultivations[:12],
        "finance": fin,
        "alerts": alerts,
        "warehouse_summary": wh["summary"],
        "cows_summary": {
            "counts": cow_dashboard.get("counts") or {},
            "recent_avg": cow_dashboard.get("recent_avg"),
            "board_count": len(cow_dashboard.get("board") or []),
            "agenda_count": len(cow_dashboard.get("agenda") or []),
        },
    }
