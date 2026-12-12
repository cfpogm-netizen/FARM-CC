"""Adaptateur mobile pour l'assistant hors ligne :
supprime toute navigation bureau (#/...) et produit des cartes, graphiques,
tableaux CSS et rapports autonomes imprimables hors ligne pour le téléphone.
"""
from __future__ import annotations

import html as _html
from datetime import date, datetime, timedelta, timezone
from statistics import mean
from typing import Any

from backend.core import logic as L

_NAV_TO_REPORT: dict[str, str] = {
    "#/milk": "milk",
    "#/alerts": "alerts",
    "#/repro": "repro",
    "#/ration": "ration",
    "#/fodder": "fodder",
    "#/growth": "growth",
    "#/costs": "costs",
    "#/finance": "finance",
    "#/health": "health",
    "#/herd": "herd",
    "#/settings": "settings",
    "#/reports": "reports",
    "#/dashboard": "overview",
}


def _lbl(en: str, fr: str, ar: str, lang: str) -> str:
    if lang == "ar":
        return ar
    if lang == "fr":
        return fr
    return en


def _esc(val: Any) -> str:
    return _html.escape(str("" if val is None else val), quote=True)


def _fmt(val: Any, digits: int = 1) -> str:
    if val is None or val == "":
        return "—"
    try:
        return f"{float(val):.{digits}f}"
    except (TypeError, ValueError):
        return str(val)


def _make_table(
    title: str,
    columns: list[str],
    rows: list[list[Any]],
    empty_text: str = "—",
) -> dict[str, Any]:
    ths = "".join(f"<th>{_esc(col)}</th>" for col in columns)
    if rows:
        trs = "".join(
            "<tr>"
            + "".join(f"<td>{_esc('—' if cell is None else cell)}</td>" for cell in row)
            + "</tr>"
            for row in rows
        )
    else:
        trs = f'<tr><td colspan="{max(1, len(columns))}">{_esc(empty_text)}</td></tr>'
    table_html = f'<div class="table-wrap"><table class="t"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>'
    return {
        "title": title,
        "columns": [str(c) for c in columns],
        "rows": [[("—" if c is None else c) for c in r] for r in rows],
        "html": table_html,
    }


