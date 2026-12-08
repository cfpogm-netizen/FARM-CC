"""Soil laboratory & sensor analytics queries (chemical, physical, suitability, before/after comparison, .md reports)."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from ._common import (
    _fmt,
    _loc,
    _pack,
    _period_label,
)

from services.farm_expansion import soil as soil_svc
from services.farm_expansion import soil_devices as soil_dev

_REPORT_RE = re.compile(
    r"(?:تقرير|ملف|\.md\b|\bmarkdown\b|\brapport\b|\breport\b|\boffice\b|ai\s+office)",
    re.IGNORECASE,
)
_COMPARE_KW_RE = re.compile(
    r"(?:قبل|بعد|مقارن|مقابل|\bavant\b|\bapres\b|\baprès\b|\bbefore\b|\bafter\b|\bcompar\w*\b|\bvs\b)",
    re.IGNORECASE,
)
_SUITABILITY_RE = re.compile(
    r"(?:صالح|مناسب|تصلح|يناسب|محاصيل|احتياج|تحتاج|\bgood\s+for\b|\bbad\s+for\b|\bsuitab\w*\b|\bneeds?\b|\bcrop|\badapt|\bconvient|\bdeconseill|\bbesoin)",
    re.IGNORECASE,
)
_DETECT_RE = re.compile(
    r"(?:كشف\s*(?:العتاد|الحساسات|المعدات)|فحص\s*(?:الحساسات|المنافذ)|"
    r"\b(?:(?:d[eé]tect\w*|scan\w*)\s*(?:mat[eéè]riel|hardware|capteur\w*|sensor\w*|wifi|lora|c[aâ]ble)|mat[eéè]riel\s+sol)\b)",
    re.IGNORECASE,
)
_PAGE_ELEM_ADD_RE = re.compile(
    r"(?:(?:أضف|اضف|إضافة|انشاء|أنشئ)\s+.*?(?:بطاقة|منحنى|رسم|مخطط|جدول|حاسبة|عنصر)|"
    r"\b(?:add|ajouter|créer|creer)\b.*?\b(?:kpi|carte|card|graphe|graph|chart|courbe|curve|tableau|table|calc|calculateur|widget|element|élément)\b)",
    re.IGNORECASE,
)
_PAGE_ELEM_REM_RE = re.compile(
    r"(?:(?:احذف|حذف|إزالة|إخفاء)\s+.*?(?:بطاقة|منحنى|رسم|مخطط|جدول|حاسبة|عنصر)|"
    r"\b(?:remove|delete|supprimer|masquer|hide)\b.*?\b(?:kpi|carte|card|graphe|graph|chart|courbe|curve|tableau|table|calc|calculateur|element|élément)\b)",
    re.IGNORECASE,
)
_SENSOR_CTL_RE = re.compile(
    r"(?:(?:تشغيل|تعطيل|تفعيل|إيقاف|فحص|اختبار|قراءة|ضبط)\s+(?:الحساس|المستشعر)|"
    r"\b(?:trigger|poll|lire|relever|test\w*|enable|activer|disable|désactiver|desactiver|calibr\w*|interval\w*)\b.*?\b(?:sensor|capteur|sonde)\b)",
    re.IGNORECASE,
)


def _extract_zone_hint(db: Any, raw_text: str) -> str:
    txt = str(raw_text or "").strip()
    if not txt:
        return ""
    try:
        zones = [
            str(r["zone_code"] or "").strip()
            for r in db.con.execute(
                "SELECT DISTINCT zone_code FROM soil_analyses WHERE zone_code IS NOT NULL AND TRIM(zone_code) != ''"
            ).fetchall()
        ]
    except Exception:
        zones = []

    low = txt.lower()
    for z in sorted(zones, key=len, reverse=True):
        if z and z.lower() in low:
            return z

    m = re.search(
        r"\b(?:PLOT|ZONE|PARCELLE|FIELD|Z)[-_][A-Za-z0-9_-]+\b",
        txt,
        re.IGNORECASE,
    )
    if m:
        return m.group(0).strip()
    m2 = re.search(
        r"(?:\bzone\b|\bparcelle\b|\bplot\b|منطقة|قطعة)\s+([A-Za-z0-9_-]{2,24})",
        txt,
        re.IGNORECASE,
    )
    if m2:
        cand = m2.group(1).strip()
        if cand.lower() not in {"du", "de", "la", "le", "des", "the", "of", "for", "and", "sol", "soil"}:
            return cand
    return ""


def _infer_metric_from_text(raw_text: str) -> str:
    low = raw_text.lower()
    if any(w in low for w in ("npk", "azote/phosphore")):
        return "npk_combo"
    if any(w in low for w in ("vwc", "humid", "رطوبة")):
        return "vwc_pct"
    if any(w in low for w in ("matric", "tension", "شد", "kpa")):
        return "matric_potential_kpa"
    if any(w in low for w in ("temp", "حرارة")):
        return "soil_temp_c"
    if any(w in low for w in ("ec", "salin", "tds", "ملوحة", "موصلية")):
        return "ec_ds_m"
    if "ph" in low or "حموض" in low:
        return "ph"
    if any(w in low for w in ("phosph", "فوسف")):
        return "phosphorus_ppm"
    if any(w in low for w in ("potass", "بوتاس")):
        return "potassium_ppm"
    return "nitrogen_ppm"


def _query_soil(db: Any, today: date, lang: str, slots: dict[str, Any], win: dict[str, Any]) -> dict[str, Any]:
    raw_msg = str(slots.get("raw") or "")
    op = str(slots.get("operation") or "summary")
    zone_hint = _extract_zone_hint(db, raw_msg)
    p_info = dict(slots.get("period") or {})
    explicit_period = bool(p_info.get("explicit"))
    date_from = win["start_iso"] if explicit_period else ""
    date_to = win["end_iso"] if explicit_period else ""
    p_lbl = _period_label(win, lang) if explicit_period else _loc(lang, "كل السجل", "Tout l’historique", "Full history")
    badge = _loc(lang, "مخبر تحاليل التربة", "Laboratoire du sol", "Soil Laboratory")

    # 0a. Hardware / Material detection across Wi-Fi, LoRa, and Cable
    if _DETECT_RE.search(raw_msg):
        protos = [p for p in ("wifi", "lora", "cable") if p in raw_msg.lower() or (p == "wifi" and "wi-fi" in raw_msg.lower()) or (p == "cable" and ("câble" in raw_msg.lower() or "كابل" in raw_msg.lower()))]
        scan = soil_dev.detect_soil_materials(db, protocols=protos or None, probes={"skip_network": True})
        devs = scan.get("devices") or []
        cnts = scan.get("counts") or {}
        reply = _loc(
            lang,
            f"تم فحص العتاد (Wi-Fi / LoRa / الكابل): تم العثور على {cnts.get('total', 0)} جهازاً ({cnts.get('installed', 0)} بتعريف مثبت و{cnts.get('missing', 0)} ينقصه تعريف).",
            f"Scan matériel (Wi-Fi / LoRa / Câble) terminé : {cnts.get('total', 0)} périphérique(s) détecté(s) ({cnts.get('installed', 0)} pilote installé, {cnts.get('missing', 0)} manquant).",
            f"Hardware scan (Wi-Fi / LoRa / Cable) complete: {cnts.get('total', 0)} device(s) detected ({cnts.get('installed', 0)} driver installed, {cnts.get('missing', 0)} missing).",
        )
        rows = [
            [
                d.get("name") or d.get("sensor_id"),
                str(d.get("protocol") or "").upper(),
                str(d.get("address") or d.get("node_id") or "—"),
                d.get("driver_addon_id") or d.get("driver_status"),
            ]
            for d in devs[:20]
        ]
        return _pack(
            reply=reply,
            domain="soil",
            operation="detect",
            lang=lang,
            win=win,
            card={
                "badge": badge,
                "title": _loc(lang, "كشف عتاد التربة", "Détection matériel sol", "Soil Hardware Detection"),
                "subtitle": "Wi-Fi · LoRa · RS-485 / USB",
                "summary": reply,
                "fields": [
                    {"label": "Wi-Fi", "value": str(cnts.get("wifi", 0))},
                    {"label": "LoRa", "value": str(cnts.get("lora", 0))},
                    {"label": _loc(lang, "كابل", "Câble", "Cable"), "value": str(cnts.get("cable", 0))},
                    {"label": _loc(lang, "التعريفات الناقصة", "Pilotes manquants", "Missing drivers"), "value": str(cnts.get("missing", 0))},
                ],
            },
            tables=[{
                "title": _loc(lang, "الأجهزة المكتشفة", "Matériel détecté", "Detected Material"),
                "columns": [
                    _loc(lang, "الجهاز", "Appareil", "Device"),
                    _loc(lang, "البروتوكول", "Protocole", "Protocol"),
                    _loc(lang, "العنوان / المنفذ", "Adresse / Port", "Address / Port"),
                    _loc(lang, "حالة التعريف", "Pilote", "Driver"),
                ],
                "rows": rows,
            }] if rows else [],
            quick_actions=[
                {"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True},
            ],
            extra_data={"scan": scan},
            slots=slots,
        )

    # 0b. Soil page custom element creation / removal
    if _PAGE_ELEM_ADD_RE.search(raw_msg):
        low = raw_msg.lower()
        metric_k = _infer_metric_from_text(raw_msg)
        if any(w in low for w in ("calc", "calculat", "حاسبة")):
            etype = "calc_panel"
            title = _loc(lang, "حاسبة احتياجات NPK", "Calculateur d'apports NPK", "NPK Amendment Calculator")
            cfg = {"formula": "npk_deficit", "area_ha": 1.0, "zone_code": zone_hint}
        elif any(w in low for w in ("compar", "قبل", "بعد", "avant", "après", "apres")):
            etype = "compare_curve"
            title = _loc(lang, "منحنى مقارنة قبل / بعد", "Courbe comparative Avant / Après", "Before / After Comparison Curve")
            cfg = {"zone_code": zone_hint}
        elif any(w in low for w in ("table", "tableau", "جدول")):
            etype = "table"
            title = _loc(lang, "جدول ملخص المناطق", "Tableau synthèse par zone", "Zone Summary Table")
            cfg = {"zone_code": zone_hint, "limit": 8}
        elif any(w in low for w in ("kpi", "carte", "card", "بطاقة")):
            etype = "kpi_card"
            spec_m = soil_svc.METRIC_BY_KEY.get(metric_k) or soil_svc.ALL_SOIL_METRICS[0]
            title = soil_svc._metric_label(spec_m, lang)
            cfg = {"metric_key": spec_m["key"], "zone_code": zone_hint}
        else:
            etype = "trend_chart"
            spec_m = soil_svc.METRIC_BY_KEY.get(metric_k)
            title = (soil_svc._metric_label(spec_m, lang) if spec_m else "NPK")
            cfg = {"metric_key": metric_k, "zone_code": zone_hint}

        ekey = f"ai_{etype}_{metric_k}".lower()[:48]
        res_el = soil_dev.manage_soil_page_element(
            db,
            "upsert",
            {
                "element_key": ekey,
                "element_type": etype,
                "title": title,
                "subtitle": zone_hint or _loc(lang, "عنصر مضاف بواسطة المساعد", "Ajouté par l'assistant", "Added by assistant"),
                "config": cfg,
                "created_by": "assistant",
            },
            user="assistant",
        )
        el = res_el.get("element") or {}
        reply = _loc(
            lang,
            f"تمت إضافة العنصر «{el.get('title')}» ({etype}) إلى صفحة تحاليل التربة.",
            f"Élément « {el.get('title')} » ({etype}) ajouté à la page Analyses du sol.",
            f"Added '{el.get('title')}' ({etype}) to the Soil analyses page.",
        )
        return _pack(
            reply=reply,
            domain="soil",
            operation="page_element",
            lang=lang,
            win=win,
            card={
                "badge": badge,
                "title": _loc(lang, "تخصيص صفحة التربة", "Personnalisation page Sol", "Soil Page Customization"),
                "subtitle": el.get("element_key") or ekey,
                "summary": reply,
                "fields": [
                    {"label": _loc(lang, "النوع", "Type", "Type"), "value": etype},
                    {"label": _loc(lang, "العنوان", "Titre", "Title"), "value": str(el.get("title") or title)},
                ],
            },
            quick_actions=[
                {"label": _loc(lang, "عرض في تحاليل التربة", "Voir dans Analyses du sol", "View in Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True},
            ],
            extra_data={"element": el, "elements": res_el.get("elements")},
            slots=slots,
        )

    if _PAGE_ELEM_REM_RE.search(raw_msg):
        elems = soil_dev.list_soil_page_elements(db)
        target = None
        low = raw_msg.lower()
        for el in reversed(elems):
            if str(el["element_key"]).lower() in low or str(el["title"]).lower() in low:
                target = el
                break
        if target is None and elems:
            target = elems[-1]
        if target:
            res_rm = soil_dev.manage_soil_page_element(db, "remove", {"id": target["id"]}, user="assistant")
            reply = _loc(
                lang,
                f"تم حذف العنصر «{target['title']}» من صفحة تحاليل التربة.",
                f"Élément « {target['title']} » supprimé de la page Analyses du sol.",
                f"Removed '{target['title']}' from the Soil analyses page.",
            )
            return _pack(
                reply=reply,
                domain="soil",
                operation="page_element",
                lang=lang,
                win=win,
                card={"badge": badge, "title": reply, "subtitle": target["element_key"], "summary": reply, "fields": []},
                quick_actions=[{"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True}],
                extra_data=res_rm,
                slots=slots,
            )

    # 0c. Server-side sensor control
    if _SENSOR_CTL_RE.search(raw_msg):
        sensors = soil_dev.list_soil_sensors(db)
        low = raw_msg.lower()
        target_s = next((s for s in sensors if str(s["sensor_id"]).lower() in low or str(s["name"]).lower() in low), sensors[0] if sensors else None)
        if target_s:
            act = "test_connection"
            if any(w in low for w in ("disable", "désactiver", "desactiver", "تعطيل", "إيقاف")):
                act = "disable"
            elif any(w in low for w in ("enable", "activer", "تفعيل", "تشغيل")):
                act = "enable"
            elif any(w in low for w in ("poll", "trigger", "lire", "relever", "قراءة")):
                act = "trigger_read"
            try:
                ctl_res = soil_dev.control_soil_sensor(db, target_s["sensor_id"], act, user="assistant")
                reply = _loc(
                    lang,
                    f"تم تنفيذ الأمر ({act}) على الحساس «{target_s['sensor_id']}».",
                    f"Action ({act}) exécutée sur le capteur « {target_s['sensor_id']} ».",
                    f"Executed action ({act}) on sensor '{target_s['sensor_id']}'.",
                )
            except Exception as exc:  # noqa: BLE001
                ctl_res = {"ok": False, "error": str(exc)}
                reply = str(exc)
            return _pack(
                reply=reply,
                domain="soil",
                operation="sensor_control",
                lang=lang,
                win=win,
                card={"badge": badge, "title": target_s["sensor_id"], "subtitle": act, "summary": reply, "fields": []},
                quick_actions=[{"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True}],
                extra_data=ctl_res,
                slots=slots,
            )

    try:
        ov = soil_svc.soil_overview(
            db,
            zone_code=zone_hint,
            date_from=date_from,
            date_to=date_to,
            lang=lang,
        )
    except Exception:
        return _pack(
            reply=_loc(
                lang,
                "لم يتم العثور على سجل تحاليل تربة حتى الآن.",
                "Aucune donnée d’analyse de sol disponible pour le moment.",
                "No soil analysis data available yet.",
            ),
            domain="soil",
            operation=op,
            lang=lang,
            win=win,
            card={
                "badge": badge,
                "title": _loc(lang, "تحاليل التربة", "Analyses du sol", "Soil Analyses"),
                "subtitle": p_lbl,
                "summary": _loc(lang, "سجّل أول تحليل من صفحة تحاليل التربة.", "Enregistrez un premier relevé dans Analyses du sol.", "Record your first reading in Soil analyses."),
                "fields": [],
            },
            quick_actions=[
                {"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True},
            ],
            slots=slots,
        )

    readings = ov.get("readings") or []
    latest = ov.get("latest")
    diag = ov.get("diagnostics") or {}

    if not readings:
        empty_reply = _loc(
            lang,
            "لا توجد قراءات مسجلة للتربة مطابقة لهذا الفلتر. يمكنك إضافة قراءة يدوية أو استيراد بيانات الحساسات من صفحة تحاليل التربة.",
            "Aucun relevé de sol enregistré pour cette sélection. Ajoutez une analyse ou importez vos capteurs depuis Analyses du sol.",
            "No soil readings recorded for this selection. Add a reading or import sensor data from the Soil analyses page.",
        )
        return _pack(
            reply=empty_reply,
            domain="soil",
            operation=op,
            lang=lang,
            win=win,
            card={
                "badge": badge,
                "title": _loc(lang, "تحاليل التربة", "Analyses du sol", "Soil Analyses"),
                "subtitle": zone_hint or p_lbl,
                "summary": empty_reply,
                "fields": [
                    {"label": _loc(lang, "إجمالي القراءات", "Total relevés", "Total readings"), "value": str(ov.get("summary", {}).get("total_readings") or 0)},
                ],
            },
            quick_actions=[
                {"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True},
            ],
            slots=slots,
        )

    # 1. Markdown lab report request -> generate & save to AI Office
    if _REPORT_RE.search(raw_msg):
        rep = soil_svc.generate_soil_lab_report(
            db,
            zone_code=zone_hint,
            lang=lang,
            save_to_office=True,
        )
        fname = rep.get("filename") or "soil_lab.md"
        score_txt = f"{diag.get('score')}/100" if diag.get("score") is not None else "—"
        reply = _loc(
            lang,
            f"تم إنشاء تقرير مخبر التربة وحفظه في AI Office باسم «{fname}» (التقييم: {score_txt}).",
            f"Rapport laboratoire du sol généré et enregistré dans AI Office : « {fname} » (score : {score_txt}).",
            f"Soil lab report generated and saved to AI Office: '{fname}' (score: {score_txt}).",
        )
        comp = rep.get("comparison") or {}
        comp_rows = [
            [
                d["label"],
                f"{_fmt(d['before'], 2)} {d['unit']}" if d["before"] is not None else "—",
                f"{_fmt(d['after'], 2)} {d['unit']}" if d["after"] is not None else "—",
                f"{d['delta']:+.2f}" if d["delta"] is not None else "—",
                d["trend"],
            ]
            for d in (comp.get("deltas") or [])
        ]
        tables = []
        if comp_rows:
            tables.append({
                "title": _loc(lang, "مقارنة قبل / بعد المضمنة", "Comparaison Avant / Après incluse", "Included Before / After Comparison"),
                "columns": [
                    _loc(lang, "المؤشر", "Paramètre", "Metric"),
                    _loc(lang, "قبل", "Avant", "Before"),
                    _loc(lang, "بعد", "Après", "After"),
                    _loc(lang, "الفرق", "Variation", "Delta"),
                    _loc(lang, "الاتجاه", "Tendance", "Trend"),
                ],
                "rows": comp_rows,
            })
        return _pack(
            reply=reply,
            domain="soil",
            operation="report",
            lang=lang,
            win=win,
            card={
                "badge": badge,
                "title": rep.get("title") or _loc(lang, "تقرير التربة", "Rapport du sol", "Soil Report"),
                "subtitle": fname,
                "summary": str(diag.get("summary") or reply),
                "fields": [
                    {"label": _loc(lang, "الملف", "Fichier", "File"), "value": fname},
                    {"label": _loc(lang, "التقييم", "Score", "Score"), "value": score_txt},
                    {"label": _loc(lang, "توصيات", "Besoins", "Needs"), "value": str(len(diag.get("needs") or []))},
                ],
            },
            tables=tables,
            quick_actions=[
                {"label": _loc(lang, "فتح AI Office", "Ouvrir AI Office", "Open AI Office"), "kind": "nav", "target": "#/office", "primary": True},
                {"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": False},
            ],
            extra_data={"office_file": rep.get("office_file"), "report_filename": fname},
            slots=slots,
        )

    # 2. Before / After Comparison mode
    if op == "compare" or _COMPARE_KW_RE.search(raw_msg):
        comp = soil_svc.compare_soil_readings(
            db,
            zone_code=zone_hint,
            before_date=win["prev_end_iso"] if explicit_period else "",
            after_date=win["end_iso"] if explicit_period else "",
            lang=lang,
        )
        if not comp.get("ok"):
            comp = ov.get("default_compare") or comp
        if comp.get("ok"):
            deltas = comp.get("deltas") or []
            b_row = comp["before"]
            a_row = comp["after"]
            rows = [
                [
                    d["label"],
                    f"{_fmt(d['before'], 2)} {d['unit']}" if d["before"] is not None else "—",
                    f"{_fmt(d['after'], 2)} {d['unit']}" if d["after"] is not None else "—",
                    f"{d['delta']:+.2f} {d['unit']}" if d["delta"] is not None else "—",
                    d["trend"],
                ]
                for d in deltas
            ]
            # Comparable range metrics for grouped bars chart (scaled to readable display)
            bar_keys = ("nitrogen_ppm", "phosphorus_ppm", "potassium_ppm", "vwc_pct", "soil_temp_c")
            chart_items = []
            for d in deltas:
                if d["key"] in bar_keys and (d["before"] is not None or d["after"] is not None):
                    chart_items.append({
                        "label": d["short"],
                        "values": [round(float(d["before"] or 0.0), 1), round(float(d["after"] or 0.0), 1)],
                    })
            chart = {
                "kind": "bars",
                "mode": "grouped",
                "title": _loc(lang, "مقارنة التربة قبل وبعد", "Comparaison Avant / Après du sol", "Soil Before vs After Comparison"),
                "subtitle": f"{str(b_row['reading_at'])[:10]} → {str(a_row['reading_at'])[:10]}",
                "colors": ["#94a3b8", "#16a34a"],
                "seriesLabels": [_loc(lang, "قبل", "Avant", "Before"), _loc(lang, "بعد", "Après", "After")],
                "items": chart_items,
            } if chart_items else None
            score_b = comp.get("score_before")
            score_a = comp.get("score_after")
            s_delta = comp.get("score_delta")
            reply = str(comp.get("summary") or "")
            return _pack(
                reply=reply,
                domain="soil",
                operation="compare",
                lang=lang,
                win=win,
                card={
                    "badge": badge,
                    "title": _loc(lang, "مقارنة التربة قبل / بعد", "Comparaison Avant / Après", "Before / After Comparison"),
                    "subtitle": f"{b_row['zone_code']} · {str(b_row['reading_at'])[:10]} vs {str(a_row['reading_at'])[:10]}",
                    "summary": reply,
                    "fields": [
                        {"label": _loc(lang, "التقييم قبل", "Score avant", "Score before"), "value": f"{score_b}/100" if score_b is not None else "—"},
                        {"label": _loc(lang, "التقييم بعد", "Score après", "Score after"), "value": f"{score_a}/100" if score_a is not None else "—"},
                        {"label": _loc(lang, "التغير", "Écart score", "Score delta"), "value": f"{s_delta:+.1f}" if s_delta is not None else "—"},
                        {"label": _loc(lang, "مؤشرات محسّنة", "Améliorations", "Improved"), "value": str(comp.get("improved_count") or 0)},
                    ],
                },
                chart=chart,
                tables=[{
                    "title": _loc(lang, "تفاصيل الفروقات", "Détail des variations", "Parameter Deltas"),
                    "columns": [
                        _loc(lang, "المؤشر", "Paramètre", "Metric"),
                        _loc(lang, "قبل", "Avant", "Before"),
                        _loc(lang, "بعد", "Après", "After"),
                        _loc(lang, "الفرق", "Variation", "Delta"),
                        _loc(lang, "التقييم", "Tendance", "Trend"),
                    ],
                    "rows": rows,
                }],
                quick_actions=[
                    {"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True},
                    {"label": _loc(lang, "إنشاء تقرير .md", "Générer rapport .md", "Generate .md Report"), "kind": "ask", "target": _loc(lang, "أنشئ تقرير تحليل التربة .md", "Génère un rapport d'analyse du sol en .md", "Generate a soil analysis .md report")},
                ],
                extra_data={"comparison": comp},
                slots=slots,
            )

    # 3. Overview / Suitability / Trend
    chem = diag.get("chemical") or []
    phys = diag.get("physical") or []
    good_for = diag.get("good_for") or []
    bad_for = diag.get("bad_for") or []
    needs = diag.get("needs") or []

    if _SUITABILITY_RE.search(raw_msg):
        g_txt = ", ".join(good_for[:3])
        b_txt = ", ".join(bad_for[:2])
        n_txt = ", ".join(needs[:3]) if needs else _loc(lang, "لا توجد تدخلات عاجلة", "Aucun apport urgent", "No urgent intervention")
        reply = _loc(
            lang,
            f"تشخيص صلاحية التربة ({latest['zone_code']} — {diag.get('score')}/100): مناسبة لـ [{g_txt}]. محاذير: [{b_txt}]. ما تحتاجه التربة: {n_txt}.",
            f"Aptitude du sol ({latest['zone_code']} — {diag.get('score')}/100) : adaptée pour [{g_txt}]. Limites : [{b_txt}]. Besoins : {n_txt}.",
            f"Soil suitability ({latest['zone_code']} — {diag.get('score')}/100): good for [{g_txt}]. Risks: [{b_txt}]. Soil needs: {n_txt}.",
        )
    else:
        reply = str(diag.get("summary") or "")

    param_rows = [
        [
            _loc(lang, "كيميائي", "Chimique", "Chemical"),
            m["label"],
            f"{_fmt(m['value'], 2)} {m['unit']}" if m["value"] is not None else "—",
            f"{m['opt_min']}–{m['opt_max']} {m['unit']}",
            m["status_label"],
        ]
        for m in chem
    ] + [
        [
            _loc(lang, "فيزيائي", "Physique", "Physical"),
            m["label"],
            f"{_fmt(m['value'], 2)} {m['unit']}" if m["value"] is not None else "—",
            f"{m['opt_min']}–{m['opt_max']} {m['unit']}",
            m["status_label"],
        ]
        for m in phys
    ]

    suit_rows = (
        [[_loc(lang, "مناسبة لـ", "Adaptée pour", "Good for"), x] for x in good_for]
        + [[_loc(lang, "غير مناسبة / محاذير", "Déconseillée / risques", "Bad for / risks"), x] for x in bad_for]
        + [[_loc(lang, "احتياجات التربة", "Besoins du sol", "Soil needs"), x] for x in needs]
    )

    # Trend chart: choose primary populated series (VWC or Nitrogen or pH)
    trend_map = ov.get("trend_series") or {}
    chosen_spec = None
    for spec in soil_svc.ALL_SOIL_METRICS:
        if len(trend_map.get(spec["key"]) or []) >= 2:
            chosen_spec = spec
            break
    chart = None
    if chosen_spec is not None:
        pts = trend_map[chosen_spec["key"]][-24:]
        chart = {
            "kind": "line",
            "title": f"{soil_svc._metric_label(chosen_spec, lang)} ({chosen_spec['unit']})",
            "unit": chosen_spec["unit"],
            "color": chosen_spec["color"],
            "points": [
                {"label": str(p["reading_at"])[5:10], "day": str(p["reading_at"])[:16].replace("T", " "), "value": p["value"]}
                for p in pts
            ],
        }

    score_val = diag.get("score")
    fields = [
        {"label": _loc(lang, "المنطقة", "Zone", "Zone"), "value": str(latest.get("zone_code") or "—")},
        {"label": _loc(lang, "تقييم التربة", "Score sol", "Soil score"), "value": f"{score_val}/100 ({diag.get('grade_label')})" if score_val is not None else "—"},
        {"label": "N / P / K (ppm)", "value": f"{_fmt(latest.get('nitrogen_ppm'), 0)} / {_fmt(latest.get('phosphorus_ppm'), 0)} / {_fmt(latest.get('potassium_ppm'), 0)}"},
        {"label": "pH · EC · VWC%", "value": f"{_fmt(latest.get('ph'), 2)} · {_fmt(latest.get('ec_ds_m'), 2)} dS/m · {_fmt(latest.get('vwc_pct'), 1)}%"},
    ]

    return _pack(
        reply=reply,
        domain="soil",
        operation=op,
        lang=lang,
        win=win,
        card={
            "badge": badge,
            "title": _loc(lang, "تشخيص مخبر التربة", "Diagnostic laboratoire du sol", "Soil Laboratory Diagnosis"),
            "subtitle": f"{latest.get('zone_code')} · {str(latest.get('reading_at') or '')[:16].replace('T', ' ')}",
            "summary": reply,
            "fields": fields,
        },
        chart=chart,
        tables=[
            {
                "title": _loc(lang, "العناصر الكيميائية والفيزيائية", "Paramètres chimiques et physiques", "Chemical & Physical Metrics"),
                "columns": [
                    _loc(lang, "المجموعة", "Groupe", "Group"),
                    _loc(lang, "المؤشر", "Paramètre", "Metric"),
                    _loc(lang, "القيمة", "Valeur", "Value"),
                    _loc(lang, "النطاق المثالي", "Cible", "Target"),
                    _loc(lang, "الحالة", "Statut", "Status"),
                ],
                "rows": param_rows,
            },
            {
                "title": _loc(lang, "الصلاحية والاحتياجات", "Aptitude & besoins", "Suitability & Needs"),
                "columns": [
                    _loc(lang, "التصنيف", "Catégorie", "Category"),
                    _loc(lang, "التوصية", "Détail", "Detail"),
                ],
                "rows": suit_rows,
            },
        ],
        quick_actions=[
            {"label": _loc(lang, "فتح تحاليل التربة", "Ouvrir Analyses du sol", "Open Soil Analyses"), "kind": "nav", "target": "#/soil", "primary": True},
            {"label": _loc(lang, "مقارنة قبل / بعد", "Comparer Avant / Après", "Compare Before / After"), "kind": "ask", "target": _loc(lang, "قارن تحاليل التربة قبل وبعد", "Comparer les analyses de sol avant et après", "Compare soil analyses before and after")},
            {"label": _loc(lang, "إنشاء تقرير .md", "Générer rapport .md", "Generate .md Report"), "kind": "ask", "target": _loc(lang, "أنشئ تقرير تحليل التربة .md", "Génère un rapport d'analyse du sol en .md", "Generate a soil analysis .md report")},
        ],
        extra_data={"diagnostics": diag, "soil_summary": ov.get("summary")},
        slots=slots,
    )
