"""Ration, nutrient and feed-mix rendering helpers."""
from __future__ import annotations

from typing import Any, Callable

from ._common import (
    L,
    _esc,
    _fmt_num,
    _html_table,
    _lbl,
)
from ._labels import (
    _feed_label,
    _nutrient_label,
)

def _ration_feeds(db: Any, lang: str) -> list[dict[str, Any]]:
    """Load feeds exactly like the Ration screen, including fodder stock levels."""
    try:
        db.sync_fodder_feeds_to_ration()
    except Exception:
        pass
    try:
        db.ensure_default_cow_groups()
    except Exception:
        pass
    fodder_by_idx = {
        int(row["idx"]): dict(row)
        for row in db.con.execute("SELECT * FROM fodder_feeds ORDER BY idx")
    }
    feeds = db.rows("feeds", "id")
    for feed in feeds:
        fidx = feed.get("fodder_idx")
        fodder = fodder_by_idx.get(int(fidx)) if fidx is not None else None
        if fodder is not None:
            stock_units = float(fodder.get("stock_units") or 0.0)
            kg_per_unit = float(fodder.get("kg_per_unit") or 1.0)
            feed["stock_units"] = stock_units
            feed["unit"] = fodder.get("unit") or ""
            feed["kg_per_unit"] = kg_per_unit
            feed["stock_kg"] = round(stock_units * kg_per_unit, 1)
            feed["in_stock"] = stock_units > 0
            feed["for_cows"] = int(fidx) not in (16, 22)
        else:
            feed["in_stock"] = float(feed.get("qty") or 0.0) > 0
            feed["for_cows"] = True
        feed["display_name"] = _feed_label(feed, lang)
    return feeds


