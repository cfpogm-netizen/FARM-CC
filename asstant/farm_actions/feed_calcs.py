"""Feed mix, group needs and feed stock calculators."""
from __future__ import annotations

from typing import Any, Callable

from ._common import (
    L,
    _detect_lang,
    _fmt_num,
    _html_table,
    _lbl,
    _render,
    _resolve_today,
)
from ._labels import (
    _EN_UNITS,
    _feed_label,
    _nutrient_label,
)
from ._groups import (
    _group_names,
    _group_request_label,
    _resolve_group,
)
from ._nutrition import (
    _mix_lines,
    _mix_print_doc,
    _mix_reason,
    _nutrition_report,
    _ration_feeds,
)

def calc_best_feed_mix(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Optimize the cheapest balanced ration for a group using the app LP engine."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_group", lang, {}), {"status": "no_db"}
    group, groups = _resolve_group(db, entities, context, lang)
    if group is None:
        if groups:
            requested = _group_request_label(entities, context)
            data = {
                "status": "group_not_found",
                "group_id": requested,
                "groups": [g.get("name") for g in groups],
            }
            return _render(
                intent_meta, "group_not_found", lang,
                {"group_id": requested or "—", "groups": _group_names(groups)},
            ), data
        return _render(intent_meta, "no_group", lang, {}), {"status": "no_group", "groups": []}

    result, feeds, cfg = _nutrition_report(db, group, lang)
    per_feed = []
    for item in result.get("per_feed") or []:
        kg_ms = float(item.get("kg_ms", item.get("kg_dm", 0)) or 0)
        if kg_ms <= 0.0001:
            continue
        per_feed.append({
            **item,
            "kg_ms": kg_ms,
            "kg_brut": float(item.get("kg_brut", item.get("kg_as_fed", 0)) or 0),
            "pct_ms": float(item.get("%_ms", item.get("pct_ms", 0)) or 0),
        })
    per_feed.sort(key=lambda item: item.get("kg_ms", 0), reverse=True)
    status = str(result.get("status") or "infeasible")
    mix_lines = _mix_lines(per_feed, lang)
    group_name = str(group.get("name") or "—")
    milk_target = float(result.get("milk_target") or group.get("milk_target") or 0)
    supply_map = result.get("supply_vs_need") or {}
    has_unmet = any(not values.get("ok") for values in supply_map.values())
    limiting_code = result.get("limiting") if has_unmet else None
    limiting = (_nutrient_label(limiting_code, lang) if limiting_code
                else _lbl("none", "aucun", "لا يوجد", lang))
    data: dict[str, Any] = {
        "group": group_name,
        "group_id": group.get("id"),
        "status": status,
        "milk_target": round(milk_target, 2),
        "milk_achieved": round(float(result.get("milk_achieved") or 0), 2),
        "total_ms": round(float(result.get("total_ms") or 0), 2),
        "cost": round(float(result.get("cost") or 0), 2),
        "cost_per_litre": (round(float(result.get("cost_per_litre")), 3)
                           if result.get("cost_per_litre") is not None else None),
        "limiting": limiting_code,
        "limiting_label": limiting,
        "per_feed": per_feed,
        "totals": result.get("totals") or {},
        "supply_vs_need": result.get("supply_vs_need") or {},
        "print_doc": _mix_print_doc(group, result, per_feed, lang),
        "quick_actions": [
            {"label": _lbl("Print mix", "Imprimer la ration", "طباعة الخلطة", lang), "kind": "print", "primary": True},
            {"label": _lbl("Open Ration", "Ouvrir Rationnement", "فتح الحصص", lang), "kind": "nav", "target": "#/ration"},
        ],
    }
    if result.get("phase_conflicts"):
        data["phase_conflicts"] = result["phase_conflicts"]
        data["phase_proposal"] = result.get("phase_proposal")
    if result.get("phase_targets"):
        data["phase_targets"] = result["phase_targets"]
    if per_feed:
        data["chart"] = {
            "kind": "bars",
            "title": _lbl(f"Feed mix — {group_name}", f"Ration — {group_name}", f"الخلطة — {group_name}", lang),
            "subtitle": _lbl(f"Target {milk_target:.1f} L/cow/day", f"Objectif {milk_target:.1f} L/vache/j", f"الهدف {milk_target:.1f} ل/بقرة/يوم", lang),
            "unit": "kg",
            "items": [
                {"label": str(item.get("name") or "—")[:18], "values": [round(float(item.get("kg_brut") or 0), 2)]}
                for item in per_feed[:10]
            ],
        }
    if status != "optimal":
        reason = _mix_reason(result, group, lang)
        data["reason"] = reason
        return _render(
            intent_meta, "infeasible", lang,
            {"group": group_name, "reason": reason, "mix_lines": mix_lines},
        ), data
    status_note = _lbl(
        "All nutrient needs are covered.",
        "Tous les besoins nutritionnels sont couverts.",
        "جميع الاحتياجات الغذائية مغطاة.",
        lang,
    )
    return _render(
        intent_meta, "ok", lang,
        {
            "group": group_name,
            "milk_target": _fmt_num(milk_target, 1),
            "mix_lines": mix_lines,
            "total_ms": _fmt_num(data["total_ms"], 2),
            "cost": _fmt_num(data["cost"], 2),
            "cost_per_litre": _fmt_num(data["cost_per_litre"], 3),
            "limiting": limiting,
            "status_note": status_note,
        },
    ), data


