"""Finance and cost queries."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import (
    _fmt,
    _loc,
    _pack,
    _period_label,
)

def _query_finance(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    op = slots["operation"]
    badge = _loc(lang, "المالية والتكاليف", "Finances & Coûts", "Finance & Costs")
    p_lbl = _period_label(win, lang)
    cfg = db.settings()
    milk_price = float(cfg.get("milk_price") or 0.0)

    def _fin_agg(s_iso: str, e_iso: str) -> dict[str, Any]:
        txs = db.con.execute(
            "SELECT * FROM transactions WHERE day BETWEEN ? AND ? ORDER BY day DESC",
            (s_iso, e_iso),
        ).fetchall()
        c_rows = db.con.execute(
            "SELECT * FROM costs WHERE date BETWEEN ? AND ? ORDER BY date DESC",
            (s_iso, e_iso),
        ).fetchall()
        pays = db.con.execute(
            "SELECT day, liters, amount_paid FROM milk_center_payments WHERE day BETWEEN ? AND ? ORDER BY day DESC",
            (s_iso, e_iso),
        ).fetchall()
        by_cat: dict[str, float] = {}
        expenses = 0.0
        tx_income = 0.0
        for r in txs:
            amt = float(r["amount"] or 0.0)
            cat = str(r["category"] or "other")
            kind = str((r["tx_type"] if "tx_type" in r.keys() else "expense") or "expense").strip().lower()
            if kind == "income":
                tx_income += amt
            else:
                expenses += amt
                by_cat[cat] = by_cat.get(cat, 0.0) + amt
        for r in c_rows:
            amt = float(r["amount"] or 0.0)
            cat = str(r["category"] or "other")
            kind = str((r["tx_type"] if "tx_type" in r.keys() else "expense") or "expense").strip().lower()
            if kind == "income":
                tx_income += amt
            else:
                expenses += amt
                by_cat[cat] = by_cat.get(cat, 0.0) + amt
        milk_revenue = sum(float(p["amount_paid"] or 0.0) for p in pays)
        milk_liters = sum(float(p["liters"] or 0.0) for p in pays)
        if milk_revenue <= 0 and milk_price > 0:
            m_row = db.con.execute(
                "SELECT COALESCE(SUM(COALESCE(delivered,0)+COALESCE(calves_milk,0)+COALESCE(self_milk,0)), 0) AS l "
                "FROM milk WHERE day BETWEEN ? AND ?",
                (s_iso, e_iso),
            ).fetchone()
            lit = float(m_row["l"] or 0.0) if m_row else 0.0
            if lit > 0:
                milk_liters = lit
                milk_revenue = lit * milk_price
        revenue = milk_revenue + tx_income
        profit = revenue - expenses
        return {
            "revenue": revenue,
            "expenses": expenses,
            "profit": profit,
            "milk_liters": milk_liters,
            "by_cat": by_cat,
            "tx_count": len(txs) + len(c_rows),
            "tx_rows": [(str(r["day"]), str(r["category"]), float(r["amount"] or 0), str(r["description"] or "—")) for r in txs]
            + [(str(r["date"]), str(r["category"]), float(r["amount"] or 0), str(r["notes"] or "—")) for r in c_rows],
        }

    cur = _fin_agg(win["start_iso"], win["end_iso"])
    if op == "compare":
        prv = _fin_agg(win["prev_start_iso"], win["prev_end_iso"])
        diff_p = cur["profit"] - prv["profit"]
        diff_e = cur["expenses"] - prv["expenses"]
        title = _loc(lang, "مقارنة الأرباح والتكاليف", "Comparaison financière", "Financial Comparison")
        reply = _loc(
            lang,
            f"مقارنة المالية ({p_lbl}): المداخيل {_fmt(cur['revenue'], 0)} دج، التكاليف {_fmt(cur['expenses'], 0)} دج، الربح الصافي {_fmt(cur['profit'], 0)} دج مقابل {_fmt(prv['profit'], 0)} دج سابقًا (الفارق {_fmt(diff_p, 0)} دج).",
            f"Comparaison financière ({p_lbl}) : revenus {_fmt(cur['revenue'], 0)} DA, coûts {_fmt(cur['expenses'], 0)} DA, marge {_fmt(cur['profit'], 0)} DA contre {_fmt(prv['profit'], 0)} DA précédemment (écart {_fmt(diff_p, 0)} DA).",
            f"Financial comparison ({p_lbl}): revenue {_fmt(cur['revenue'], 0)} DA, costs {_fmt(cur['expenses'], 0)} DA, profit {_fmt(cur['profit'], 0)} DA vs {_fmt(prv['profit'], 0)} DA previously (diff {_fmt(diff_p, 0)} DA).",
        )
        chart = {
            "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "DA",
            "colors": ["#94a3b8", "#2c74a7"],
            "items": [
                {"label": _loc(lang, "التكاليف", "Coûts", "Costs"), "values": [round(prv["expenses"], 0), round(cur["expenses"], 0)]},
                {"label": _loc(lang, "المداخيل", "Revenus", "Revenue"), "values": [round(prv["revenue"], 0), round(cur["revenue"], 0)]},
                {"label": _loc(lang, "الربح", "Marge", "Profit"), "values": [round(prv["profit"], 0), round(cur["profit"], 0)]},
            ],
        }
        tbl = {
            "title": title,
            "columns": [_loc(lang, "المؤشر", "Indicateur", "Metric"), _loc(lang, "الحالي", "Actuel", "Current"), _loc(lang, "السابق", "Précédent", "Previous"), _loc(lang, "الفارق", "Écart", "Change")],
            "rows": [
                [_loc(lang, "المداخيل", "Revenus", "Revenue"), _fmt(cur["revenue"], 0), _fmt(prv["revenue"], 0), f"{cur['revenue'] - prv['revenue']:+.0f}"],
                [_loc(lang, "التكاليف", "Coûts", "Costs"), _fmt(cur["expenses"], 0), _fmt(prv["expenses"], 0), f"{diff_e:+.0f}"],
                [_loc(lang, "الربح الصافي", "Marge nette", "Net profit"), _fmt(cur["profit"], 0), _fmt(prv["profit"], 0), f"{diff_p:+.0f}"],
            ],
        }
        fields = [
            {"label": _loc(lang, "المداخيل", "Revenus", "Revenue"), "value": f"{_fmt(cur['revenue'], 0)} DA"},
            {"label": _loc(lang, "التكاليف", "Coûts", "Costs"), "value": f"{_fmt(cur['expenses'], 0)} DA"},
            {"label": _loc(lang, "الربح الصافي", "Marge", "Profit"), "value": f"{_fmt(cur['profit'], 0)} DA"},
        ]
        return _pack(
            reply=reply, domain="finance", operation="compare", lang=lang, win=win,
            card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
            chart=chart, tables=[tbl],
            quick_actions=[{"label": _loc(lang, "فتح التكاليف", "Ouvrir Coûts", "Open Costs"), "kind": "nav", "target": "#/costs", "primary": True}],
            slots=slots,
        )

    title = _loc(lang, "الأرباح والتكاليف", "Coûts et bénéfices", "Profit & Costs")
    cost_per_l = (cur["expenses"] / cur["milk_liters"]) if cur["milk_liters"] > 0 else None
    reply = _loc(
        lang,
        f"الملخص المالي ({p_lbl}): المداخيل {_fmt(cur['revenue'], 0)} دج، التكاليف {_fmt(cur['expenses'], 0)} دج، الربح الصافي {_fmt(cur['profit'], 0)} دج.",
        f"Bilan financier ({p_lbl}) : revenus {_fmt(cur['revenue'], 0)} DA, dépenses {_fmt(cur['expenses'], 0)} DA, bénéfice net {_fmt(cur['profit'], 0)} DA.",
        f"Financial summary ({p_lbl}): revenue {_fmt(cur['revenue'], 0)} DA, costs {_fmt(cur['expenses'], 0)} DA, net profit {_fmt(cur['profit'], 0)} DA.",
    )
    fields = [
        {"label": _loc(lang, "المداخيل", "Revenus", "Revenue"), "value": f"{_fmt(cur['revenue'], 0)} DA"},
        {"label": _loc(lang, "التكاليف", "Coûts", "Costs"), "value": f"{_fmt(cur['expenses'], 0)} DA"},
        {"label": _loc(lang, "الربح الصافي", "Bénéfice net", "Net profit"), "value": f"{_fmt(cur['profit'], 0)} DA"},
    ]
    if cost_per_l is not None:
        fields.append({"label": _loc(lang, "تكلفة اللتر", "Coût / L", "Cost / L"), "value": f"{_fmt(cost_per_l, 1)} DA"})
    cat_items = [{"label": k, "values": [round(v, 0)]} for k, v in sorted(cur["by_cat"].items(), key=lambda kv: -kv[1])]
    chart = {
        "kind": "bars", "title": title, "subtitle": p_lbl, "unit": "DA",
        "colors": ["#4c9a3a"],
        "items": cat_items if cat_items else [
            {"label": _loc(lang, "المداخيل", "Revenus", "Revenue"), "values": [round(cur["revenue"], 0)]},
            {"label": _loc(lang, "التكاليف", "Coûts", "Costs"), "values": [round(cur["expenses"], 0)]},
        ],
    } if (op == "trend" or cat_items or cur["revenue"] > 0 or cur["expenses"] > 0) else None
    tbls = []
    if cur["tx_rows"] and op in {"list", "detail", "top"}:
        tbls.append({
            "title": _loc(lang, "المعاملات والتكاليف", "Transactions et coûts", "Transactions & Costs"),
            "columns": [_loc(lang, "التاريخ", "Date", "Date"), _loc(lang, "الفئة", "Catégorie", "Category"), _loc(lang, "المبلغ", "Montant", "Amount"), _loc(lang, "الوصف", "Description", "Description")],
            "rows": [[d, c, f"{_fmt(a, 0)} DA", desc] for d, c, a, desc in cur["tx_rows"][:20]],
        })
    return _pack(
        reply=reply, domain="finance", operation=op, lang=lang, win=win,
        card={"badge": badge, "title": title, "subtitle": p_lbl, "summary": reply, "fields": fields},
        chart=chart, tables=tbls,
        quick_actions=[
            {"label": _loc(lang, "قارن مع الشهر الماضي", "Comparer au mois dernier", "Compare with last month"), "kind": "ask", "target": _loc(lang, "قارن التكاليف والأرباح مع الشهر الماضي", "Comparer les coûts avec le mois dernier", "Compare costs with last month"), "primary": True},
            {"label": _loc(lang, "فتح التكاليف", "Ouvrir Coûts", "Open Costs"), "kind": "nav", "target": "#/costs"},
        ],
        slots=slots,
    )