def _nutrition_report(
    db: Any,
    group: dict[str, Any],
    lang: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    """Run the same ration optimizer used by the Ration page."""
    feeds = _ration_feeds(db, lang)
    cfg = dict(db.settings())
    # The optimizer localizes its internal feed names for ar/fr; the assistant
    # templates are localized separately from the user's message language.
    cfg["language"] = "ar" if lang == "ar" else "fr"
    try:
        from services import nutrition as nutrition_service
        result = nutrition_service.ration_report(
            feeds, group, cfg, reference=db.inra_requirements()
        )
    except Exception as error:                       # noqa: BLE001 - optional scipy engine
        try:
            result = L.optimize_ration(feeds, cfg, group)
        except Exception:                            # noqa: BLE001
            result = {
                "status": "infeasible",
                "message": str(error),
                "per_feed": [],
                "totals": {},
                "supply_vs_need": {},
                "limiting": None,
                "milk_target": float(group.get("milk_target") or 0),
                "milk_achieved": 0.0,
                "cost": 0.0,
                "cost_per_litre": None,
                "total_ms": 0.0,
            }
    feed_by_id = {feed.get("id"): feed for feed in feeds}
    for item in result.get("per_feed") or []:
        feed = feed_by_id.get(item.get("id"))
        if feed is not None:
            item["name"] = _feed_label(feed, lang)
    return result, feeds, cfg


def _mix_lines(per_feed: list[dict[str, Any]], lang: str) -> str:
    dm_label = _lbl("kg DM", "kg MS", "كغ م.ج", lang)
    lines = []
    for item in per_feed:
        kg_ms = float(item.get("kg_ms", item.get("kg_dm", 0)) or 0)
        kg_brut = float(item.get("kg_brut", item.get("kg_as_fed", 0)) or 0)
        pct = float(item.get("%_ms", item.get("pct_ms", 0)) or 0)
        lines.append(
            f"• {item.get('name') or '—'}: {_fmt_num(kg_brut, 2)} kg "
            f"({_fmt_num(kg_ms, 2)} {dm_label}, {_fmt_num(pct, 0)}%)"
        )
    return "\n".join(lines) if lines else _lbl("No feed selected.", "Aucun aliment retenu.", "لم يتم اختيار أي علف.", lang)


def _mix_reason(result: dict[str, Any], group: dict[str, Any], lang: str) -> str:
    conflicts = result.get("phase_conflicts") or []
    if conflicts:
        # Les règles de phase (Paramètres → Règles de ration par phase) ne sont pas
        # respectées : on détaille chaque écart, la meilleure valeur atteignable et
        # l'ajustement proposé n'est appliqué qu'après confirmation (plan §5).
        details = []
        for conflict in conflicts:
            req = conflict.get("required") or {}
            lo, hi = req.get("min"), req.get("max")
            if lo is not None and hi is not None:
                target = f"{_fmt_num(lo, 1)}–{_fmt_num(hi, 1)}"
            elif lo is not None:
                target = f"≥ {_fmt_num(lo, 1)}"
            else:
                target = f"≤ {_fmt_num(hi, 1)}"
            unit = str(conflict.get("unit") or "")
            details.append(
                f"{conflict.get('label') or conflict.get('key')} : "
                f"{_lbl('target', 'cible', 'الهدف', lang)} {target}{unit}, "
                f"{_lbl('best achievable', 'meilleure valeur', 'أفضل قيمة', lang)} "
                f"{_fmt_num(conflict.get('achieved'), 1)}{unit}"
            )
        return _lbl(
            "Phase rules not met: " + "; ".join(details) + ". "
            "The mix below satisfies the base constraints; the proposed adjustment is "
            "applied only after your confirmation.",
            "Règles de phase non respectées : " + "; ".join(details) + ". "
            "Le mélange ci-dessous satisfait les contraintes de base ; la proposition "
            "d’ajustement n’est appliquée qu’après votre confirmation.",
            "لم تُحترم قواعد المرحلة: " + "; ".join(details) + ". "
            "المخلوط أدناه يحقق القيود الأساسية، ولا يُطبَّق الضبط المقترح إلا بعد "
            "تأكيدك.",
            lang,
        )
    achieved = float(result.get("milk_achieved") or 0)
    target = float(result.get("milk_target") or group.get("milk_target") or 0)
    limiting = _nutrient_label(result.get("limiting"), lang) if result.get("limiting") else "—"
    if achieved and target and achieved < target - 0.05:
        return _lbl(
            f"Current stock can only support {_fmt_num(achieved, 1)} L/cow/day "
            f"(target {_fmt_num(target, 1)} L). Limiting nutrient: {limiting}.",
            f"Le stock actuel ne permet que {_fmt_num(achieved, 1)} L/vache/j "
            f"(objectif {_fmt_num(target, 1)} L). Nutriment limitant : {limiting}.",
            f"المخزون الحالي يكفي لـ {_fmt_num(achieved, 1)} ل/بقرة/يوم فقط "
            f"(الهدف {_fmt_num(target, 1)} ل). العنصر المحدد: {limiting}.",
            lang,
        )
    return _lbl(
        "At least two feeds with stock > 0 are required to optimize the mix. "
        "Add feeds in Fodder Stock first.",
        "Au moins deux aliments avec un stock > 0 sont nécessaires pour optimiser la ration. "
        "Ajoutez d’abord des aliments dans Stock fourrages.",
        "يلزم توفّر علفين على الأقل بمخزون أكبر من صفر لتحسين الخلطة. "
        "أضف أعلافًا في مخزون الأعلاف أولًا.",
        lang,
    )


def _mix_print_doc(
    group: dict[str, Any],
    result: dict[str, Any],
    per_feed: list[dict[str, Any]],
    lang: str,
) -> dict[str, Any]:
    group_name = str(group.get("name") or "—")
    title = _lbl(
        f"Optimal feed mix — {group_name}",
        f"Ration optimale — {group_name}",
        f"الخلطة المثلى — {group_name}",
        lang,
    )
    subtitle = _lbl(
        f"Target {_fmt_num(result.get('milk_target'), 1)} L/cow/day · "
        f"Cost {_fmt_num(result.get('cost'), 1)} DA/cow/day",
        f"Objectif {_fmt_num(result.get('milk_target'), 1)} L/vache/j · "
        f"Coût {_fmt_num(result.get('cost'), 1)} DA/vache/j",
        f"الهدف {_fmt_num(result.get('milk_target'), 1)} ل/بقرة/يوم · "
        f"التكلفة {_fmt_num(result.get('cost'), 1)} دج/بقرة/يوم",
        lang,
    )
    summary_rows = [
        [_lbl("Group", "Groupe", "المجموعة", lang), group_name],
        [_lbl("Target milk", "Lait objectif", "الحليب المستهدف", lang), f"{_fmt_num(result.get('milk_target'), 1)} L"],
        [_lbl("Total dry matter", "Matière sèche totale", "إجمالي المادة الجافة", lang), f"{_fmt_num(result.get('total_ms'), 2)} kg"],
        [_lbl("Cost per cow/day", "Coût par vache/jour", "التكلفة لكل بقرة/يوم", lang), f"{_fmt_num(result.get('cost'), 2)} DA"],
        [_lbl("Cost per litre", "Coût par litre", "التكلفة لكل لتر", lang), f"{_fmt_num(result.get('cost_per_litre'), 3)} DA/L"],
        [_lbl("Limiting nutrient", "Nutriment limitant", "العنصر المحدد", lang), _nutrient_label(result.get("limiting"), lang)],
    ]
    feed_rows = [
        [
            item.get("name") or "—",
            _fmt_num(item.get("kg_brut", item.get("kg_as_fed")), 2),
            _fmt_num(item.get("kg_ms", item.get("kg_dm")), 2),
            f"{_fmt_num(item.get('%_ms', item.get('pct_ms')), 0)}%",
            _fmt_num(item.get("cost"), 2),
        ]
        for item in per_feed
    ]
    coverage_rows = []
    for nutrient, values in (result.get("supply_vs_need") or {}).items():
        coverage_rows.append([
            _nutrient_label(nutrient, lang),
            _fmt_num(values.get("supply"), 1),
            _fmt_num(values.get("needed"), 1),
            f"{_fmt_num(values.get('coverage_pct'), 0)}%",
            _lbl("OK", "OK", "مغطى", lang) if values.get("ok") else _lbl("Below", "Insuffisant", "ناقص", lang),
        ])
    body = (
        "<h3>" + _esc(_lbl("Summary", "Synthèse", "الملخص", lang)) + "</h3>"
        + _html_table([_lbl("Item", "Élément", "العنصر", lang), _lbl("Value", "Valeur", "القيمة", lang)], summary_rows, "—")
        + "<h3>" + _esc(_lbl("Feed mix", "Mélange d’aliments", "الخلطة العلفية", lang)) + "</h3>"
        + _html_table(
            [
                _lbl("Feed", "Aliment", "العلف", lang),
                _lbl("kg as fed", "kg brut", "كغ طازج", lang),
                _lbl("kg DM", "kg MS", "كغ م.ج", lang),
                "% MS",
                _lbl("Cost", "Coût", "التكلفة", lang),
            ],
            feed_rows,
            _lbl("No feed selected.", "Aucun aliment retenu.", "لم يتم اختيار أي علف.", lang),
        )
        + "<h3>" + _esc(_lbl("Nutrient coverage", "Couverture des besoins", "تغطية الاحتياجات", lang)) + "</h3>"
        + _html_table(
            [
                _lbl("Nutrient", "Nutriment", "العنصر", lang),
                _lbl("Supply", "Apport", "المتاح", lang),
                _lbl("Needed", "Besoin", "الاحتياج", lang),
                _lbl("Coverage", "Couverture", "التغطية", lang),
                _lbl("Status", "Statut", "الحالة", lang),
            ],
            coverage_rows,
            "—",
        )
    )
    chart = None
    if per_feed:
        chart = {
            "kind": "bars",
            "title": title,
            "subtitle": subtitle,
            "unit": "kg",
            "items": [
                {"label": str(item.get("name") or "—")[:18], "values": [round(float(item.get("kg_brut", item.get("kg_as_fed", 0)) or 0), 2)]}
                for item in per_feed[:10]
            ],
        }
        body = body.replace("<h3>", "{CHART_SVG}<h3>", 1)
    return {"title": title, "subtitle": subtitle, "body_html": body, "chart": chart, "landscape": False}