def calc_group_needs(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate a group's nutrient requirements and compare them with the current ration."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_group", lang, {}), {"status": "no_db"}
    group, groups = _resolve_group(db, entities, context, lang)
    if group is None:
        if groups:
            requested = _group_request_label(entities, context)
            data = {"status": "group_not_found", "group_id": requested,
                    "groups": [g.get("name") for g in groups]}
            return _render(intent_meta, "group_not_found", lang,
                           {"group_id": requested or "—", "groups": _group_names(groups)}), data
        return _render(intent_meta, "no_group", lang, {}), {"status": "no_group", "groups": []}

    cfg = dict(db.settings())
    feeds = _ration_feeds(db, lang)
    needs = L.group_nutrient_needs(cfg, group)
    summary = L.ration_totals(feeds, cfg, group)
    totals = summary.get("totals") or {}
    nutrients = ["ufl", "pdin", "pdie", "p", "ca"]
    needs_lines = [
        f"• {_nutrient_label(n, lang)}: {_fmt_num(needs.get(n), 1)}"
        for n in nutrients
    ]
    coverage_lines = []
    coverage = {}
    for nutrient in nutrients:
        needed = float(needs.get(nutrient) or 0)
        supply = float(totals.get(nutrient) or 0)
        pct = (supply / needed * 100.0) if needed > 0 else 100.0
        coverage[nutrient] = round(pct, 1)
        coverage_lines.append(
            f"• {_nutrient_label(nutrient, lang)}: {_fmt_num(supply, 1)} / "
            f"{_fmt_num(needed, 1)} ({_fmt_num(pct, 0)}%)"
        )
    milk_limit = summary.get("milk_limit") or summary.get("group_milk_limit")
    if milk_limit is not None:
        milk_limit = max(0.0, float(milk_limit))
    limiting = summary.get("limiting") or summary.get("group_limiting")
    ration_note = ""
    if float(summary.get("ms") or 0) <= 0:
        milk_limit = 0.0
        limiting = None
        ration_note = _lbl(
            "No ration is currently applied. Ask for the best feed mix to calculate one.",
            "Aucune ration n’est actuellement appliquée. Demandez la meilleure ration pour en calculer une.",
            "لا توجد حصة غذائية مطبقة حاليًا. اطلب أفضل خلطة لحساب حصة.",
            lang,
        )
    data = {
        "status": "ok",
        "group": group.get("name"),
        "group_id": group.get("id"),
        "weight": round(float(group.get("weight") or 0), 1),
        "milk_target": round(float(group.get("milk_target") or 0), 1),
        "needs": {k: round(float(v or 0), 2) for k, v in needs.items()},
        "totals": {k: round(float(totals.get(k) or 0), 2) for k in nutrients},
        "coverage": coverage,
        "milk_limit": round(float(milk_limit), 2) if milk_limit is not None else None,
        "limiting": limiting,
        "ration_note": ration_note,
        "quick_actions": [
            {"label": _lbl("Open Ration", "Ouvrir Rationnement", "فتح الحصص", lang), "kind": "nav", "target": "#/ration"},
        ],
    }
    return _render(
        intent_meta, "ok", lang,
        {
            "group": str(group.get("name") or "—"),
            "weight": _fmt_num(group.get("weight"), 0),
            "milk_target": _fmt_num(group.get("milk_target"), 1),
            "needs_lines": "\n".join(needs_lines),
            "coverage_lines": "\n".join(coverage_lines),
            "milk_limit": _fmt_num(milk_limit, 2),
            "limiting": _nutrient_label(limiting, lang) if limiting else "—",
            "ration_note": ration_note,
        },
    ), data


def calc_feed_stock(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Forecast feed-stock consumption, runout dates and purchase needs."""
    lang = _detect_lang(context)
    db = context.get("db")
    if db is None:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    try:
        state = db.fodder_get_state()
        if entities.get("days"):
            state = dict(state)
            state["settings"] = dict(state.get("settings") or {})
            state["settings"]["horizon_days"] = max(1, min(int(entities["days"]), 3650))
        from services import fodder_engine
        result = fodder_engine.compute_all(state, lang=lang)
    except Exception as error:                       # noqa: BLE001
        return _render(intent_meta, "no_data", lang, {}), {"status": "error", "message": str(error)}

    kpis = result.get("kpis") or {}
    feed_eval = [
        item for item in (result.get("feed_eval") or [])
        if float(item.get("need_kg") or 0) > 0
    ]
    if lang == "en":
        for item in feed_eval:
            item["name"] = _feed_label(item, "en")
            item["unit"] = _EN_UNITS.get(str(item.get("unit") or "").strip(), item.get("unit") or "")
    if not feed_eval:
        return _render(intent_meta, "no_data", lang, {}), {"status": "no_data"}
    at_risk = [item for item in feed_eval if item.get("runout_day") is not None]
    at_risk.sort(key=lambda item: (item.get("runout_day") if item.get("runout_day") is not None else 999999, item.get("name") or ""))
    stock_lines = []
    for item in at_risk[:8]:
        stock_lines.append(
            f"• {item.get('name') or '—'}: "
            f"{_lbl('stock', 'stock', 'المخزون', lang)} {_fmt_num(item.get('stock_units'), 1)} {item.get('unit') or ''}, "
            f"{_lbl('need', 'besoin', 'الاحتياج', lang)} {_fmt_num(item.get('need_units'), 1)} {item.get('unit') or ''}, "
            f"{_lbl('runout', 'épuisement', 'النفاد', lang)} {item.get('runout_iso') or '—'}, "
            f"{_lbl('buy', 'acheter', 'شراء', lang)} {_fmt_num(item.get('to_buy_units'), 0)} {item.get('unit') or ''} "
            f"({_fmt_num(item.get('buy_cost'), 0)} DA)"
        )
    horizon = int(kpis.get("horizon_days") or 30)
    start = kpis.get("ref_date") or _resolve_today(context).isoformat()
    end = kpis.get("end_date") or "—"
    buy_cost = float(kpis.get("buy_cost") or 0)
    deficit_count = int(kpis.get("deficit_count") or len(at_risk))
    rows = [
        [
            item.get("name") or "—",
            _fmt_num(item.get("stock_units"), 1),
            item.get("unit") or "",
            _fmt_num(item.get("need_units"), 1),
            item.get("runout_iso") or "—",
            _fmt_num(item.get("to_buy_units"), 0),
            _fmt_num(item.get("buy_cost"), 0),
        ]
        for item in (at_risk or feed_eval[:15])
    ]
    title = _lbl("Feed stock forecast", "Prévision du stock d’aliments", "توقع مخزون الأعلاف", lang)
    print_doc = {
        "title": title,
        "subtitle": f"{start} → {end}",
        "body_html": _html_table(
            [
                _lbl("Feed", "Aliment", "العلف", lang),
                _lbl("Stock", "Stock", "المخزون", lang),
                _lbl("Unit", "Unité", "الوحدة", lang),
                _lbl("Need", "Besoin", "الاحتياج", lang),
                _lbl("Runout", "Épuisement", "النفاد", lang),
                _lbl("To buy", "À acheter", "الشراء", lang),
                _lbl("Cost (DA)", "Coût (DA)", "التكلفة (دج)", lang),
            ],
            rows,
            "—",
        ),
        "landscape": False,
    }
    data = {
        "status": "ok",
        "horizon_days": horizon,
        "start_date": start,
        "end_date": end,
        "buy_cost": round(buy_cost, 2),
        "deficit_count": deficit_count,
        "feeds": feed_eval,
        "print_doc": print_doc,
        "quick_actions": [
            {"label": _lbl("Print forecast", "Imprimer la prévision", "طباعة التوقع", lang), "kind": "print", "primary": True},
            {"label": _lbl("Open Fodder Stock", "Ouvrir Stock fourrages", "فتح مخزون الأعلاف", lang), "kind": "nav", "target": "#/fodder"},
        ],
    }
    if stock_lines:
        return _render(
            intent_meta, "ok", lang,
            {
                "horizon": horizon,
                "start": start,
                "end": end,
                "stock_lines": "\n".join(stock_lines),
                "buy_cost": _fmt_num(buy_cost, 0),
                "deficit_count": deficit_count,
            },
        ), data
    return _render(
        intent_meta, "all_ok", lang,
        {"horizon": horizon, "start": start, "end": end, "buy_cost": _fmt_num(buy_cost, 0)},
    ), data
