"""Cœur unique de réconciliation et calcul des bilans/marges financiers."""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any

from services import costs as costs_service

from .classification import (
    _DOMAIN_KEYS,
    _REVENUE_STREAM_KEYS,
    _REVENUE_STREAM_META,
    _UNPAID_STATUSES,
    _animal_names,
    _cost_payment_breakdown,
    _in_range,
    _milk_estimated,
    _milk_paid,
    _milk_recognized,
    _monthly_factor,
    _norm_date,
    _norm_payment_status,
    _norm_recurrence,
    _norm_scope,
    _norm_tx_type,
    _read_personnel_indicative,
    _scope_matches,
    classify_domain,
    classify_revenue_stream,
    compute_financial_status,
    resolve_period,
)

_YOUNGSTOCK_GROUPS = frozenset({"C1", "C2", "C3", "C4", "C5", "C6"})


def compute_cow_margins_with_summary(
    db,
    payments: list[dict],
    tx: list[dict],
    cows: list[dict],
    date_from: str | None = None,
    date_to: str | None = None,
    costs_rows: list[dict] | None = None,
) -> tuple[list[dict], float, dict[str, Any]]:
    """Calcule la marge par vache (revenu laitier + ventes vache, coûts directs + troupeau alloués).

    Inclut les transactions directes sur ``cows``, les coûts saisis via ``costs``
    (périmètre ``species:cows``), sépare explicitement les coûts des jeunes bovins
    (génisses/veaux, groupes C1..C6) et répartit les coûts troupeau/groupe sans double comptage.
    """
    filtered_payments = [p for p in (payments or []) if _in_range(p.get("day"), date_from, date_to)]
    paid_months = {p["day"][:7] for p in filtered_payments if p.get("day")}
    cow_by_number = {str(c.get("number") or ""): int(c["id"]) for c in (cows or []) if c.get("number")}

    direct_cost_by_cow: dict[int, float] = {}
    direct_income_by_cow: dict[int, float] = {}
    shared_herd_cost = 0.0
    shared_herd_income = 0.0
    youngstock_cost = 0.0
    youngstock_income = 0.0
    costs_table_cow_exp = 0.0

    def _resolve_cow_id(row: dict) -> int | None:
        a_type = str(row.get("animal_type") or "").strip().lower()
        if a_type == "cow" and row.get("animal_id") not in (None, ""):
            try:
                return int(row["animal_id"])
            except (TypeError, ValueError):
                pass
        c_num = str(row.get("cow_number") or "").strip()
        if c_num and c_num in cow_by_number:
            return cow_by_number[c_num]
        return None

    def _is_youngstock(row: dict) -> bool:
        a_type = str(row.get("animal_type") or "").strip().lower()
        if a_type in ("heifer", "calf"):
            return True
        grp = str(row.get("animal_group_code") or "").strip().upper()
        if grp in _YOUNGSTOCK_GROUPS or grp.startswith(("C1", "C2", "C3", "C4", "C5", "C6")):
            return True
        return False

    for row in tx or []:
        scope, a_code, _ = _norm_scope(row.get("scope"), row.get("animal_type_code"), row.get("crop_type_code"))
        if scope != "species" or (a_code and a_code != "cows"):
            continue
        day = row.get("day") or ""
        if not _in_range(day, date_from, date_to):
            continue
        amt = float(row.get("amount") or 0.0)
        kind = _norm_tx_type(row.get("tx_type"))
        cid = _resolve_cow_id(row)
        if cid is not None:
            if kind == "income":
                direct_income_by_cow[cid] = direct_income_by_cow.get(cid, 0.0) + amt
            else:
                direct_cost_by_cow[cid] = direct_cost_by_cow.get(cid, 0.0) + amt
        elif _is_youngstock(row):
            if kind == "income":
                youngstock_income += amt
            else:
                youngstock_cost += amt
        else:
            if kind == "income":
                shared_herd_income += amt
            else:
                shared_herd_cost += amt

    for row in costs_rows or []:
        scope, a_code, _ = _norm_scope(row.get("scope"), row.get("animal_type_code"), row.get("crop_type_code"))
        if scope != "species" or (a_code and a_code != "cows"):
            continue
        day = row.get("entry_date") or row.get("date") or ""
        if not _in_range(day, date_from, date_to):
            continue
        amt = float(row.get("amount") or 0.0)
        kind = _norm_tx_type(row.get("tx_type"))
        cid = _resolve_cow_id(row)
        if kind != "income":
            costs_table_cow_exp += amt
        if cid is not None:
            if kind == "income":
                direct_income_by_cow[cid] = direct_income_by_cow.get(cid, 0.0) + amt
            else:
                direct_cost_by_cow[cid] = direct_cost_by_cow.get(cid, 0.0) + amt
        elif _is_youngstock(row):
            if kind == "income":
                youngstock_income += amt
            else:
                youngstock_cost += amt
        else:
            if kind == "income":
                shared_herd_income += amt
            else:
                shared_herd_cost += amt

    litres_total = sum(float(p.get("liters") or 0.0) for p in filtered_payments)
    estimated_total = sum(_milk_estimated(p) for p in filtered_payments)
    recognized_total = sum(_milk_recognized(p) for p in filtered_payments)
    weighted_price = (estimated_total / litres_total) if litres_total else 0.0
    recognized_per_liter = (recognized_total / litres_total) if litres_total else 0.0

    cow_count = len(cows or [])
    alloc_cost_each = (shared_herd_cost / cow_count) if cow_count > 0 else 0.0
    alloc_inc_each = (shared_herd_income / cow_count) if cow_count > 0 else 0.0

    margins = []
    total_milk_rev = 0.0
    total_other_rev = 0.0
    total_direct_cost = 0.0
    total_milked_liters = 0.0

    for cow in cows or []:
        cid = int(cow["id"])
        milk_rows = db.cow_milk_rows(cow["number"])
        milked_in_range = sum(
            float(r.get("liters") or 0.0)
            for r in milk_rows
            if _in_range(r.get("day"), date_from, date_to)
        )
        paid_month_liters = sum(
            float(r.get("liters") or 0.0)
            for r in milk_rows
            if _in_range(r.get("day"), date_from, date_to)
            and (r.get("day") or "")[:7] in paid_months
        ) if paid_months else milked_in_range

        liters = paid_month_liters
        milk_rev = liters * recognized_per_liter if paid_months else 0.0
        direct_inc = direct_income_by_cow.get(cid, 0.0)
        other_rev = direct_inc + alloc_inc_each
        rev = milk_rev + other_rev

        direct_cost = direct_cost_by_cow.get(cid, 0.0)
        total_cost = direct_cost + alloc_cost_each

        total_milk_rev += milk_rev
        total_other_rev += other_rev
        total_direct_cost += direct_cost
        total_milked_liters += milked_in_range

        margins.append({
            "id": cow["id"],
            "number": cow["number"],
            "liters": round(liters, 2),
            "milked_liters": round(milked_in_range, 2),
            "milk_revenue": round(milk_rev, 2),
            "other_revenue": round(other_rev, 2),
            "revenue": round(rev, 2),
            "direct_cost": round(direct_cost, 2),
            "allocated_cost": round(alloc_cost_each, 2),
            "cost": round(total_cost, 2),
            "margin": round(rev - total_cost, 2),
        })

    summary = {
        "cow_count": cow_count,
        "milk_liters_delivered": round(litres_total, 2),
        "milk_liters_milked": round(total_milked_liters, 2),
        "total_milk_revenue": round(total_milk_rev, 2),
        "total_other_revenue": round(total_other_rev, 2),
        "total_direct_cost": round(total_direct_cost, 2),
        "total_allocated_herd_cost": round(shared_herd_cost if cow_count > 0 else 0.0, 2),
        "unassigned_herd_cost": round(shared_herd_cost if cow_count == 0 else 0.0, 2),
        "allocated_cost_per_cow": round(alloc_cost_each, 2),
        "shared_herd_income": round(shared_herd_income, 2),
        "youngstock_cost": round(youngstock_cost, 2),
        "youngstock_income": round(youngstock_income, 2),
        "costs_table_cow_expenses": round(costs_table_cow_exp, 2),
    }
    return margins, round(weighted_price, 2), summary