def _safe_rows(db: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if db is None:
        return []
    try:
        return [dict(r) for r in db.con.execute(sql, params).fetchall()]
    except Exception:
        return []


def _species_active_withdrawals(db: Any, today: date) -> list[dict[str, Any]]:
    day_iso = today.isoformat()
    rows = _safe_rows(
        db,
        """SELECT h.*, sa.tag_or_batch, sa.name AS animal_name,
                  at.name_fr AS species_name_fr, at.name_ar AS species_name_ar, at.name AS species_name_en
           FROM species_health_logs h
           LEFT JOIN species_animals sa ON sa.id = h.animal_ref_id
           LEFT JOIN animal_types at ON at.code = h.animal_type_code
           WHERE h.withdrawal_until IS NOT NULL AND TRIM(h.withdrawal_until) != ''
             AND h.event_date <= ? AND ? <= h.withdrawal_until
           ORDER BY h.withdrawal_until ASC, h.id DESC""",
        (day_iso, day_iso),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        num = str(r.get("tag_or_batch") or r.get("animal_name") or r.get("title") or r.get("animal_type_code") or "")
        out.append({
            **r,
            "animal_type": r.get("animal_type_code") or "species_animal",
            "animal_id": r.get("animal_ref_id"),
            "animal_number": num,
            "details": r.get("treatment") or r.get("title") or r.get("notes") or "",
        })
    return out


def _parse_nav_target(target: str) -> tuple[str, dict[str, Any]]:
    t = str(target or "").strip()
    if t.startswith("#/animal/cow/"):
        raw_id = t.split("#/animal/cow/", 1)[1].strip()
        try:
            return "cow", {"id": int(raw_id)}
        except ValueError:
            return "cow", {"number": raw_id}
    if t.startswith("#/animal/"):
        parts = t.split("/")
        if len(parts) >= 4:
            return "herd", {"kind": parts[2], "id": parts[3]}
    if t.startswith("#/species/"):
        sp = t.split("#/species/", 1)[1].strip().split("/")[0]
        return "herd", {"species": sp}
    if t in {"#/warehouse", "#/crops"}:
        return "overview", {}
    if t in _NAV_TO_REPORT:
        return _NAV_TO_REPORT[t], {}
    return "overview", {}


def _report_label(report_type: str, lang: str) -> str:
    labels = {
        "milk": ("View Full Milk Report", "Voir le rapport lait complet", "عرض تقرير الحليب الكامل"),
        "alerts": ("View All Alerts", "Voir toutes les alertes", "عرض كل التنبيهات"),
        "repro": ("View Reproduction Report", "Voir le rapport reproduction", "عرض تقرير التكاثر"),
        "ration": ("View Ration Mix Report", "Voir le détail de la ration", "عرض تفاصيل العليقة"),
        "fodder": ("View Fodder Stock Report", "Voir le stock fourrages", "عرض مخزون الأعلاف"),
        "growth": ("View Growth Report", "Voir le rapport croissance", "عرض تقرير النمو"),
        "costs": ("View Costs Report", "Voir le rapport coûts", "عرض تقرير التكاليف"),
        "finance": ("View Finance Report", "Voir le rapport finances", "عرض التقرير المالي"),
        "health": ("View Health Report", "Voir le rapport santé", "عرض التقرير الصحي"),
        "herd": ("View Herd Report", "Voir l'effectif complet", "عرض تفاصيل القطيع"),
        "cow": ("View Cow File Report", "Voir la fiche complète", "عرض بطاقة البقرة الكاملة"),
        "settings": ("View Active Settings", "Voir les paramètres actifs", "عرض الإعدادات الحالية"),
        "reports": ("View Full Farm Report", "Voir le rapport complet", "عرض التقرير الكامل"),
        "overview": ("View Full Farm Report", "Voir la synthèse complète", "عرض الملخص الكامل"),
    }
    en, fr, ar = labels.get(report_type, labels["overview"])
    return _lbl(en, fr, ar, lang)


def _rewrite_quick_actions(
    actions: list[dict[str, Any]],
    lang: str,
) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    out: list[dict[str, Any]] = []
    first_report_ref: dict[str, Any] | None = None
    seen_keys: set[tuple[str, str]] = set()

    for act in actions or []:
        if not isinstance(act, dict):
            continue
        kind = str(act.get("kind") or "ask").strip().lower()
        target = act.get("target")
        label = str(act.get("label") or "").strip()
        primary = bool(act.get("primary"))

        if kind == "nav":
            rtype, params = _parse_nav_target(str(target or ""))
            ref = {
                "report_type": rtype,
                "params": params,
                "label": _report_label(rtype, lang),
            }
            if first_report_ref is None:
                first_report_ref = ref
            key = ("report", f"{rtype}:{sorted(params.items())}")
            if key not in seen_keys:
                seen_keys.add(key)
                out.append({
                    "label": ref["label"],
                    "kind": "report",
                    "target": rtype,
                    "params": params,
                    "primary": primary,
                })
        elif kind == "qr":
            q_label = _lbl("Search Cow by Number", "Chercher une vache par n°", "بحث عن بقرة بالرقم", lang)
            q_prompt = _lbl("Cow status report", "État d'une vache", "تقرير حالة بقرة", lang)
            key = ("ask", q_prompt)
            if key not in seen_keys:
                seen_keys.add(key)
                out.append({"label": q_label, "kind": "ask", "target": q_prompt, "primary": False})
        elif kind in {"ask", "print", "report", "save_health_note"}:
            key = (kind, str(target or label))
            if key not in seen_keys:
                seen_keys.add(key)
                out.append({
                    "label": label,
                    "kind": kind,
                    "target": target,
                    "params": act.get("params") or {},
                    "primary": primary,
                })

    return out, first_report_ref


def _card_from_kv(
    badge: str,
    title: str,
    subtitle: str,
    summary: str,
    fields: list[tuple[str, Any]],
    steps: list[str] | None = None,
    footer: str = "",
) -> dict[str, Any]:
    return {
        "badge": badge,
        "title": title,
        "subtitle": subtitle,
        "summary": summary,
        "fields": [{"label": str(k), "value": str("—" if v is None else v)} for k, v in fields],
        "steps": [str(s) for s in (steps or []) if str(s).strip()],
        "footer": footer,
    }


def _build_default_print_doc(
    title: str,
    subtitle: str,
    tables: list[dict[str, Any]],
    chart: dict[str, Any] | None = None,
    summary_text: str = "",
) -> dict[str, Any]:
    parts: list[str] = []
    if summary_text:
        parts.append(f"<p>{_esc(summary_text)}</p>")
    if chart:
        parts.append("{CHART_SVG}")
    for tbl in tables:
        if tbl.get("title"):
            parts.append(f"<h3>{_esc(tbl['title'])}</h3>")
        parts.append(str(tbl.get("html") or ""))
    return {
        "title": title,
        "subtitle": subtitle,
        "body_html": "".join(parts) or "<p>—</p>",
        "chart": chart,
        "landscape": False,
    }


def adapt_assistant_response(
    response: dict[str, Any],
    *,
    action_id: str,
    context: dict[str, Any],
    lang: str,
) -> dict[str, Any]:
    """Enrichit et normalise la réponse pour un client mobile (sans navigation bureau)."""
    if str(context.get("client_type") or "desktop").lower() != "mobile":
        return response

    res = dict(response or {})
    data = dict(res.get("data") or {})
    reply = str(res.get("reply") or "")
    today = context.get("today")
    if not isinstance(today, date):
        today = date.today()
    db = context.get("db")

    # 1. Supprimer toute redirection desktop directe
    data.pop("navigate", None)
    data["client_type"] = "mobile"

    # 2. Transformer quick_actions (nav/qr -> report/ask)
    raw_qacts = list(data.get("quick_actions") or [])
    new_qacts, inferred_ref = _rewrite_quick_actions(raw_qacts, lang)

    # 3. Enrichissements autonomes selon l'action
    tables: list[dict[str, Any]] = list(data.get("tables") or [])
    report_ref = data.get("report_ref") or inferred_ref

    if action_id == "navigate_app":
        rtype = "overview"
        params: dict[str, Any] = {}
        tkey = str(data.get("target_key") or "").strip().lower()
        tmap = {
            "milk": "milk", "fodder": "fodder", "alerts": "alerts", "repro": "repro",
            "ration": "ration", "growth": "growth", "costs": "costs", "finance": "finance",
            "health": "health", "herd": "herd", "settings": "settings", "reports": "reports",
        }
        if tkey in tmap:
            rtype = tmap[tkey]
        elif inferred_ref:
            rtype = inferred_ref["report_type"]
            params = inferred_ref.get("params") or {}
        if db is not None:
            full = build_mobile_full_report(rtype, params, db=db, today=today, lang=lang)
            if full.get("card") and not data.get("card"):
                data["card"] = full["card"]
            if full.get("chart") and not data.get("chart"):
                data["chart"] = full["chart"]
            if full.get("tables") and not tables:
                tables.extend(full["tables"])
            if full.get("print_doc") and not data.get("print_doc"):
                data["print_doc"] = full["print_doc"]
            report_ref = {"report_type": rtype, "params": params, "label": _report_label(rtype, lang)}
            reply = _lbl(
                f"Here is the live {full['title']} summary directly inside your assistant:",
                f"Voici la synthèse en direct — {full['title']} :",
                f"إليك الملخص المباشر — {full['title']} :",
                lang,
            )

    elif action_id == "lookup_cow" and data.get("found"):
        cow_num = str(data.get("number") or "—")
        fields = [
            (_lbl("Tag", "N°", "الرقم", lang), cow_num),
            (_lbl("Breed", "Race", "السلالة", lang), data.get("race") or "—"),
            (_lbl("Status", "Statut", "الحالة", lang), data.get("phase_label") or data.get("phase") or "—"),
            (_lbl("Lactation", "Lactation", "الموسم", lang), data.get("lactation_no")),
            (_lbl("DIM", "Jours en lait", "أيام الحلب", lang), data.get("days_since_calving")),
            (_lbl("Alerts", "Alertes", "التنبيهات", lang), data.get("alerts_text") or "—"),
        ]
        data.setdefault("card", _card_from_kv(
            _lbl("Cow Profile", "Fiche vache", "بطاقة بقرة", lang),
            f"{_lbl('Cow', 'Vache', 'بقرة', lang)} {cow_num}",
            today.isoformat(),
            reply,
            fields,
        ))
        tbl = _make_table(
            f"{_lbl('Cow', 'Vache', 'بقرة', lang)} {cow_num}",
            [_lbl("Field", "Champ", "الحقل", lang), _lbl("Value", "Valeur", "القيمة", lang)],
            [[k, v] for k, v in fields],
        )
        if not tables:
            tables.append(tbl)
        report_ref = {"report_type": "cow", "params": {"id": data.get("id"), "number": cow_num}, "label": _report_label("cow", lang)}

    elif action_id == "calc_herd_summary" and data.get("status") == "ok":
        fields = [
            (_lbl("Cows", "Vaches", "الأبقار", lang), data.get("cows")),
            (_lbl("Heifers", "Génisses", "العجلات", lang), data.get("heifers")),
            (_lbl("Calves", "Veaux", "العجول", lang), f"{data.get('calves')} (F:{data.get('female_calves')}, M:{data.get('male_calves')})"),
            (_lbl("Pregnant", "Gestantes", "الحوامل", lang), data.get("pregnant")),
            (_lbl("Dry", "Taries", "الجافات", lang), data.get("dry")),
            (_lbl("Calving alerts", "Alertes vêlage", "تنبيهات الولادة", lang), data.get("calving_alerts")),
        ]
        data.setdefault("card", _card_from_kv(
            _lbl("Herd", "Effectif", "القطيع", lang),
            _lbl("Herd Summary", "Synthèse de l'effectif", "ملخص القطيع", lang),
            str(data.get("date") or today.isoformat()),
            reply,
            fields,
        ))
        if not tables:
            tables.append(_make_table(
                _lbl("Herd Composition", "Composition du troupeau", "تكوين القطيع", lang),
                [_lbl("Category", "Catégorie", "الفئة", lang), _lbl("Count", "Effectif", "العدد", lang)],
                [[k, v] for k, v in fields],
            ))
        report_ref = report_ref or {"report_type": "herd", "params": {}, "label": _report_label("herd", lang)}

    elif action_id == "calc_milk_average" and data.get("records_count", 0) > 0:
        if data.get("scope") == "cow":
            fields = [
                (_lbl("Cow", "Vache", "البقرة", lang), data.get("cow_id")),
                (_lbl("Period (days)", "Période (j)", "الفترة (أيام)", lang), data.get("days")),
                (_lbl("Average (L/d)", "Moyenne (L/j)", "المتوسط (ل/يوم)", lang), data.get("avg_liters")),
                (_lbl("Min / Max (L)", "Min / Max (L)", "الأدنى / الأعلى (ل)", lang), f"{data.get('min_liters')} / {data.get('max_liters')}"),
            ]
        else:
            fields = [
                (_lbl("Period (days)", "Période (j)", "الفترة (أيام)", lang), data.get("days")),
                (_lbl("Records", "Relevés", "السجلات", lang), data.get("records_count")),
                (_lbl("Herd avg (L/d)", "Moy. troupeau (L/j)", "متوسط القطيع (ل/يوم)", lang), data.get("avg_total")),
                (_lbl("Per cow (L/cow/d)", "Par vache (L/v/j)", "لكل بقرة (ل/يوم)", lang), data.get("avg_per_cow")),
            ]
        data.setdefault("card", _card_from_kv(
            _lbl("Milk", "Lait", "الحليب", lang),
            _lbl("Milk Production Average", "Moyenne de production laitière", "متوسط إنتاج الحليب", lang),
            today.isoformat(),
            reply,
            fields,
        ))
        if not tables:
            tables.append(_make_table(
                _lbl("Milk KPIs", "Indicateurs lait", "مؤشرات الحليب", lang),
                [_lbl("Metric", "Indicateur", "المؤشر", lang), _lbl("Value", "Valeur", "القيمة", lang)],
                [[k, v] for k, v in fields],
            ))
        report_ref = report_ref or {"report_type": "milk", "params": {"days": data.get("days")}, "label": _report_label("milk", lang)}

    elif action_id in {"calculate_profit", "daily_profit_report"} and data.get("status") == "ok":
        fields = [
            (_lbl("Period", "Période", "الفترة", lang), f"{data.get('start_date')} → {data.get('end_date')}"),
            (_lbl("Revenue (DA)", "Recettes (DA)", "المداخيل (دج)", lang), _fmt(data.get("revenue"), 2)),
            (_lbl("Costs (DA)", "Coûts (DA)", "التكاليف (دج)", lang), _fmt(data.get("total_cost"), 2)),
            (_lbl("Net Margin (DA)", "Marge nette (DA)", "الهامش الصافي (دج)", lang), _fmt(data.get("profit"), 2)),
            (_lbl("Margin (%)", "Marge (%)", "الهامش (٪)", lang), f"{_fmt(data.get('margin_pct'), 1)}%"),
            (_lbl("Feed share (%)", "Part aliments (%)", "حصة الأعلاف (٪)", lang), f"{_fmt(data.get('feed_share_pct'), 1)}%"),
        ]
        data.setdefault("card", _card_from_kv(
            _lbl("Finance", "Finances", "المالية", lang),
            _lbl("Profitability Analysis", "Analyse de rentabilité", "تحليل الربحية", lang),
            f"{data.get('start_date')} → {data.get('end_date')}",
            str(data.get("report") or reply),
            fields,
        ))
        if not tables:
            tables.append(_make_table(
                _lbl("Profit & Costs", "Marges et coûts", "الربحية والتكاليف", lang),
                [_lbl("Item", "Poste", "البند", lang), _lbl("Value", "Valeur", "القيمة", lang)],
                [[k, v] for k, v in fields],
            ))
        report_ref = report_ref or {"report_type": "finance", "params": {"timeframe": data.get("timeframe")}, "label": _report_label("finance", lang)}

    elif action_id == "cow_health_report" and data.get("status") == "ok":
        fields = [
            (_lbl("Status", "État", "الحالة", lang), _lbl(data.get("report_status", "good"), data.get("report_status", "good"), data.get("report_status", "good"), lang)),
            (_lbl("Total Cows", "Total vaches", "إجمالي الأبقار", lang), data.get("total_cows")),
            (_lbl("Sick / Withdrawal", "Malades / Attente", "مريضة / انتظار", lang), f"{data.get('sick_count')} ({_fmt(data.get('sick_pct'), 1)}%)"),
            (_lbl("Vaccines Due", "Vaccins prévus", "تطعيمات مستحقة", lang), data.get("vaccine_due")),
        ]
        data.setdefault("card", _card_from_kv(
            _lbl("Health", "Santé", "الصحة", lang),
            _lbl("Herd Health Report", "Rapport sanitaire du troupeau", "التقرير الصحي للقطيع", lang),
            today.isoformat(),
            str(data.get("report") or reply),
            fields,
        ))
        if not tables:
            tables.append(_make_table(
                _lbl("Health Summary", "Synthèse santé", "ملخص الصحة", lang),
                [_lbl("Indicator", "Indicateur", "المؤشر", lang), _lbl("Value", "Valeur", "القيمة", lang)],
                [[k, v] for k, v in fields],
            ))
        report_ref = report_ref or {"report_type": "health", "params": {}, "label": _report_label("health", lang)}

    elif action_id == "get_farm_report":
        fields = [
            (_lbl("Herd", "Effectif", "القطيع", lang), f"{data.get('cows', 0)} / {data.get('heifers', 0)} / {data.get('calves', 0)}"),
            (_lbl("Pregnant / Dry", "Gestantes / Taries", "حامل / جافة", lang), f"{data.get('pregnant_cows', 0)} / {data.get('dry_cows', 0)}"),
            (_lbl("Withdrawals", "Attentes lait", "حليب الانتظار", lang), data.get("sick_or_withdrawal", 0)),
            (_lbl("Total Alerts", "Total alertes", "إجمالي التنبيهات", lang), data.get("total_alerts", 0)),
            (_lbl("Low-yield cows", "Faible production", "إنتاج منخفض", lang), data.get("low_yield_list", "—")),
        ]
        if data.get("species_animals_count"):
            fields.append((_lbl("Other species", "Autres espèces", "أنواع أخرى", lang), data.get("species_animals_count")))
        if data.get("crops_active_count"):
            fields.append((_lbl("Active crops", "Cultures actives", "محاصيل نشطة", lang), f"{data.get('crops_active_count')} ({data.get('crops_area_ha', 0)} ha)"))
        if data.get("warehouse_items_count"):
            fields.append((_lbl("Warehouse", "Entrepôt", "المستودع", lang), f"{data.get('warehouse_items_count')} ({data.get('warehouse_low_stock_count', 0)} low)"))
        data.setdefault("card", _card_from_kv(
            _lbl("Summary", "Synthèse", "ملخص", lang),
            _lbl("Farm Overview", "Vue d'ensemble de l'élevage", "نظرة شاملة على المزرعة", lang),
            str(data.get("today") or today.isoformat()),
            reply,
            fields,
        ))
        if not tables:
            tables.append(_make_table(
                _lbl("Farm Overview", "Synthèse ferme", "ملخص المزرعة", lang),
                [_lbl("Indicator", "Indicateur", "المؤشر", lang), _lbl("Value", "Valeur", "القيمة", lang)],
                [[k, v] for k, v in fields],
            ))
        report_ref = report_ref or {"report_type": "overview", "params": {}, "label": _report_label("overview", lang)}

    elif action_id == "get_urgent_alerts" and data.get("total", 0) > 0:
        fields = [
            (_lbl("Calving alerts", "Vêlages proches", "ولادات قريبة", lang), data.get("calving_count", 0)),
            (_lbl("Dry-off due", "À tarir", "للتجفيف", lang), data.get("dry_count", 0)),
            (_lbl("Repro checks", "IA / Diagnostic", "تلقيح / تشخيص", lang), data.get("repro_count", 0)),
            (_lbl("Withdrawals", "Délais d'attente", "مدد الانتظار", lang), data.get("withdrawals_count", 0)),
            (_lbl("Open tasks", "Tâches ouvertes", "مهام مفتوحة", lang), data.get("tasks_count", 0)),
        ]
        if data.get("low_stock_count"):
            fields.append((_lbl("Low stock", "Stock bas", "مخزون منخفض", lang), data.get("low_stock_count", 0)))
        data.setdefault("card", _card_from_kv(
            _lbl("Alerts", "Alertes", "التنبيهات", lang),
            _lbl("Urgent Herd Alerts", "Alertes urgentes", "التنبيهات العاجلة", lang),
            str(data.get("today") or today.isoformat()),
            reply,
            fields,
        ))
        report_ref = report_ref or {"report_type": "alerts", "params": {}, "label": _report_label("alerts", lang)}

    # Garantir que tout réponse avec tableau/carte/graphique dispose d'un print_doc hors ligne
    if tables:
        data["tables"] = tables
    if not data.get("print_doc") and (tables or data.get("chart") or (data.get("card") and data["card"].get("fields"))):
        card = data.get("card") or {}
        p_title = str(card.get("title") or _lbl("Farm Report", "Rapport de ferme", "تقرير المزرعة", lang))
        p_sub = str(card.get("subtitle") or today.isoformat())
        data["print_doc"] = _build_default_print_doc(
            p_title,
            p_sub,
            tables,
            chart=data.get("chart"),
            summary_text=str(card.get("summary") or reply),
        )
        if not any(a.get("kind") == "print" for a in new_qacts):
            new_qacts.append({
                "label": _lbl("Print / PDF", "Imprimer / PDF", "طباعة / PDF", lang),
                "kind": "print",
                "target": "print",
                "primary": False,
            })

    if report_ref:
        data["report_ref"] = report_ref

    data["quick_actions"] = new_qacts
    res["reply"] = reply
    res["data"] = data
    return res


def _personalize_alert_text(text: str, user_name: str, lang: str) -> str:
    """Prefix alert text with a localized greeting using the user's name."""
    clean = str(text or "").strip()
    uname = str(user_name or "").strip()
    if not uname or not clean:
        return clean
    if uname.lower() in clean.lower():
        return clean
    if lang == "ar":
        return f"مرحباً {uname}، {clean}"
    if lang == "fr":
        return f"Bonjour {uname}, {clean}"
    return f"Hi {uname}, {clean}"


def adapt_alerts_for_mobile(
    alerts: list[dict[str, Any]],
    *,
    lang: str,
    user_name: str | None = None,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    uname = str(user_name or "").strip()
    for item in alerts or []:
        row = dict(item)
        nav = str(row.pop("navigate_to", "") or "")
        rtype, params = _parse_nav_target(nav) if nav else (str(row.get("report_type") or "alerts"), {})
        if row.get("cow_id") and rtype == "alerts":
            rtype = "cow"
            params = {"id": row["cow_id"]}
        row["report_type"] = rtype
        row["report_params"] = params
        if uname:
            if row.get("body"):
                row["body"] = _personalize_alert_text(str(row["body"]), uname, lang)
            elif row.get("title"):
                row["body"] = _personalize_alert_text(str(row["title"]), uname, lang)
        if not row.get("ask_query"):
            row["ask_query"] = _lbl("Urgent farm alerts", "Alertes urgentes aujourd'hui", "التنبيهات العاجلة اليوم", lang)
        out.append(row)
    return out


def build_mobile_full_report(
    report_type: str,
    params: dict[str, Any] | None = None,
    *,
    db: Any,
    today: date | None = None,
    lang: str = "fr",
) -> dict[str, Any]:
    """Construit un rapport autonome complet (carte, graphique, tableaux CSS, print_doc) pour mobile."""
    eff_today = today or date.today()
    eff_lang = "ar" if lang == "ar" else "fr"
    p = dict(params or {})
    rtype = str(report_type or "overview").strip().lower()
    if rtype in {"reports", "overview"}:
        from . import farm_actions
        days = int(p.get("days") or 7)
        _, rdata = farm_actions.generate_printable_report(
            {"days": days, "period": "weekly" if days == 7 else "monthly"},
            {"action_id": "generate_printable_report", "templates": {"ok": "{total_milk}"}},
            {"db": db, "today": eff_today, "lang": eff_lang},
        )
        cfg = db.settings()
        raw_cows = db.rows("cows")
        raw_heifers = db.rows("heifers")
        raw_calves = db.rows("calves")
        stats = L.herd_stats(raw_cows, raw_calves, raw_heifers, eff_today, cfg)
        milk_rows = db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT 14"
        ).fetchall()
        tbl_milk = _make_table(
            _lbl("Recent Milk Records (14d)", "Derniers relevés laitiers (14 j)", "أحدث قياسات الحليب (14 يوم)", eff_lang),
            [
                _lbl("Date", "Date", "التاريخ", eff_lang),
                _lbl("Cows", "Vaches", "الحلوب", eff_lang),
                _lbl("Delivered (L)", "Livré (L)", "المسلّم (ل)", eff_lang),
                _lbl("Total (L)", "Total (L)", "الإجمالي (ل)", eff_lang),
            ],
            [
                [
                    r["day"],
                    int(r["lactating"] or 0),
                    round(float(r["delivered"] or 0), 1),
                    round(float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0), 1),
                ]
                for r in reversed(milk_rows)
            ],
            _lbl("No milk records.", "Aucun relevé de lait.", "لا توجد قياسات حليب.", eff_lang),
        )
        sp_rows = _safe_rows(db, "SELECT count, status FROM species_animals")
        sp_heads = sum(int(r.get("count") or 1) for r in sp_rows if str(r.get("status") or "active").lower() not in {"sold", "dead", "deceased", "culled", "archived"})
        crops_rows = _safe_rows(db, "SELECT area_ha FROM crop_cultivations WHERE status='active'")
        wh_rows = _safe_rows(db, "SELECT quantity, min_stock_threshold FROM warehouse_items")
        wh_low = sum(1 for w in wh_rows if float(w.get("min_stock_threshold") or 0) > 0 and float(w.get("quantity") or 0) <= float(w.get("min_stock_threshold") or 0))
        pdoc = rdata.get("print_doc") or {}
        chart = pdoc.get("chart")
        overview_fields = [
            (_lbl("Cows / Heifers / Calves", "Vaches / Génisses / Veaux", "أبقار / عجلات / عجول", eff_lang), f"{len(raw_cows)} / {len(raw_heifers)} / {len(raw_calves)}"),
            (_lbl("Total Milk (period)", "Lait total (période)", "إجمالي الحليب", eff_lang), f"{rdata.get('total_milk', 0)} L"),
            (_lbl("Calving Alerts", "Alertes vêlage", "تنبيهات الولادة", eff_lang), len(stats.get("alert_calving") or [])),
            (_lbl("Active Events", "Événements", "الأحداث", eff_lang), rdata.get("events_count", 0)),
        ]
        if sp_heads:
            overview_fields.append((_lbl("Other Species", "Autres espèces", "أنواع أخرى", eff_lang), sp_heads))
        if crops_rows or wh_rows:
            overview_fields.append((_lbl("Crops / Warehouse", "Cultures / Stock", "المحاصيل / المستودع", eff_lang), f"{len(crops_rows)} {_lbl('crops', 'cultures', 'زراعات', eff_lang)} · {len(wh_rows)} ({wh_low} low)"))
        card = _card_from_kv(
            _lbl("Farm Report", "Synthèse ferme", "ملخص المزرعة", eff_lang),
            pdoc.get("title") or _lbl("Farm Report", "Rapport de ferme", "تقرير المزرعة", eff_lang),
            pdoc.get("subtitle") or eff_today.isoformat(),
            _lbl("Complete herd, milk, alerts, and financial summary.", "Synthèse complète du troupeau, du lait, des alertes et des finances.", "ملخص شامل للقطيع والحليب والتنبيهات والمالية.", eff_lang),
            overview_fields,
        )
        return {
            "report_type": rtype,
            "title": card["title"],
            "subtitle": card["subtitle"],
            "card": card,
            "chart": chart,
            "tables": [tbl_milk],
            "print_doc": pdoc,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype == "milk":
        days = max(7, min(90, int(p.get("days") or 30)))
        since = (eff_today - timedelta(days=days)).isoformat()
        rows = db.con.execute(
            "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk WHERE day>=? ORDER BY day ASC",
            (since,),
        ).fetchall()
        if not rows:
            rows = list(reversed(db.con.execute(
                "SELECT day, lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT ?",
                (days,),
            ).fetchall()))
        pts = [
            {
                "label": str(r["day"])[5:],
                "day": str(r["day"]),
                "value": round(float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0), 1),
            }
            for r in rows
        ]
        total_l = round(sum(pt["value"] for pt in pts), 1)
        avg_l = round(mean([pt["value"] for pt in pts]), 1) if pts else 0.0
        top_cows = db.con.execute(
            "SELECT cow_number, ROUND(AVG(liters), 2) AS avg_l, COUNT(*) AS n "
            "FROM cow_milk WHERE day>=? GROUP BY cow_number ORDER BY avg_l DESC LIMIT 15",
            (since,),
        ).fetchall()
        chart = {
            "kind": "line",
            "title": _lbl("Herd Milk Production", "Production laitière du troupeau", "إنتاج الحليب في القطيع", eff_lang),
            "subtitle": f"{len(pts)} {_lbl('days', 'jours', 'يوم', eff_lang)}",
            "unit": "L",
            "color": "#4c9a3a",
            "points": pts,
        } if len(pts) >= 2 else None
        tbl_daily = _make_table(
            _lbl("Daily Production", "Production quotidienne", "الإنتاج اليومي", eff_lang),
            [_lbl("Date", "Date", "التاريخ", eff_lang), _lbl("Cows", "Vaches", "الأبقار", eff_lang), _lbl("Delivered (L)", "Livré (L)", "المسلّم (ل)", eff_lang), _lbl("Total (L)", "Total (L)", "الإجمالي (ل)", eff_lang)],
            [[r["day"], int(r["lactating"] or 0), round(float(r["delivered"] or 0), 1), round(float(r["delivered"] or 0) + float(r["calves_milk"] or 0) + float(r["self_milk"] or 0), 1)] for r in reversed(rows)],
        )
        tbl_cows = _make_table(
            _lbl("Top Cows (Avg L/d)", "Meilleures vaches (moy. L/j)", "أفضل الأبقار إنتاجًا", eff_lang),
            [_lbl("Cow", "Vache", "البقرة", eff_lang), _lbl("Avg (L/d)", "Moy. (L/j)", "المتوسط (ل/يوم)", eff_lang), _lbl("Records", "Relevés", "القياسات", eff_lang)],
            [[r["cow_number"], r["avg_l"], r["n"]] for r in top_cows],
            _lbl("No individual cow records.", "Aucun relevé individuel.", "لا توجد قياسات فردية.", eff_lang),
        )
        title = _lbl("Milk Production Report", "Rapport complet du lait", "تقرير إنتاج الحليب الكامل", eff_lang)
        subtitle = f"{since} → {eff_today.isoformat()}"
        tables = [tbl_daily, tbl_cows]
        card = _card_from_kv(
            _lbl("Milk", "Lait", "الحليب", eff_lang), title, subtitle,
            f"{total_l} L total · {avg_l} L/{_lbl('day', 'jour', 'يوم', eff_lang)}",
            [(_lbl("Total (L)", "Total (L)", "الإجمالي (ل)", eff_lang), total_l), (_lbl("Daily Avg", "Moy. / jour", "المتوسط اليومي", eff_lang), f"{avg_l} L"), (_lbl("Days recorded", "Jours saisis", "الأيام المسجلة", eff_lang), len(pts))],
        )
        return {
            "report_type": "milk", "title": title, "subtitle": subtitle, "card": card,
            "chart": chart, "tables": tables,
            "print_doc": _build_default_print_doc(title, subtitle, tables, chart=chart, summary_text=card["summary"]),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype == "alerts":
        cfg = db.settings()
        stats = L.herd_stats(db.rows("cows"), db.rows("calves"), db.rows("heifers"), eff_today, cfg)
        withdrawals = list(db.active_withdrawals(eff_today)) + _species_active_withdrawals(db, eff_today)
        tasks = db.due_tasks(eff_today + timedelta(days=7))
        sp_ia: list[dict[str, Any]] = []
        try:
            from services import farm_expansion as fe
            sp_ia = fe.species_insemination_alerts(db)
        except Exception:
            sp_ia = []
        low_wh = _safe_rows(
            db,
            "SELECT name, quantity, min_stock_threshold, unit FROM warehouse_items "
            "WHERE min_stock_threshold > 0 AND quantity <= min_stock_threshold ORDER BY quantity ASC LIMIT 20",
        )
        rows = []
        for label, key in (
            (_lbl("Calving soon", "Vêlage proche", "ولادة قريبة", eff_lang), "alert_calving"),
            (_lbl("Dry-off due", "À tarir", "للتجفيف", eff_lang), "alert_dry"),
            (_lbl("Inseminate", "À inséminer", "للتلقيح", eff_lang), "alert_ia"),
            (_lbl("Pregnancy check", "À diagnostiquer", "لتشخيص الحمل", eff_lang), "alert_dg"),
            (_lbl("Heifer check", "Génisses à diagnostiquer", "عجلات للتشخيص", eff_lang), "alert_heifer_dg"),
            (_lbl("Weaning due", "Sevrage proche", "فطام قريب", eff_lang), "alert_weaning"),
        ):
            nums = stats.get(key) or []
            if nums:
                rows.append([label, len(nums), ", ".join(str(x) for x in nums)])
        if sp_ia:
            rows.append([_lbl("Species repeat IA", "IA répétées (espèces)", "تكرار التلقيح (الأنواع)", eff_lang), len(sp_ia), ", ".join(f"{a.get('number')} ({a.get('species_code')})" for a in sp_ia)])
        w_rows = [[w.get("animal_number") or w.get("animal_id"), w.get("event_type"), w.get("withdrawal_until"), w.get("details") or "—"] for w in withdrawals]
        t_rows = [[t.get("title"), t.get("due_date"), t.get("details") or "—"] for t in tasks]
        t1 = _make_table(_lbl("Reproduction & Herd Alerts", "Alertes reproduction & troupeau", "تنبيهات التكاثر والقطيع", eff_lang),
                         [_lbl("Type", "Type", "النوع", eff_lang), _lbl("Count", "Nb", "العدد", eff_lang), _lbl("Animals", "Animaux", "الحيوانات", eff_lang)], rows)
        t2 = _make_table(_lbl("Withdrawals", "Délais d'attente actifs", "مدد الانتظار النشطة", eff_lang),
                         [_lbl("Animal", "Animal", "الحيوان", eff_lang), _lbl("Event", "Événement", "الحدث", eff_lang), _lbl("Until", "Jusqu'au", "حتى", eff_lang), _lbl("Details", "Détails", "التفاصيل", eff_lang)], w_rows)
        t3 = _make_table(_lbl("Due Tasks (7d)", "Tâches à venir (7 j)", "المهام القادمة (7 أيام)", eff_lang),
                         [_lbl("Task", "Tâche", "المهمة", eff_lang), _lbl("Due", "Échéance", "الموعد", eff_lang), _lbl("Details", "Détails", "التفاصيل", eff_lang)], t_rows)
        tables = [t1, t2, t3]
        if low_wh:
            tables.append(_make_table(
                _lbl("Low Warehouse Stock", "Stocks faibles", "مخزون منخفض", eff_lang),
                [_lbl("Item", "Article", "الصنف", eff_lang), _lbl("Qty", "Qté", "الكمية", eff_lang), _lbl("Min", "Min", "الحد الأدنى", eff_lang)],
                [[w.get("name"), f"{w.get('quantity')} {w.get('unit') or ''}".strip(), f"{w.get('min_stock_threshold')} {w.get('unit') or ''}".strip()] for w in low_wh],
            ))
        title = _lbl("Urgent Alerts & Tasks", "Alertes et tâches urgentes", "التنبيهات والمهام العاجلة", eff_lang)
        alert_fields = [
            (_lbl("Repro categories", "Catégories repro", "فئات التكاثر", eff_lang), len(rows)),
            (_lbl("Withdrawals", "Délais d'attente", "مدد الانتظار", eff_lang), len(w_rows)),
            (_lbl("Due tasks", "Tâches dues", "مهام مستحقة", eff_lang), len(t_rows)),
        ]
        if low_wh:
            alert_fields.append((_lbl("Low stock", "Stock bas", "مخزون منخفض", eff_lang), len(low_wh)))
        card = _card_from_kv(
            _lbl("Alerts", "Alertes", "التنبيهات", eff_lang), title, eff_today.isoformat(),
            _lbl("Active herd reproduction, withdrawal, stock, and care schedule.", "Suivi actif de reproduction, délais d'attente, stocks et soins.", "متابعة التكاثر ومدد الانتظار والمخزون ومهام العناية.", eff_lang),
            alert_fields,
        )
        return {
            "report_type": "alerts", "title": title, "subtitle": eff_today.isoformat(), "card": card,
            "chart": None, "tables": tables,
            "print_doc": _build_default_print_doc(title, eff_today.isoformat(), tables, summary_text=card["summary"]),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype == "cow":
        cid = p.get("id")
        cnum = p.get("number") or p.get("cow_id")
        cow = None
        if cid is not None:
            cow = db.con.execute("SELECT * FROM cows WHERE id=?", (int(cid),)).fetchone()
        if cow is None and cnum:
            cow = db.con.execute("SELECT * FROM cows WHERE LOWER(number)=LOWER(?)", (str(cnum),)).fetchone()
        if cow is None:
            return build_mobile_full_report("herd", {}, db=db, today=eff_today, lang=eff_lang)
        cow_d = dict(cow)
        cfg = db.settings()
        st = L.cow_status(cow_d, eff_today, cfg)
        mrows = db.con.execute("SELECT day, liters FROM cow_milk WHERE LOWER(cow_number)=LOWER(?) ORDER BY day DESC LIMIT 20", (cow_d["number"],)).fetchall()
        evrows = db.con.execute("SELECT event_date, event_type, details FROM events WHERE animal_type='cow' AND animal_id=? ORDER BY event_date DESC LIMIT 15", (cow_d["id"],)).fetchall()
        chart = {
            "kind": "line",
            "title": f"{_lbl('Milk', 'Lait', 'الحليب', eff_lang)} — {cow_d['number']}",
            "subtitle": eff_today.isoformat(),
            "unit": "L",
            "color": "#2c74a7",
            "points": [{"label": str(r["day"])[5:], "day": str(r["day"]), "value": round(float(r["liters"]), 2)} for r in reversed(mrows)],
        } if len(mrows) >= 2 else None
        t1 = _make_table(_lbl("Milk History", "Historique lait", "سجل الحليب", eff_lang),
                         [_lbl("Date", "Date", "التاريخ", eff_lang), _lbl("Litres", "Litres", "لترات", eff_lang)],
                         [[r["day"], round(float(r["liters"]), 2)] for r in reversed(mrows)])
        t2 = _make_table(_lbl("Events", "Événements", "الأحداث", eff_lang),
                         [_lbl("Date", "Date", "التاريخ", eff_lang), _lbl("Type", "Type", "النوع", eff_lang), _lbl("Details", "Détails", "التفاصيل", eff_lang)],
                         [[r["event_date"], r["event_type"], r["details"] or "—"] for r in evrows])
        title = f"{_lbl('Cow File', 'Fiche vache', 'بطاقة بقرة', eff_lang)} {cow_d['number']}"
        tables = [t1, t2]
        card = _card_from_kv(
            _lbl("Cow", "Vache", "بقرة", eff_lang), title, eff_today.isoformat(),
            ", ".join(st.get("alerts") or []) or _lbl("No active alerts", "Aucune alerte active", "لا تنبيهات نشطة", eff_lang),
            [
                (_lbl("Breed", "Race", "السلالة", eff_lang), cow_d.get("race") or "—"),
                (_lbl("Lactation", "Lactation", "الموسم", eff_lang), cow_d.get("lactation_no") or "—"),
                (_lbl("DIM", "Jours en lait", "أيام الحلب", eff_lang), st.get("days_since_calving") or "—"),
                (_lbl("Phase", "Statut", "الحالة", eff_lang), st.get("phase") or "—"),
            ],
        )
        return {
            "report_type": "cow", "title": title, "subtitle": eff_today.isoformat(), "card": card,
            "chart": chart, "tables": tables,
            "print_doc": _build_default_print_doc(title, eff_today.isoformat(), tables, chart=chart, summary_text=card["summary"]),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype == "herd":
        cows = db.rows("cows", "number")
        cfg = db.settings()
        rows = []
        for c in cows[:80]:
            st = L.cow_status(c, eff_today, cfg)
            rows.append([c["number"], c.get("race") or "—", c.get("lactation_no") or "—", st.get("phase") or "—", ", ".join(st.get("alerts") or []) or "—"])
        tbl = _make_table(
            _lbl("Herd Register", "Registre des vaches", "سجل الأبقار", eff_lang),
            [_lbl("Tag", "N°", "الرقم", eff_lang), _lbl("Breed", "Race", "السلالة", eff_lang), _lbl("Lact.", "Lact.", "الموسم", eff_lang), _lbl("Phase", "Phase", "المرحلة", eff_lang), _lbl("Alerts", "Alertes", "التنبيهات", eff_lang)],
            rows,
        )
        sp_rows = _safe_rows(
            db,
            """SELECT sa.*, at.name_fr, at.name_ar, at.name AS name_en, p.name AS pen_name
               FROM species_animals sa
               LEFT JOIN animal_types at ON at.code = sa.animal_type_code
               LEFT JOIN pens p ON p.id = sa.pen_id
               WHERE LOWER(COALESCE(sa.status, 'active')) NOT IN ('sold','dead','deceased','culled','archived')
               ORDER BY sa.animal_type_code, sa.id LIMIT 80""",
        )
        sp_heads = sum(int(r.get("count") or 1) for r in sp_rows)
        tables = [tbl]
        if sp_rows:
            tables.append(_make_table(
                _lbl("Other Species & Batches", "Autres espèces et lots", "الأنواع الأخرى والدفعات", eff_lang),
                [_lbl("Species", "Espèce", "النوع", eff_lang), _lbl("Tag / Lot", "Tag / Lot", "الرقم / الدفعة", eff_lang), _lbl("Count", "Effectif", "العدد", eff_lang), _lbl("Pen", "Enclos", "الحظيرة", eff_lang), _lbl("Status", "Statut", "الحالة", eff_lang)],
                [[(r.get("name_ar") if eff_lang == "ar" else r.get("name_fr")) or r.get("name_en") or r.get("animal_type_code"), r.get("tag_or_batch") or r.get("name") or r["id"], int(r.get("count") or 1), r.get("pen_name") or "—", r.get("status") or "active"] for r in sp_rows],
            ))
        title = _lbl("Herd Report", "Rapport complet de l'effectif", "تقرير القطيع الكامل", eff_lang)
        herd_fields = [
            (_lbl("Cows", "Vaches", "الأبقار", eff_lang), len(cows)),
            (_lbl("Heifers", "Génisses", "العجلات", eff_lang), db.count("heifers")),
            (_lbl("Calves", "Veaux", "العجول", eff_lang), db.count("calves")),
        ]
        if sp_heads:
            herd_fields.append((_lbl("Other Species", "Autres espèces", "أنواع أخرى", eff_lang), sp_heads))
        card = _card_from_kv(
            _lbl("Herd", "Troupeau", "القطيع", eff_lang), title, eff_today.isoformat(),
            f"{len(cows)} {_lbl('cows', 'vaches', 'بقرة', eff_lang)}" + (f" · {sp_heads} {_lbl('other species', 'autres espèces', 'أنواع أخرى', eff_lang)}" if sp_heads else ""),
            herd_fields,
        )
        return {
            "report_type": "herd", "title": title, "subtitle": eff_today.isoformat(), "card": card,
            "chart": None, "tables": tables,
            "print_doc": _build_default_print_doc(title, eff_today.isoformat(), tables, summary_text=card["summary"]),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype in {"ration", "fodder"}:
        from . import farm_actions
        act_fn = farm_actions.calc_best_feed_mix if rtype == "ration" else farm_actions.calc_feed_stock
        reply, data = act_fn({}, {"action_id": "mobile_report", "templates": {"ok": "OK"}}, {"db": db, "today": eff_today, "lang": eff_lang})
        pdoc = data.get("print_doc")
        tables = list(data.get("tables") or [])
        if not tables and rtype == "fodder":
            frows = db.con.execute("SELECT name_fr, name_ar, stock_units, unit, price_per_kg FROM fodder_feeds ORDER BY idx LIMIT 30").fetchall()
            tables = [_make_table(
                _lbl("Fodder Stock", "Stock des fourrages", "مخزون الأعلاف", eff_lang),
                [_lbl("Feed", "Aliment", "العلف", eff_lang), _lbl("Stock", "Stock", "المخزون", eff_lang), _lbl("Unit", "Unité", "الوحدة", eff_lang), _lbl("Price/kg", "Prix/kg", "السعر/كغ", eff_lang)],
                [[(r["name_ar"] if eff_lang == "ar" else r["name_fr"]) or "—", r["stock_units"], r["unit"], r["price_per_kg"]] for r in frows],
            )]
        if rtype == "fodder":
            wh_feeds = _safe_rows(
                db,
                "SELECT name, category, quantity, unit, unit_cost FROM warehouse_items "
                "WHERE category IN ('feed','fodder','supplement') ORDER BY quantity DESC LIMIT 30",
            )
            if wh_feeds:
                tables.append(_make_table(
                    _lbl("Warehouse Feeds & Supplements", "Aliments & compléments (Entrepôt)", "أعلاف ومكملات المستودع", eff_lang),
                    [_lbl("Item", "Article", "الصنف", eff_lang), _lbl("Category", "Catégorie", "الفئة", eff_lang), _lbl("Stock", "Stock", "المخزون", eff_lang), _lbl("Unit Cost", "Coût unit.", "تكلفة الوحدة", eff_lang)],
                    [[r.get("name") or "—", r.get("category") or "feed", f"{r.get('quantity')} {r.get('unit') or 'kg'}", r.get("unit_cost") or 0] for r in wh_feeds],
                ))
        title = (pdoc or {}).get("title") or _report_label(rtype, eff_lang)
        card = _card_from_kv(_lbl("Nutrition", "Nutrition", "التغذية", eff_lang), title, eff_today.isoformat(), reply, [])
        return {
            "report_type": rtype, "title": title, "subtitle": eff_today.isoformat(), "card": card,
            "chart": data.get("chart"), "tables": tables,
            "print_doc": pdoc or _build_default_print_doc(title, eff_today.isoformat(), tables, summary_text=reply),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype in {"costs", "finance"}:
        days = int(p.get("days") or 90)
        since = (eff_today - timedelta(days=days)).isoformat()
        txs = [r for r in db.rows("transactions", "day") if str(r.get("day") or "") >= since]
        c_rows = [r for r in db.rows("costs", "date") if str(r.get("date") or "") >= since]
        pays = [r for r in db.rows("milk_center_payments", "day") if str(r.get("day") or "") >= since]
        tx_income = sum(
            float(x.get("amount") or 0)
            for x in txs
            if str(x.get("tx_type") or "expense").strip().lower() == "income"
        )
        tx_exp = sum(
            float(x.get("amount") or 0)
            for x in txs
            if str(x.get("tx_type") or "expense").strip().lower() != "income"
        )
        cost_income = sum(
            float(x.get("amount") or 0)
            for x in c_rows
            if str(x.get("tx_type") or "expense").strip().lower() == "income"
        )
        cost_exp = sum(
            float(x.get("amount") or 0)
            for x in c_rows
            if str(x.get("tx_type") or "expense").strip().lower() != "income"
        )
        rev = round(sum(float(x.get("amount_paid") or 0) for x in pays) + tx_income + cost_income, 2)
        exp = round(tx_exp + cost_exp, 2)
        tbl = _make_table(
            _lbl("Recent Transactions", "Dernières opérations", "أحدث المعاملات", eff_lang),
            [_lbl("Date", "Date", "التاريخ", eff_lang), _lbl("Category", "Catégorie", "الفئة", eff_lang), _lbl("Amount (DA)", "Montant (DA)", "المبلغ (دج)", eff_lang), _lbl("Notes", "Détails", "التفاصيل", eff_lang)],
            [[r["day"], r["category"], r["amount"], r.get("description") or "—"] for r in reversed(txs[-30:])],
        )
        title = _lbl("Financial Report", "Rapport financier", "التقرير المالي", eff_lang)
        sub = f"{since} → {eff_today.isoformat()}"
        card = _card_from_kv(
            _lbl("Finance", "Finances", "المالية", eff_lang), title, sub,
            f"{_lbl('Revenue', 'Recettes', 'المداخيل', eff_lang)}: {rev} DA · {_lbl('Expenses', 'Dépenses', 'المصاريف', eff_lang)}: {exp} DA",
            [(_lbl("Revenue (DA)", "Recettes (DA)", "المداخيل (دج)", eff_lang), rev), (_lbl("Expenses (DA)", "Dépenses (DA)", "المصاريف (دج)", eff_lang), exp), (_lbl("Balance (DA)", "Solde (DA)", "الرصيد (دج)", eff_lang), round(rev - exp, 2))],
        )
        return {
            "report_type": rtype, "title": title, "subtitle": sub, "card": card,
            "chart": None, "tables": [tbl],
            "print_doc": _build_default_print_doc(title, sub, [tbl], summary_text=card["summary"]),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype == "health":
        withdrawals = list(db.active_withdrawals(eff_today)) + _species_active_withdrawals(db, eff_today)
        campaigns = db.rows("health_campaigns", "campaign_date")
        sp_logs = _safe_rows(
            db,
            """SELECT h.event_date, h.event_type, h.title, h.treatment, h.withdrawal_until,
                      sa.tag_or_batch, at.name_fr, at.name_ar, h.animal_type_code
               FROM species_health_logs h
               LEFT JOIN species_animals sa ON sa.id = h.animal_ref_id
               LEFT JOIN animal_types at ON at.code = h.animal_type_code
               ORDER BY h.event_date DESC, h.id DESC LIMIT 30""",
        )
        t1 = _make_table(
            _lbl("Active Withdrawals", "Délais d'attente actifs", "مدد الانتظار النشطة", eff_lang),
            [_lbl("Animal", "Animal", "الحيوان", eff_lang), _lbl("Type", "Type", "النوع", eff_lang), _lbl("Until", "Jusqu'au", "حتى", eff_lang), _lbl("Details", "Détails", "التفاصيل", eff_lang)],
            [[w.get("animal_number") or w.get("animal_id"), w.get("event_type"), w.get("withdrawal_until"), w.get("details") or "—"] for w in withdrawals],
        )
        t2 = _make_table(
            _lbl("Health Campaigns", "Campagnes sanitaires", "الحملات الصحية", eff_lang),
            [_lbl("Title", "Titre", "العنوان", eff_lang), _lbl("Type", "Type", "النوع", eff_lang), _lbl("Date", "Date", "التاريخ", eff_lang)],
            [[c.get("title"), c.get("campaign_type"), c.get("campaign_date")] for c in campaigns],
        )
        tables = [t1, t2]
        if sp_logs:
            tables.append(_make_table(
                _lbl("Multi-Species Health Logs", "Santé — autres espèces", "السجل الصحي للأنواع الأخرى", eff_lang),
                [_lbl("Date", "Date", "التاريخ", eff_lang), _lbl("Species / Animal", "Espèce / Animal", "النوع / الحيوان", eff_lang), _lbl("Title", "Objet", "العنوان", eff_lang), _lbl("Treatment", "Traitement", "العلاج", eff_lang)],
                [[r.get("event_date"), f"{(r.get('name_ar') if eff_lang == 'ar' else r.get('name_fr')) or r.get('animal_type_code')} ({r.get('tag_or_batch') or '—'})", r.get("title") or r.get("event_type"), r.get("treatment") or "—"] for r in sp_logs],
            ))
        title = _lbl("Herd Health Report", "Rapport sanitaire complet", "التقرير الصحي الكامل", eff_lang)
        card = _card_from_kv(
            _lbl("Health", "Santé", "الصحة", eff_lang), title, eff_today.isoformat(),
            f"{len(withdrawals)} {_lbl('withdrawals', 'attentes', 'حالات انتظار', eff_lang)} · {len(campaigns)} {_lbl('campaigns', 'campagnes', 'حملات', eff_lang)}" + (f" · {len(sp_logs)} {_lbl('species logs', 'soins espèces', 'سجلات الأنواع', eff_lang)}" if sp_logs else ""),
            [(_lbl("Withdrawals", "Délais d'attente", "مدد الانتظار", eff_lang), len(withdrawals)), (_lbl("Campaigns", "Campagnes", "الحملات", eff_lang), len(campaigns)), (_lbl("Species Health", "Soins espèces", "صحة الأنواع", eff_lang), len(sp_logs))],
        )
        return {
            "report_type": "health", "title": title, "subtitle": eff_today.isoformat(), "card": card,
            "chart": None, "tables": tables,
            "print_doc": _build_default_print_doc(title, eff_today.isoformat(), tables, summary_text=card["summary"]),
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    if rtype in {"repro", "growth", "settings"}:
        from . import farm_actions
        if rtype == "repro":
            reply, data = farm_actions.calc_repro_kpis({}, {"action_id": "calc_repro_kpis", "templates": {"ok": "OK"}}, {"db": db, "today": eff_today, "lang": eff_lang})
            title = _lbl("Reproduction KPIs", "Indicateurs de reproduction", "مؤشرات التكاثر", eff_lang)
        elif rtype == "growth":
            reply, data = farm_actions.calc_growth_performance({}, {"action_id": "calc_growth_performance", "templates": {"ok": "OK"}}, {"db": db, "today": eff_today, "lang": eff_lang})
            title = _lbl("Growth Performance", "Performances de croissance", "أداء النمو", eff_lang)
        else:
            cfg = db.settings()
            rows = [[k, cfg.get(k)] for k in ("milk_price", "lactation_days", "default_gestation", "dry_before_calving", "ia_alert_days", "dg_days", "weaning_age")]
            tbl = _make_table(_lbl("Active Settings", "Paramètres actifs", "الإعدادات الحالية", eff_lang), [_lbl("Setting", "Paramètre", "الإعداد", eff_lang), _lbl("Value", "Valeur", "القيمة", eff_lang)], rows)
            title = _lbl("Active Farm Settings", "Paramètres actifs de l'élevage", "إعدادات المزرعة الحالية", eff_lang)
            card = _card_from_kv(_lbl("Settings", "Paramètres", "الإعدادات", eff_lang), title, eff_today.isoformat(), "", [])
            return {
                "report_type": "settings", "title": title, "subtitle": eff_today.isoformat(), "card": card,
                "chart": None, "tables": [tbl],
                "print_doc": _build_default_print_doc(title, eff_today.isoformat(), [tbl]),
                "fetched_at": datetime.now(timezone.utc).isoformat(),
            }
        pdoc = data.get("print_doc") or _build_default_print_doc(title, eff_today.isoformat(), [], chart=data.get("chart"), summary_text=reply)
        card = _card_from_kv(_lbl("Report", "Rapport", "تقرير", eff_lang), title, eff_today.isoformat(), reply, [])
        return {
            "report_type": rtype, "title": title, "subtitle": eff_today.isoformat(), "card": card,
            "chart": data.get("chart"), "tables": [],
            "print_doc": pdoc,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }

    return build_mobile_full_report("overview", p, db=db, today=eff_today, lang=eff_lang)
