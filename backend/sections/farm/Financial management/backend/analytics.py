"""Logique métier & agrégation financière — source unique de vérité.

Reconcilie strictement :
- ``transactions`` (séparées par ``tx_type`` : ``income`` vs ``expense``),
- ``costs`` (coûts de production via ``services.costs.cost_totals`` + ``tx_type``),
- ``milk_center_payments`` (estimé ``litres * prix/L``, payé ``amount_paid``, reconnu
  ``amount_paid or estimé``, sans double comptage),
avec prise en charge homogène des plages de dates (``date_from``, ``date_to``, ``days``)
et des périmètres (``all``, ``species``, ``species:<code>``, ``crop``, ``crop:<code>``,
``overhead``) pour ``finance``, ``costs`` et ``finance_analytics``.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from services import costs as costs_service


def _norm_tx_type(value: Any) -> str:
    return "income" if str(value or "expense").strip().lower() == "income" else "expense"


def _norm_scope(
    scope: Any,
    animal_type_code: Any = None,
    crop_type_code: Any = None,
) -> tuple[str, str | None, str | None]:
    sc = str(scope or "species").strip().lower()
    if sc not in ("species", "crop", "overhead"):
        sc = "species"
    if sc == "species":
        a_code = str(animal_type_code or "cows").strip() or "cows"
        return "species", a_code, None
    if sc == "crop":
        c_code = str(crop_type_code or "").strip() or None
        return "crop", None, c_code
    return "overhead", None, None


def _norm_date(value: Any) -> str | None:
    if value in (None, ""):
        return None
    s = str(value).strip()
    if not s:
        return None
    return s[:10]


def resolve_period(
    today: date | None = None,
    *,
    days: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> tuple[str | None, str | None, int | None]:
    """Résout ``(date_from, date_to, days)`` sans ambiguïté."""
    df = _norm_date(date_from)
    dt = _norm_date(date_to)
    norm_days: int | None = None
    if days not in (None, ""):
        norm_days = int(days)
        if df is None and dt is None and norm_days > 0 and today is not None:
            df = (today - timedelta(days=norm_days)).isoformat()
    return df, dt, norm_days


def _in_range(day_str: Any, date_from: str | None, date_to: str | None) -> bool:
    if not day_str:
        return not (date_from or date_to)
    d = str(day_str).strip()[:10]
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def _scope_matches(
    scope: str,
    a_code: str | None,
    c_code: str | None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
) -> bool:
    if species_code:
        return scope == "species" and a_code == species_code
    if crop_code:
        return scope == "crop" and c_code == crop_code
    sf = str(scope_filter or "all").strip()
    if sf and sf != "all":
        if sf in ("species", "crop", "overhead"):
            return scope == sf
        if sf.startswith("species:"):
            return scope == "species" and a_code == sf.split(":", 1)[1]
        if sf.startswith("crop:"):
            return scope == "crop" and c_code == sf.split(":", 1)[1]
    return True


def _milk_estimated(payment: dict) -> float:
    return float(payment.get("liters") or 0.0) * float(payment.get("price_per_liter") or 0.0)


def _milk_paid(payment: dict) -> float:
    return float(payment.get("amount_paid") or 0.0)


def _milk_recognized(payment: dict) -> float:
    paid = _milk_paid(payment)
    return paid if paid > 0 else _milk_estimated(payment)


def _animal_names(db, is_ar: bool = False) -> tuple[dict[tuple[str, int], str], str]:
    names = {
        (kind, row["id"]): row["number"]
        for kind, table in (("cow", "cows"), ("heifer", "heifers"), ("calf", "calves"))
        for row in db.rows(table)
    }
    herd_label = "القطيع" if is_ar else "Troupeau"
    return names, herd_label


def compute_cow_margins(
    db,
    payments: list[dict],
    tx: list[dict],
    cows: list[dict],
    date_from: str | None = None,
    date_to: str | None = None,
) -> tuple[list[dict], float]:
    """Calcule la marge brute par vache sur les mois payés.

    Seules les dépenses (``tx_type == 'expense'``) de périmètre compatible
    (hors cultures/frais généraux) sont imputées au coût par vache.
    """
    filtered_payments = [p for p in (payments or []) if _in_range(p.get("day"), date_from, date_to)]
    paid_months = {p["day"][:7] for p in filtered_payments if p.get("day")}
    costs_by_cow: dict[int, float] = {}
    for row in tx or []:
        if _norm_tx_type(row.get("tx_type")) == "income":
            continue
        scope, a_code, _ = _norm_scope(row.get("scope"), row.get("animal_type_code"), row.get("crop_type_code"))
        if scope != "species" or (a_code and a_code != "cows"):
            continue
        day = row.get("day") or ""
        if not _in_range(day, date_from, date_to):
            continue
        if paid_months and day[:7] not in paid_months:
            continue
        if not paid_months:
            continue
        key = row.get("animal_id") if row.get("animal_type") == "cow" else None
        if key is None and row.get("cow_number"):
            cow = next((c for c in cows if c["number"] == row["cow_number"]), None)
            key = cow["id"] if cow else None
        if key is not None:
            costs_by_cow[int(key)] = costs_by_cow.get(int(key), 0.0) + float(row.get("amount") or 0.0)

    litres_total = sum(float(p.get("liters") or 0.0) for p in filtered_payments)
    estimated_total = sum(_milk_estimated(p) for p in filtered_payments)
    recognized_total = sum(_milk_recognized(p) for p in filtered_payments)
    weighted_price = (estimated_total / litres_total) if litres_total else 0.0
    recognized_per_liter = (recognized_total / litres_total) if litres_total else 0.0

    margins = []
    for cow in cows:
        liters = sum(
            float(r.get("liters") or 0.0)
            for r in db.cow_milk_rows(cow["number"])
            if _in_range(r.get("day"), date_from, date_to)
            and (r.get("day") or "")[:7] in paid_months
        )
        revenue = liters * recognized_per_liter
        cost = costs_by_cow.get(int(cow["id"]), 0.0)
        margins.append({
            "id": cow["id"],
            "number": cow["number"],
            "liters": round(liters, 2),
            "revenue": round(revenue, 2),
            "cost": round(cost, 2),
            "margin": round(revenue - cost, 2),
        })
    return margins, round(weighted_price, 2)


def compute_reconciled_financials(
    db,
    *,
    is_ar: bool = False,
    date_from: str | None = None,
    date_to: str | None = None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
) -> dict[str, Any]:
    """Cœur unique de calcul réconciliant transactions, costs et milk_center_payments."""
    raw_tx = db.rows("transactions", "day DESC, id DESC")
    raw_costs = db.rows("costs", "date DESC, id DESC")
    raw_payments = db.rows("milk_center_payments", "day DESC, id DESC")

    names, herd_label = _animal_names(db, is_ar=is_ar)

    total_rev = 0.0
    total_exp = 0.0
    tx_income_total = 0.0
    tx_expense_total = 0.0
    costs_income_total = 0.0
    costs_expense_total = 0.0
    tx_income_count = 0
    tx_expense_count = 0

    milk_liters = 0.0
    milk_estimated_total = 0.0
    milk_paid_total = 0.0
    milk_recognized_total = 0.0

    expense_by_category: dict[str, float] = {}
    income_by_category: dict[str, float] = {}
    by_month: dict[str, dict[str, float]] = {}
    by_bucket: dict[str, dict[str, Any]] = {}

    filtered_tx: list[dict[str, Any]] = []
    filtered_costs: list[dict[str, Any]] = []
    expense_cost_rows: list[dict[str, Any]] = []
    filtered_payments: list[dict[str, Any]] = []

    def _accumulate(day_val: str, kind: str, amt: float, scope: str, a_code: str | None, c_code: str | None) -> None:
        nonlocal total_rev, total_exp
        ym = str(day_val or "")[:7] or "—"
        m_entry = by_month.setdefault(
            ym,
            {"month": ym, "revenue": 0.0, "expenses": 0.0, "cost": 0.0, "profit": 0.0, "margin": 0.0},
        )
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
            b_entry["revenue"] += amt
        else:
            total_exp += amt
            m_entry["expenses"] += amt
            b_entry["expenses"] += amt

    # 1. Paiements laitiers (périmètre species:cows uniquement)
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
        _accumulate(day_val, "income", rec, "species", "cows", None)
        filtered_payments.append({
            **p,
            "estimated": round(est, 2),
            "recognized": round(rec, 2),
            "unpaid": round(max(0.0, est - paid), 2),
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
        if tx_type == "income":
            tx_income_total += amt
            tx_income_count += 1
            income_by_category[cat] = income_by_category.get(cat, 0.0) + amt
        else:
            tx_expense_total += amt
            tx_expense_count += 1
            expense_by_category[cat] = expense_by_category.get(cat, 0.0) + amt
        _accumulate(day_val, tx_type, amt, scope, a_code, c_code)
        filtered_tx.append({
            **row,
            "tx_type": tx_type,
            "scope": scope,
            "animal_type_code": a_code,
            "crop_type_code": c_code,
            "animal_number": (
                row.get("cow_number")
                or names.get(
                    (row.get("animal_type"), row.get("animal_id")),
                    herd_label if row.get("animal_type") == "herd" else "",
                )
            ),
        })

    # 3. Table costs (table indépendante des transactions, avec respect de tx_type & scope)
    for row in raw_costs:
        day_val = row.get("date") or ""
        if not _in_range(day_val, date_from, date_to):
            continue
        scope, a_code, c_code = _norm_scope(
            row.get("scope"), row.get("animal_type_code"), row.get("crop_type_code")
        )
        if not _scope_matches(scope, a_code, c_code, scope_filter, species_code, crop_code):
            continue
        tx_type = _norm_tx_type(row.get("tx_type"))
        amt = float(row.get("amount") or 0.0)
        cat = str(row.get("category") or "other").lower()
        if tx_type == "income":
            costs_income_total += amt
            income_by_category[cat] = income_by_category.get(cat, 0.0) + amt
        else:
            costs_expense_total += amt
            expense_cost_rows.append(row)
        _accumulate(day_val, tx_type, amt, scope, a_code, c_code)
        filtered_costs.append({
            **row,
            "tx_type": tx_type,
            "scope": scope,
            "animal_type_code": a_code,
            "crop_type_code": c_code,
        })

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
    total_cash_in = round(milk_paid_total + tx_income_combined, 2)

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
        "tx_income_count": tx_income_count,
        "tx_expense_count": tx_expense_count,
        "costs_count": len(filtered_costs),
        "total_revenue": total_rev_r,
        "total_cash_in": total_cash_in,
        "total_expenses": total_exp_r,
        "net_profit": profit_r,
        "cash_net": round(total_cash_in - total_exp_r, 2),
        "margin_pct": margin_pct,
    }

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
        "months_asc": months_asc,
        "months_desc": months_desc,
        "by_bucket": buckets,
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
    """Synthèse financière principale (mensuel, marges par vache, transactions, coûts, paiements lait)."""
    df, dt, norm_days = resolve_period(today, days=days, date_from=date_from, date_to=date_to)
    core = compute_reconciled_financials(
        db,
        is_ar=is_ar,
        date_from=df,
        date_to=dt,
        scope_filter=scope_filter or "all",
        species_code=species_code or "",
        crop_code=crop_code or "",
    )
    cows = db.rows("cows")
    if _scope_matches("species", "cows", None, scope_filter, species_code, crop_code):
        margins, _ = compute_cow_margins(
            db,
            core["payments"],
            core["transactions"],
            cows,
            date_from=df,
            date_to=dt,
        )
    else:
        margins = []

    return {
        "days": norm_days,
        "date_from": core["date_from"],
        "date_to": core["date_to"],
        "scope_filter": core["scope_filter"],
        "months": core["months_desc"],
        "months_chronological": core["months_asc"],
        "payments": core["payments"],
        "margins": margins,
        "transactions": core["transactions"],
        "cost_rows": core["cost_rows"],
        "service_totals": core["service_totals"],
        "transactions_by_category": core["transactions_by_category"],
        "income_by_category": core["income_by_category"],
        "by_bucket": core["by_bucket"],
        "cash_summary": core["cash_summary"],
        "weighted_price": core["weighted_price"],
        "totals": {
            "revenue": core["revenue"],
            "cost": core["expenses"],
            "expenses": core["expenses"],
            "margin": core["profit"],
            "profit": core["profit"],
            "margin_pct": core["margin_pct"],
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
        "months": core["months_asc"],
        "cash_summary": core["cash_summary"],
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
    """Synthèse analytique unifiée (multi-espèces, cultures, frais généraux)."""
    df, dt, norm_days = resolve_period(today, days=days, date_from=date_from, date_to=date_to)
    core = compute_reconciled_financials(
        db,
        date_from=df,
        date_to=dt,
        scope_filter=scope_filter or "all",
        species_code=species_code or "",
        crop_code=crop_code or "",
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
        "by_bucket": core["by_bucket"],
        "cash_summary": core["cash_summary"],
        "transactions_by_category": core["transactions_by_category"],
        "income_by_category": core["income_by_category"],
        "service_totals": core["service_totals"],
    }


def reconciliation_notes() -> dict[str, str]:
    """Notes d'alignement entre ``finance``, ``costs`` et ``finance_analytics``."""
    return {
        "source_of_truth": "compute_reconciled_financials() dans Financial management/backend/analytics.py",
        "tx_type_rule": "transactions et costs séparent strictement tx_type='income' (recettes) et tx_type='expense' (dépenses).",
        "milk_center_payments": "Revenu lait reconnu = amount_paid si > 0 sinon litres*prix/L (scope species:cows), avec suivi séparé estimé vs encaissé vs reste dû dans cash_summary.",
        "costs_and_double_counting": "costs s'additionne aux transactions sans chevauchement ; les journaux indicatifs (Fourrages, species_*_logs) ne sont jamais additionnés.",
    }