def compute_cow_margins(
    db,
    payments: list[dict],
    tx: list[dict],
    cows: list[dict],
    date_from: str | None = None,
    date_to: str | None = None,
    costs_rows: list[dict] | None = None,
) -> tuple[list[dict], float]:
    """Calcule la marge brute par vache (signature historique à 2 valeurs)."""
    margins, weighted_price, _ = compute_cow_margins_with_summary(
        db,
        payments,
        tx,
        cows,
        date_from=date_from,
        date_to=date_to,
        costs_rows=costs_rows,
    )
    return margins, weighted_price


def compute_reconciled_financials(
    db,
    *,
    is_ar: bool = False,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
    today: date | None = None,
) -> dict[str, Any]:
    """Cœur unique de calcul réconciliant transactions, costs et milk_center_payments."""
    raw_tx = db.rows("transactions", "day DESC, id DESC")
    raw_costs = db.rows("costs", "date DESC, id DESC")
    raw_payments = db.rows("milk_center_payments", "day DESC, id DESC")

    # Métadonnées des relevés de production déjà synchronisés vers transactions (évite tout double comptage)
    linked_prod_by_tx_id: dict[int, dict[str, Any]] = {}
    unlinked_prod_count = 0
    try:
        for pr in db.con.execute(
            "SELECT id, transaction_id, animal_type_code, metric_key, metric_type FROM species_production_logs"
        ).fetchall():
            pr_d = dict(pr)
            tid = pr_d.get("transaction_id")
            if tid not in (None, "", 0, "0"):
                try:
                    linked_prod_by_tx_id[int(tid)] = pr_d
                except (TypeError, ValueError):
                    pass
            else:
                unlinked_prod_count += 1
    except sqlite3.OperationalError:
        pass

    unlinked_harvests_count = 0
    try:
        unlinked_harvests_count = int(
            db.con.execute("SELECT COUNT(*) FROM crop_harvests").fetchone()[0] or 0
        )
    except sqlite3.OperationalError:
        pass

    names, herd_label = _animal_names(db, is_ar=is_ar)
    ref_today = (today or date.today()).isoformat()

    total_rev = 0.0
    total_exp = 0.0
    tx_income_total = 0.0
    tx_expense_total = 0.0
    costs_income_total = 0.0
    costs_expense_total = 0.0
    costs_paid_income_total = 0.0
    costs_unpaid_income_total = 0.0
    costs_paid_expense_total = 0.0
    costs_unpaid_expense_total = 0.0
    tx_income_count = 0
    tx_expense_count = 0

    milk_liters = 0.0
    milk_estimated_total = 0.0
    milk_paid_total = 0.0
    milk_recognized_total = 0.0

    expense_by_category: dict[str, float] = {}
    income_by_category: dict[str, float] = {}
    by_month: dict[str, dict[str, float]] = {}
    by_day: dict[str, dict[str, float]] = {}
    by_bucket: dict[str, dict[str, Any]] = {}

    domain_exp: dict[str, float] = {k: 0.0 for k in _DOMAIN_KEYS}
    domain_rev: dict[str, float] = {k: 0.0 for k in _DOMAIN_KEYS}
    domain_counts: dict[str, int] = {k: 0 for k in _DOMAIN_KEYS}

    rev_stream_totals: dict[str, float] = {k: 0.0 for k in _REVENUE_STREAM_KEYS}
    rev_stream_cash: dict[str, float] = {k: 0.0 for k in _REVENUE_STREAM_KEYS}
    rev_stream_counts: dict[str, int] = {k: 0 for k in _REVENUE_STREAM_KEYS}
    rev_substream_totals: dict[str, float] = {
        "milk_center": 0.0,
        "milk_direct": 0.0,
        "meat": 0.0,
        "live_animals": 0.0,
        "organic_fertilizer": 0.0,
        "crops": 0.0,
        "other_income": 0.0,
    }

    energy_totals = {"solar": 0.0, "fuel": 0.0, "other": 0.0}
    energy_monthly_map: dict[str, dict[str, float]] = {}
    energy_rows: list[dict[str, Any]] = []

    crops_subtotals = {"seeds": 0.0, "inputs": 0.0, "other_crop": 0.0}
    crop_rows: list[dict[str, Any]] = []

    ops_subtotals = {"labor": 0.0, "maintenance": 0.0, "overhead": 0.0}
    ops_rows: list[dict[str, Any]] = []

    cows_cat_totals = {"feed": 0.0, "vet": 0.0, "insemination": 0.0, "bedding": 0.0, "other": 0.0}
    cows_rows: list[dict[str, Any]] = []
    cows_tx_income = 0.0
    cows_cross_domain_exp = 0.0
    cows_cross_domain_rev = 0.0

    livestock_rows: list[dict[str, Any]] = []
    custom_rows: list[dict[str, Any]] = []

    filtered_tx: list[dict[str, Any]] = []
    filtered_costs: list[dict[str, Any]] = []
    expense_cost_rows: list[dict[str, Any]] = []
    filtered_payments: list[dict[str, Any]] = []
    due_costs: list[dict[str, Any]] = []

    due_total = 0.0
    unpaid_count = 0
    overdue_total = 0.0
    overdue_count = 0
    recurring_count = 0
    recurring_monthly_total = 0.0

    all_due_total = 0.0
    all_unpaid_count = 0
    all_overdue_total = 0.0
    all_overdue_count = 0
    all_recurring_count = 0
    all_recurring_monthly_total = 0.0

    def _accumulate(
        day_val: str,
        kind: str,
        amt: float,
        scope: str,
        a_code: str | None,
        c_code: str | None,
        domain: str,
    ) -> None:
        nonlocal total_rev, total_exp
        d_str = str(day_val or "")[:10]
        ym = d_str[:7] or "—"
        m_entry = by_month.setdefault(
            ym,
            {"month": ym, "revenue": 0.0, "expenses": 0.0, "cost": 0.0, "profit": 0.0, "margin": 0.0},
        )
        if d_str:
            d_entry = by_day.setdefault(d_str, {"date": d_str, "revenue": 0.0, "expenses": 0.0})
        else:
            d_entry = None
        if scope == "crop" and c_code:
            bkey = f"crop:{c_code}"
        elif scope == "overhead":
            bkey = "overhead"
        elif scope == "crop":
            bkey = "crop"
        else:
            bkey = f"species:{a_code or 'cows'}"
        b_entry = by_bucket.setdefault(
            bkey,
            {
                "key": bkey,
                "scope": scope,
                "code": a_code or c_code or ("overhead" if scope == "overhead" else "crop"),
                "revenue": 0.0,
                "expenses": 0.0,
                "profit": 0.0,
            },
        )
        if kind == "income":
            total_rev += amt
            m_entry["revenue"] += amt
            if d_entry is not None:
                d_entry["revenue"] += amt
            b_entry["revenue"] += amt
            domain_rev[domain] = domain_rev.get(domain, 0.0) + amt
        else:
            total_exp += amt
            m_entry["expenses"] += amt
            if d_entry is not None:
                d_entry["expenses"] += amt
            b_entry["expenses"] += amt
            domain_exp[domain] = domain_exp.get(domain, 0.0) + amt
        domain_counts[domain] = domain_counts.get(domain, 0) + 1

    def _accumulate_revenue_stream(stream_key: str, substream: str, amt: float, cash_amt: float) -> None:
        sk = stream_key if stream_key in rev_stream_totals else "crops_other"
        rev_stream_totals[sk] += amt
        rev_stream_cash[sk] += cash_amt
        rev_stream_counts[sk] += 1
        if substream in rev_substream_totals:
            rev_substream_totals[substream] += amt

    def _record_domain_detail(
        domain: str,
        subdomain: str,
        tx_type: str,
        amt: float,
        day_val: str,
        entry: dict[str, Any],
    ) -> None:
        nonlocal cows_tx_income, cows_cross_domain_exp, cows_cross_domain_rev
        ym = str(day_val or "")[:7] or "—"
        if domain == "energy":
            if tx_type == "expense":
                key = "solar" if subdomain == "solar" else ("fuel" if subdomain == "fuel" else "other")
                energy_totals[key] += amt
                if ym != "—":
                    em = energy_monthly_map.setdefault(ym, {"month": ym, "solar": 0.0, "fuel": 0.0, "other": 0.0, "total": 0.0})
                    em[key] += amt
                    em["total"] += amt
            energy_rows.append(entry)
        elif domain == "crops_seeds":
            if tx_type == "expense":
                key = subdomain if subdomain in crops_subtotals else "other_crop"
                crops_subtotals[key] += amt
            crop_rows.append(entry)
        elif domain == "operations":
            if tx_type == "expense":
                key = subdomain if subdomain in ops_subtotals else "overhead"
                ops_subtotals[key] += amt
            ops_rows.append(entry)
        elif domain == "custom":
            custom_rows.append(entry)

        if entry.get("scope") == "species":
            if entry.get("animal_type_code") in (None, "", "cows"):
                if domain != "livestock":
                    if tx_type == "income":
                        cows_cross_domain_rev += amt
                    else:
                        cows_cross_domain_exp += amt
                if tx_type == "income":
                    cows_tx_income += amt
                else:
                    c_cat = str(entry.get("category") or "other").lower()
                    if "feed" in c_cat or "alim" in c_cat or "fourr" in c_cat:
                        cows_cat_totals["feed"] += amt
                    elif "vet" in c_cat or "med" in c_cat or "sant" in c_cat:
                        cows_cat_totals["vet"] += amt
                    elif "insem" in c_cat:
                        cows_cat_totals["insemination"] += amt
                    elif "bed" in c_cat or "lit" in c_cat:
                        cows_cat_totals["bedding"] += amt
                    else:
                        cows_cat_totals["other"] += amt
                cows_rows.append(entry)
            livestock_rows.append(entry)
        elif domain == "livestock":
            livestock_rows.append(entry)

    # 1. Paiements laitiers (périmètre species:cows uniquement, domaine livestock)
    for p in raw_payments:
        day_val = p.get("day") or ""
        if not _in_range(day_val, date_from, date_to):
            continue
        if not _scope_matches("species", "cows", None, scope_filter, species_code, crop_code):
            continue
        est = _milk_estimated(p)
        paid = _milk_paid(p)
        rec = _milk_recognized(p)
        lit = float(p.get("liters") or 0.0)
        milk_liters += lit
        milk_estimated_total += est
        milk_paid_total += paid
        milk_recognized_total += rec
        _accumulate(day_val, "income", rec, "species", "cows", None, "livestock")
        _accumulate_revenue_stream("milk", "milk_center", rec, paid)
        filtered_payments.append({
            **p,
            "estimated": round(est, 2),
            "recognized": round(rec, 2),
            "unpaid": round(max(0.0, est - paid), 2),
            "revenue_stream": "milk",
            "revenue_substream": "milk_center",
        })

    # 2. Ledger transactions (séparation stricte tx_type income vs expense)
    for row in raw_tx:
        day_val = row.get("day") or ""
        if not _in_range(day_val, date_from, date_to):
            continue
        scope, a_code, c_code = _norm_scope(
            row.get("scope"), row.get("animal_type_code"), row.get("crop_type_code")
        )
        if not _scope_matches(scope, a_code, c_code, scope_filter, species_code, crop_code):
            continue
        tx_type = _norm_tx_type(row.get("tx_type"))
        amt = float(row.get("amount") or 0.0)
        cat = str(row.get("category") or "other")
        domain, subdomain = classify_domain(row, scope=scope, a_code=a_code, c_code=c_code)
        rev_stream = None
        rev_substream = None
        if tx_type == "income":
            tx_income_total += amt
            tx_income_count += 1
            income_by_category[cat] = income_by_category.get(cat, 0.0) + amt
            try:
                tx_rid = int(row.get("id")) if row.get("id") not in (None, "") else None
            except (TypeError, ValueError):
                tx_rid = None
            lp = linked_prod_by_tx_id.get(tx_rid) if tx_rid is not None else None
            rev_stream, rev_substream = classify_revenue_stream(
                row,
                source_table="transactions",
                scope=scope,
                a_code=a_code,
                c_code=c_code,
                linked_production=lp,
            )
            _accumulate_revenue_stream(rev_stream, rev_substream, amt, amt)
        else:
            tx_expense_total += amt
            tx_expense_count += 1
            expense_by_category[cat] = expense_by_category.get(cat, 0.0) + amt
        _accumulate(day_val, tx_type, amt, scope, a_code, c_code, domain)
        enriched = {
            **row,
            "source_table": "transactions",
            "entry_date": day_val,
            "tx_type": tx_type,
            "scope": scope,
            "animal_type_code": a_code,
            "crop_type_code": c_code,
            "domain": domain,
            "subdomain": subdomain,
            "revenue_stream": rev_stream,
            "revenue_substream": rev_substream,
            "payment_status": "paid",
            "is_unpaid": False,
            "is_overdue": False,
            "is_recurring": 0,
            "animal_number": (
                row.get("cow_number")
                or names.get(
                    (row.get("animal_type"), row.get("animal_id")),
                    herd_label if row.get("animal_type") == "herd" else "",
                )
            ),
        }
        filtered_tx.append(enriched)
        _record_domain_detail(domain, subdomain, tx_type, amt, day_val, enriched)

    # 3. Table costs (table indépendante des transactions, avec respect de tx_type, scope, échéance, récurrence, paiement partiel)
    for row in raw_costs:
        scope, a_code, c_code = _norm_scope(
            row.get("scope"), row.get("animal_type_code"), row.get("crop_type_code")
        )
        if not _scope_matches(scope, a_code, c_code, scope_filter, species_code, crop_code):
            continue

        day_val = row.get("date") or ""
        tx_type = _norm_tx_type(row.get("tx_type"))
        amt = float(row.get("amount") or 0.0)
        paid_amt, remaining_amt, p_status = _cost_payment_breakdown(row)
        due_dt = _norm_date(row.get("due_date"))
        is_rec = 1 if int(row.get("is_recurring") or 0) else 0
        rec_int = _norm_recurrence(row.get("recurrence_interval"))
        is_unpaid = tx_type == "expense" and p_status in _UNPAID_STATUSES and (remaining_amt > 0 or amt == 0)
        is_overdue = is_unpaid and bool(due_dt) and due_dt < ref_today

        # Suivi global sur le périmètre (hors filtre de date) pour signaler les factures/modèles masqués
        if is_unpaid:
            all_due_total += remaining_amt
            all_unpaid_count += 1
        if is_overdue:
            all_overdue_total += remaining_amt
            all_overdue_count += 1
        if is_rec and tx_type == "expense":
            all_recurring_count += 1
            all_recurring_monthly_total += amt * _monthly_factor(rec_int)

        if not _in_range(day_val, date_from, date_to):
            continue

        cat = str(row.get("category") or "other").lower()
        custom_cat = str(row.get("custom_category") or "").strip()
        subcat = str(row.get("subcategory") or "").strip()
        title = str(row.get("title") or "").strip()
        domain, subdomain = classify_domain(row, scope=scope, a_code=a_code, c_code=c_code)

        if is_unpaid:
            due_total += remaining_amt
            unpaid_count += 1
        if is_overdue:
            overdue_total += remaining_amt
            overdue_count += 1
        if is_rec and tx_type == "expense":
            recurring_count += 1
            recurring_monthly_total += amt * _monthly_factor(rec_int)

        rev_stream = None
        rev_substream = None
        if tx_type == "income":
            costs_income_total += amt
            costs_paid_income_total += paid_amt
            costs_unpaid_income_total += remaining_amt
            income_by_category[cat] = income_by_category.get(cat, 0.0) + amt
            rev_stream, rev_substream = classify_revenue_stream(
                row,
                source_table="costs",
                scope=scope,
                a_code=a_code,
                c_code=c_code,
            )
            _accumulate_revenue_stream(rev_stream, rev_substream, amt, paid_amt)
        else:
            costs_expense_total += amt
            costs_paid_expense_total += paid_amt
            costs_unpaid_expense_total += remaining_amt
            expense_cost_rows.append(row)
        _accumulate(day_val, tx_type, amt, scope, a_code, c_code, domain)

        cat_label = custom_cat if (cat == "custom" and custom_cat) else (subcat or cat)
        enriched_cost = {
            **row,
            "source_table": "costs",
            "entry_date": day_val,
            "tx_type": tx_type,
            "scope": scope,
            "animal_type_code": a_code,
            "crop_type_code": c_code,
            "domain": domain,
            "subdomain": subdomain,
            "revenue_stream": rev_stream,
            "revenue_substream": rev_substream,
            "title": title,
            "subcategory": subcat,
            "custom_category": custom_cat,
            "category_label": cat_label,
            "payment_status": p_status,
            "amount_paid": paid_amt,
            "paid_amount": paid_amt,
            "remaining_amount": remaining_amt,
            "due_date": due_dt,
            "is_recurring": is_rec,
            "recurrence_interval": rec_int,
            "is_unpaid": is_unpaid,
            "is_overdue": is_overdue,
        }
        filtered_costs.append(enriched_cost)
        if is_unpaid:
            due_costs.append(enriched_cost)
        _record_domain_detail(domain, subdomain, tx_type, amt, day_val, enriched_cost)

    service_totals = costs_service.cost_totals(expense_cost_rows) if expense_cost_rows else {}

    months_asc = []
    for ym in sorted(k for k in by_month if k != "—"):
        m = by_month[ym]
        rev_m = round(m["revenue"], 2)
        exp_m = round(m["expenses"], 2)
        prof_m = round(rev_m - exp_m, 2)
        months_asc.append({
            "month": ym,
            "revenue": rev_m,
            "expenses": exp_m,
            "cost": exp_m,
            "profit": prof_m,
            "margin": prof_m,
        })
    months_desc = list(reversed(months_asc))

    if len(months_asc) >= 2:
        trend_points = [
            {
                "label": m["month"],
                "date": m["month"],
                "revenue": m["revenue"],
                "expenses": m["expenses"],
                "profit": m["profit"],
            }
            for m in months_asc
        ]
    else:
        trend_points = []
        for dk in sorted(by_day):
            d_row = by_day[dk]
            rev_d = round(d_row["revenue"], 2)
            exp_d = round(d_row["expenses"], 2)
            trend_points.append({
                "label": dk,
                "date": dk,
                "revenue": rev_d,
                "expenses": exp_d,
                "profit": round(rev_d - exp_d, 2),
            })

    buckets = []
    for b in by_bucket.values():
        rev_b = round(b["revenue"], 2)
        exp_b = round(b["expenses"], 2)
        prof_b = round(rev_b - exp_b, 2)
        buckets.append({
            "key": b["key"],
            "scope": b["scope"],
            "code": b["code"],
            "revenue": rev_b,
            "expenses": exp_b,
            "profit": prof_b,
            "margin_pct": round((prof_b / rev_b) * 100.0, 1) if rev_b > 0 else 0.0,
        })
    buckets.sort(key=lambda x: -(abs(x["revenue"]) + abs(x["expenses"])))

    weighted_price = round((milk_estimated_total / milk_liters), 2) if milk_liters > 0 else 0.0
    total_rev_r = round(total_rev, 2)
    total_exp_r = round(total_exp, 2)
    profit_r = round(total_rev - total_exp, 2)
    margin_pct = round((profit_r / total_rev_r) * 100.0, 1) if total_rev_r > 0 else 0.0
    milk_unpaid = round(max(0.0, milk_estimated_total - milk_paid_total), 2)
    milk_pay_rate = round((milk_paid_total / milk_estimated_total) * 100.0, 1) if milk_estimated_total > 0 else 0.0
    tx_income_combined = round(tx_income_total + costs_income_total, 2)
    total_cash_in = round(milk_paid_total + tx_income_total + costs_paid_income_total, 2)
    total_cash_out = round(tx_expense_total + costs_paid_expense_total, 2)
    cash_net_r = round(total_cash_in - total_cash_out, 2)

    domain_summary = {}
    domain_distribution = []
    for dk in _DOMAIN_KEYS:
        d_exp = round(domain_exp.get(dk, 0.0), 2)
        d_rev = round(domain_rev.get(dk, 0.0), 2)
        d_pct = round((d_exp / total_exp_r) * 100.0, 1) if total_exp_r > 0 else 0.0
        domain_summary[dk] = {
            "domain": dk,
            "expenses": d_exp,
            "revenue": d_rev,
            "profit": round(d_rev - d_exp, 2),
            "share_pct": d_pct,
            "count": domain_counts.get(dk, 0),
        }
        domain_distribution.append(domain_summary[dk])

    e_total = round(energy_totals["solar"] + energy_totals["fuel"] + energy_totals["other"], 2)
    energy_months_all = sorted(set(energy_monthly_map.keys()) | {m["month"] for m in months_asc})
    energy_monthly = []
    for ym in energy_months_all:
        em = energy_monthly_map.get(ym, {"solar": 0.0, "fuel": 0.0, "other": 0.0, "total": 0.0})
        energy_monthly.append({
            "month": ym,
            "solar": round(em["solar"], 2),
            "fuel": round(em["fuel"], 2),
            "other": round(em["other"], 2),
            "total": round(em["total"], 2),
        })
    energy_rows.sort(key=lambda r: str(r.get("entry_date") or ""), reverse=True)
    energy_summary = {
        "solar": round(energy_totals["solar"], 2),
        "fuel": round(energy_totals["fuel"], 2),
        "other": round(energy_totals["other"], 2),
        "total": e_total,
        "solar_pct": round((energy_totals["solar"] / e_total) * 100.0, 1) if e_total > 0 else 0.0,
        "fuel_pct": round((energy_totals["fuel"] / e_total) * 100.0, 1) if e_total > 0 else 0.0,
        "other_pct": round((energy_totals["other"] / e_total) * 100.0, 1) if e_total > 0 else 0.0,
        "monthly": energy_monthly,
        "rows": energy_rows[:120],
    }

    crop_rows.sort(key=lambda r: str(r.get("entry_date") or ""), reverse=True)
    crop_buckets = [b for b in buckets if b["scope"] == "crop"]
    crops_summary = {
        "seeds_cost": round(crops_subtotals["seeds"], 2),
        "inputs_cost": round(crops_subtotals["inputs"], 2),
        "care_harvest_cost": round(crops_subtotals["other_crop"], 2),
        "expenses": domain_summary["crops_seeds"]["expenses"],
        "revenue": domain_summary["crops_seeds"]["revenue"],
        "profit": domain_summary["crops_seeds"]["profit"],
        "by_crop": crop_buckets,
        "rows": crop_rows[:120],
    }

    ops_rows.sort(key=lambda r: str(r.get("entry_date") or ""), reverse=True)
    operations_summary = {
        "labor_cost": round(ops_subtotals["labor"], 2),
        "maintenance_cost": round(ops_subtotals["maintenance"], 2),
        "overhead_cost": round(ops_subtotals["overhead"], 2),
        "expenses": domain_summary["operations"]["expenses"],
        "revenue": domain_summary["operations"]["revenue"],
        "profit": domain_summary["operations"]["profit"],
        "personnel_indicative": _read_personnel_indicative(db),
        "rows": ops_rows[:120],
    }

    cows_rows.sort(key=lambda r: str(r.get("entry_date") or ""), reverse=True)
    livestock_rows.sort(key=lambda r: str(r.get("entry_date") or ""), reverse=True)
    custom_rows.sort(key=lambda r: str(r.get("entry_date") or ""), reverse=True)
    cows_exp_total = round(sum(cows_cat_totals.values()), 2)
    cows_rev_total = round(milk_recognized_total + cows_tx_income, 2)
    cows_summary = {
        "milk_liters": round(milk_liters, 2),
        "weighted_price": weighted_price,
        "milk_estimated": round(milk_estimated_total, 2),
        "milk_paid": round(milk_paid_total, 2),
        "milk_unpaid": milk_unpaid,
        "milk_recognized": round(milk_recognized_total, 2),
        "milk_payment_rate_pct": milk_pay_rate,
        "feed_cost": round(cows_cat_totals["feed"], 2),
        "vet_cost": round(cows_cat_totals["vet"], 2),
        "insemination_cost": round(cows_cat_totals["insemination"], 2),
        "bedding_cost": round(cows_cat_totals["bedding"], 2),
        "other_cost": round(cows_cat_totals["other"], 2),
        "total_expenses": cows_exp_total,
        "total_revenue": cows_rev_total,
        "profit": round(cows_rev_total - cows_exp_total, 2),
        "cost_per_liter": round(cows_exp_total / milk_liters, 2) if milk_liters > 0 else 0.0,
        "cross_domain_expenses": round(cows_cross_domain_exp, 2),
        "cross_domain_revenue": round(cows_cross_domain_rev, 2),
        "rows": cows_rows[:120],
    }

    livestock_summary = {
        "expenses": domain_summary["livestock"]["expenses"],
        "revenue": domain_summary["livestock"]["revenue"],
        "profit": domain_summary["livestock"]["profit"],
        "by_species": [b for b in buckets if b["scope"] == "species"],
        "rows": livestock_rows[:120],
    }

    due_costs.sort(key=lambda r: (0 if r.get("due_date") else 1, r.get("due_date") or "9999-12-31", str(r.get("entry_date") or "")))
    period_filtered = bool(date_from or date_to)
    hidden_due_count = max(0, all_unpaid_count - unpaid_count) if period_filtered else 0
    hidden_due_total = round(max(0.0, all_due_total - due_total), 2) if period_filtered else 0.0
    hidden_overdue_count = max(0, all_overdue_count - overdue_count) if period_filtered else 0
    hidden_recurring_count = max(0, all_recurring_count - recurring_count) if period_filtered else 0
    hidden_recurring_monthly = round(max(0.0, all_recurring_monthly_total - recurring_monthly_total), 2) if period_filtered else 0.0
    payables_summary = {
        "due_total": round(due_total, 2),
        "unpaid_count": unpaid_count,
        "overdue_total": round(overdue_total, 2),
        "overdue_count": overdue_count,
        "recurring_count": recurring_count,
        "recurring_monthly_total": round(recurring_monthly_total, 2),
        "milk_receivable": milk_unpaid,
        "period_filtered": period_filtered,
        "all_due_total": round(all_due_total, 2),
        "all_unpaid_count": all_unpaid_count,
        "all_overdue_total": round(all_overdue_total, 2),
        "all_overdue_count": all_overdue_count,
        "all_recurring_count": all_recurring_count,
        "all_recurring_monthly_total": round(all_recurring_monthly_total, 2),
        "hidden_due_count": hidden_due_count,
        "hidden_due_total": hidden_due_total,
        "hidden_overdue_count": hidden_overdue_count,
        "hidden_recurring_count": hidden_recurring_count,
        "hidden_recurring_monthly_total": hidden_recurring_monthly,
        "due_costs": due_costs[:80],
    }

    cash_summary = {
        "milk_liters": round(milk_liters, 2),
        "weighted_price": weighted_price,
        "milk_estimated": round(milk_estimated_total, 2),
        "milk_invoiced": round(milk_estimated_total, 2),
        "milk_paid": round(milk_paid_total, 2),
        "milk_recognized": round(milk_recognized_total, 2),
        "milk_unpaid": milk_unpaid,
        "milk_payment_rate_pct": milk_pay_rate,
        "payments_count": len(filtered_payments),
        "tx_income": tx_income_combined,
        "tx_expense": round(tx_expense_total, 2),
        "costs_expense": round(costs_expense_total, 2),
        "costs_paid_expense": round(costs_paid_expense_total, 2),
        "costs_unpaid_expense": round(costs_unpaid_expense_total, 2),
        "costs_paid_income": round(costs_paid_income_total, 2),
        "costs_unpaid_income": round(costs_unpaid_income_total, 2),
        "tx_income_count": tx_income_count,
        "tx_expense_count": tx_expense_count,
        "costs_count": len(filtered_costs),
        "total_revenue": total_rev_r,
        "total_cash_in": total_cash_in,
        "total_cash_out": total_cash_out,
        "total_expenses": total_exp_r,
        "net_profit": profit_r,
        "cash_net": cash_net_r,
        "accrual_vs_cash_gap": round(profit_r - cash_net_r, 2),
        "margin_pct": margin_pct,
        "payables_due": payables_summary["due_total"],
        "overdue_count": overdue_count,
    }

    revenue_streams_map: dict[str, dict[str, Any]] = {}
    revenue_distribution: list[dict[str, Any]] = []
    for sk in _REVENUE_STREAM_KEYS:
        meta = _REVENUE_STREAM_META[sk]
        s_amt = round(rev_stream_totals.get(sk, 0.0), 2)
        s_cash = round(rev_stream_cash.get(sk, 0.0), 2)
        s_pct = round((s_amt / total_rev_r) * 100.0, 1) if total_rev_r > 0 else 0.0
        entry_s = {
            "key": sk,
            "stream": sk,
            "label_fr": meta["label_fr"],
            "label_ar": meta["label_ar"],
            "color": meta["color"],
            "amount": s_amt,
            "cash_in": s_cash,
            "share_pct": s_pct,
            "count": rev_stream_counts.get(sk, 0),
        }
        revenue_streams_map[sk] = entry_s
        revenue_distribution.append(entry_s)

    revenue_summary = {
        "total_revenue": total_rev_r,
        "total_cash_in": total_cash_in,
        "streams": revenue_streams_map,
        "distribution": revenue_distribution,
        "sub_breakdown": {k: round(v, 2) for k, v in rev_substream_totals.items()},
        "excluded_indicative": {
            "unlinked_production_logs": unlinked_prod_count,
            "unrecorded_harvests": unlinked_harvests_count,
            "warehouse_movements_ignored": True,
            "internal_feed_deductions_ignored": True,
        },
    }

    financial_status = compute_financial_status(
        total_revenue=total_rev_r,
        total_expenses=total_exp_r,
        net_profit=profit_r,
        margin_pct=margin_pct,
        cash_net=cash_net_r,
        cash_in=total_cash_in,
        cash_out=total_cash_out,
        revenue_streams=revenue_distribution,
        domain_distribution=domain_distribution,
        payables_summary=payables_summary,
    )

    return {
        "date_from": date_from,
        "date_to": date_to,
        "scope_filter": scope_filter or "all",
        "species_code": species_code or "",
        "crop_code": crop_code or "",
        "revenue": total_rev_r,
        "expenses": total_exp_r,
        "profit": profit_r,
        "margin_pct": margin_pct,
        "weighted_price": weighted_price,
        "cash_summary": cash_summary,
        "revenue_summary": revenue_summary,
        "financial_status": financial_status,
        "months_asc": months_asc,
        "months_desc": months_desc,
        "trend_points": trend_points,
        "by_bucket": buckets,
        "domain_summary": domain_summary,
        "domain_distribution": domain_distribution,
        "energy_summary": energy_summary,
        "crops_summary": crops_summary,
        "operations_summary": operations_summary,
        "cows_summary": cows_summary,
        "livestock_summary": livestock_summary,
        "payables_summary": payables_summary,
        "custom_rows": custom_rows[:120],
        "service_totals": service_totals,
        "transactions_by_category": {k: round(v, 2) for k, v in expense_by_category.items()},
        "income_by_category": {k: round(v, 2) for k, v in income_by_category.items()},
        "transactions": filtered_tx,
        "cost_rows": filtered_costs,
        "payments": filtered_payments,
    }


def compute_finance_ledger(
    db,
    is_ar: bool = False,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
    days: int | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Synthèse financière principale (mensuel, domaines, marges par vache, journaux)."""
    df, dt, norm_days = resolve_period(today, days=days, date_from=date_from, date_to=date_to)
    core = compute_reconciled_financials(
        db,
        is_ar=is_ar,
        date_from=df,
        date_to=dt,
        scope_filter=scope_filter or "all",
        species_code=species_code or "",
        crop_code=crop_code or "",
        today=today,
    )
    cows = db.rows("cows")
    if _scope_matches("species", "cows", None, scope_filter, species_code, crop_code):
        margins, _, cow_margins_summary = compute_cow_margins_with_summary(
            db,
            core["payments"],
            core["transactions"],
            cows,
            date_from=df,
            date_to=dt,
            costs_rows=core["cost_rows"],
        )
    else:
        margins = []
        cow_margins_summary = {}

    cows_summary = {**core["cows_summary"], "margins_summary": cow_margins_summary}

    return {
        "days": norm_days,
        "date_from": core["date_from"],
        "date_to": core["date_to"],
        "scope_filter": core["scope_filter"],
        "months": core["months_desc"],
        "months_chronological": core["months_asc"],
        "trend_points": core["trend_points"],
        "payments": core["payments"],
        "margins": margins,
        "cow_margins_summary": cow_margins_summary,
        "transactions": core["transactions"],
        "cost_rows": core["cost_rows"],
        "custom_rows": core["custom_rows"],
        "service_totals": core["service_totals"],
        "transactions_by_category": core["transactions_by_category"],
        "income_by_category": core["income_by_category"],
        "by_bucket": core["by_bucket"],
        "domain_summary": core["domain_summary"],
        "domain_distribution": core["domain_distribution"],
        "energy_summary": core["energy_summary"],
        "crops_summary": core["crops_summary"],
        "operations_summary": core["operations_summary"],
        "cows_summary": cows_summary,
        "livestock_summary": core["livestock_summary"],
        "payables_summary": core["payables_summary"],
        "cash_summary": core["cash_summary"],
        "revenue_summary": core["revenue_summary"],
        "financial_status": core["financial_status"],
        "weighted_price": core["weighted_price"],
        "totals": {
            "revenue": core["revenue"],
            "cost": core["expenses"],
            "expenses": core["expenses"],
            "margin": core["profit"],
            "profit": core["profit"],
            "margin_pct": core["margin_pct"],
            "cash_net": core["cash_summary"]["cash_net"],
            "status": core["financial_status"]["status"],
        },
    }


def compute_production_costs(
    db,
    today: date,
    days: int | None = 90,
    *,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
) -> dict[str, Any]:
    """Synthèse réconciliée des coûts de production et revenus sur la période/périmètre demandé."""
    df, dt, norm_days = resolve_period(today, days=days, date_from=date_from, date_to=date_to)
    core = compute_reconciled_financials(
        db,
        date_from=df,
        date_to=dt,
        scope_filter=scope_filter or "all",
        species_code=species_code or "",
        crop_code=crop_code or "",
        today=today,
    )
    return {
        "days": norm_days,
        "date_from": core["date_from"],
        "date_to": core["date_to"],
        "scope_filter": core["scope_filter"],
        "service_totals": core["service_totals"],
        "transactions_by_category": core["transactions_by_category"],
        "income_by_category": core["income_by_category"],
        "transactions": core["transactions"][:120],
        "cost_rows": core["cost_rows"][:120],
        "payments": core["payments"][:120],
        "revenue": core["revenue"],
        "expenses": core["expenses"],
        "profit": core["profit"],
        "margin": core["profit"],
        "margin_pct": core["margin_pct"],
        "by_bucket": core["by_bucket"],
        "domain_summary": core["domain_summary"],
        "domain_distribution": core["domain_distribution"],
        "energy_summary": core["energy_summary"],
        "crops_summary": core["crops_summary"],
        "operations_summary": core["operations_summary"],
        "cows_summary": core["cows_summary"],
        "livestock_summary": core["livestock_summary"],
        "payables_summary": core["payables_summary"],
        "months": core["months_asc"],
        "trend_points": core["trend_points"],
        "cash_summary": core["cash_summary"],
        "revenue_summary": core["revenue_summary"],
        "financial_status": core["financial_status"],
    }


def compute_scoped_analytics(
    db,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
    *,
    days: int | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Synthèse analytique unifiée (multi-espèces, cultures, frais généraux, énergie)."""
    df, dt, norm_days = resolve_period(today, days=days, date_from=date_from, date_to=date_to)
    core = compute_reconciled_financials(
        db,
        date_from=df,
        date_to=dt,
        scope_filter=scope_filter or "all",
        species_code=species_code or "",
        crop_code=crop_code or "",
        today=today,
    )
    return {
        "days": norm_days,
        "date_from": core["date_from"],
        "date_to": core["date_to"],
        "scope_filter": core["scope_filter"],
        "revenue": core["revenue"],
        "expenses": core["expenses"],
        "profit": core["profit"],
        "margin_pct": core["margin_pct"],
        "months": core["months_asc"][-12:],
        "trend_points": core["trend_points"],
        "by_bucket": core["by_bucket"],
        "domain_summary": core["domain_summary"],
        "domain_distribution": core["domain_distribution"],
        "energy_summary": core["energy_summary"],
        "crops_summary": core["crops_summary"],
        "operations_summary": core["operations_summary"],
        "cows_summary": core["cows_summary"],
        "livestock_summary": core["livestock_summary"],
        "payables_summary": core["payables_summary"],
        "cash_summary": core["cash_summary"],
        "revenue_summary": core["revenue_summary"],
        "financial_status": core["financial_status"],
        "transactions_by_category": core["transactions_by_category"],
        "income_by_category": core["income_by_category"],
        "service_totals": core["service_totals"],
    }


def reconciliation_notes() -> dict[str, str]:
    """Notes d'alignement entre ``finance``, ``costs`` et ``finance_analytics``."""
    return {
        "source_of_truth": "compute_reconciled_financials() dans Financial management/backend/reconciliation.py",
        "tx_type_rule": "transactions et costs séparent strictement tx_type='income' (recettes) et tx_type='expense' (dépenses).",
        "milk_center_payments": "Revenu lait reconnu = amount_paid si > 0 sinon litres*prix/L (scope species:cows), avec suivi séparé estimé vs encaissé vs reste dû dans cash_summary.",
        "revenue_streams": "Chaque recette (milk_center_payments, transactions income, costs income) est ventilée sans chevauchement en 4 flux exclusifs : milk, meat_live_animals, organic_fertilizer, crops_other.",
        "financial_status": "Statut de performance : succeeding (résultat > 0, marge >= 10%, trésorerie >= 0), at_risk (proche équilibre / marge < 10% / trésorerie négative / sans activité), failing (résultat net < 0).",
        "cash_vs_accrual": "cash_net = total_cash_in - total_cash_out (seules les charges payées ou partiellement payées sortent en trésorerie), distinct du résultat net comptable (revenue - expenses).",
        "cow_margins": "Marges par vache = lait reconnu + recettes vache - (coûts directs vache + part allouée des coûts troupeau issus de transactions et costs, hors jeunes bovins).",
        "domain_partition": "Chaque dépense est classée dans un unique domaine (livestock, crops_seeds, operations, energy, custom) afin que la somme égale exactement total_expenses.",
        "costs_and_double_counting": "costs s'additionne aux transactions sans chevauchement ; les mouvements de stock entrepôt, consommations internes d'aliments, récoltes non vendues et journaux indicatifs non liés (species_*_logs, farm_personnel) ne sont jamais additionnés aux recettes.",
    }
