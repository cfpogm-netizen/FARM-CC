"""Filtered existence / count response formatting."""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Callable

from ._common import _loc
from .queries import (
    _vaccines_due,
    query_cows_table,
)

def _format_filtered_existence_or_count(
    frame: dict[str, Any],
    *,
    db: Any,
    today: date,
    lang: str,
    entities: dict[str, Any],
) -> dict[str, Any] | None:
    """Answer existence/count questions over pregnant/dry/open/lactating/low_milk/alerts/tasks/vaccines."""
    if db is None:
        return None
    filters = frame["filters"]
    etype = frame["entity_type"]
    act = frame["speech_act"]

    # Vaccines existence/count
    if etype == "vaccines":
        vaccines = _vaccines_due(db, today, horizon_days=30)
        if not vaccines:
            try:
                end_iso = (today + timedelta(days=30)).isoformat()
                for t in db.rows("care_tasks"):
                    if t.get("completed"):
                        continue
                    blob = f"{t.get('title') or ''} {t.get('details') or ''}".lower()
                    dd = str(t.get("due_date") or "")[:10]
                    if any(w in blob for w in ("vaccin", "تطعيم", "لقاح")) and (not dd or dd <= end_iso):
                        vaccines.append({
                            "title": t.get("title") or "Vaccination",
                            "campaign_type": t.get("details") or "Vaccination",
                            "campaign_date": dd or "—",
                        })
            except Exception:
                pass
        n = len(vaccines)
        if n == 0:
            reply = _loc(
                lang,
                "لا توجد حملات تطعيم مبرمجة خلال الـ 30 يومًا القادمة.",
                "Aucune campagne de vaccination n'est programmée dans les 30 prochains jours.",
                "There are no vaccination campaigns scheduled in the next 30 days.",
            )
            tables = []
        else:
            lead = _loc(
                lang,
                f"نعم، توجد {n} حملة/موعد تطعيم مبرمج خلال الـ 30 يومًا القادمة:",
                f"Oui, {n} campagne(s) de vaccination sont prévues dans les 30 prochains jours :",
                f"Yes, {n} vaccination campaign(s) are scheduled in the next 30 days:",
            )
            bullets = "\n".join(f"• {v.get('title') or v.get('campaign_type') or '—'} ({v.get('campaign_date') or '—'})" for v in vaccines[:6])
            reply = f"{lead}\n{bullets}"
            tables = [{
                "title": _loc(lang, "التطعيمات", "Vaccinations", "Vaccinations"),
                "columns": [_loc(lang, "العنوان", "Titre", "Title"), _loc(lang, "النوع", "Type", "Type"), _loc(lang, "التاريخ", "Date", "Date")],
                "rows": [[v.get("title") or "—", v.get("campaign_type") or "—", v.get("campaign_date") or "—"] for v in vaccines],
            }]
        return {
            "reply": reply,
            "action": "cow_health_report",
            "data": {
                "status": "ok", "intent": "cow_health_report", "group": "herd",
                "vaccine_due": n, "tables": tables, "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح الصحة", "Ouvrir Santé", "Open Health"), "kind": "nav", "target": "#/health", "primary": True}],
            },
            "confidence": 0.94,
        }

    # Tasks existence/count/list
    if etype == "tasks":
        try:
            open_tasks = [t for t in db.rows("care_tasks") if not t.get("completed")]
        except Exception:
            open_tasks = []
        n = len(open_tasks)
        if n == 0:
            reply = _loc(
                lang,
                "لا توجد مهام رعاية مفتوحة حاليًا — كل المهام مكتملة.",
                "Aucune tâche de suivi ouverte actuellement — tout est à jour.",
                "There are no open care tasks right now — everything is up to date.",
            )
            tables = []
        else:
            lead = _loc(
                lang,
                f"نعم، توجد {n} مهمة رعاية مفتوحة حاليًا:",
                f"Oui, il y a actuellement {n} tâche(s) de suivi ouverte(s) :",
                f"Yes, there are currently {n} open care task(s):",
            )
            bullets = "\n".join(f"• {t.get('title') or '—'} ({t.get('due_date') or '—'})" for t in open_tasks[:6])
            reply = f"{lead}\n{bullets}"
            tables = [{
                "title": _loc(lang, "المهام المفتوحة", "Tâches ouvertes", "Open Tasks"),
                "columns": [_loc(lang, "المهمة", "Tâche", "Task"), _loc(lang, "الموعد", "Échéance", "Due"), _loc(lang, "التفاصيل", "Détails", "Details")],
                "rows": [[t.get("title") or "—", t.get("due_date") or "—", t.get("details") or "—"] for t in open_tasks],
            }]
        return {
            "reply": reply,
            "action": "get_urgent_alerts",
            "data": {
                "status": "ok", "intent": "urgent_alerts", "group": "herd",
                "open_tasks": open_tasks, "tasks_count": n, "tables": tables, "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح التنبيهات", "Ouvrir Alertes", "Open Alerts"), "kind": "nav", "target": "#/alerts", "primary": True}],
            },
            "confidence": 0.94,
        }

    # Alerts existence/count/list
    if etype == "alerts" or "urgent" in filters:
        try:
            from asstant import farm_actions
        except ImportError:  # standalone mode (``asstant/`` on sys.path)
            import farm_actions
        meta = {"action_id": "get_urgent_alerts", "templates": {
            "ok": {
                "ar": "نعم، توجد تنبيهات عاجلة اليوم ({today}):\n• ولادات قريبة: {calving_count} | للتجفيف: {dry_count} | تلقيح/تشخيص: {repro_count}\n• حليب قيد الانتظار: {withdrawals_count}\n• مهام متابعة مستحقة: {tasks_count}",
                "fr": "Oui, il y a des alertes urgentes aujourd'hui ({today}) :\n• Vêlages proches : {calving_count} | À tarir : {dry_count} | IA / Diagnostic : {repro_count}\n• Attentes lait : {withdrawals_count}\n• Tâches dues : {tasks_count}",
                "en": "Yes, there are urgent alerts today ({today}):\n• Calving soon: {calving_count} | Dry-off due: {dry_count} | Repro checks: {repro_count}\n• Milk withdrawals: {withdrawals_count}\n• Due tasks: {tasks_count}",
            },
            "clear": {
                "ar": "لا، كل شيء محدّث اليوم ({today}): لا توجد تنبيهات عاجلة ولا حليب قيد الانتظار ولا مهام مستحقة.",
                "fr": "Non, tout est à jour aujourd'hui ({today}) : aucune alerte urgente ni attente lait.",
                "en": "No, everything is up to date today ({today}): there are no urgent alerts, milk withdrawals, or due tasks.",
            },
        }}
        reply, data = farm_actions.get_urgent_alerts(entities, meta, {"db": db, "today": today, "lang": lang})
        return {
            "reply": reply,
            "action": "get_urgent_alerts",
            "data": {**data, "intent": "urgent_alerts", "group": "herd", "entities": entities, "lang": lang},
            "confidence": 0.95,
        }

    # Filtered cow existence/count (pregnant / dry / open / lactating / low_milk)
    if filters and any(f in {"pregnant", "dry", "open", "lactating", "low_milk"} for f in filters):
        res = query_cows_table(db, today, filters=filters, limit=frame["limit"], lang=lang)
        rows = res["rows"]
        total_cows = res["total_cows"]
        n = res["matched_total"]
        pct = round((n / total_cows * 100.0), 1) if total_cows else 0.0
        labels = {
            "pregnant": _loc(lang, "حامل", "gestantes", "pregnant"),
            "dry": _loc(lang, "جافة", "taries", "dry"),
            "open": _loc(lang, "مفتوحة", "ouvertes", "open"),
            "lactating": _loc(lang, "حلوب", "lactantes", "lactating"),
            "low_milk": _loc(lang, "منخفضة الإنتاج (<12 ل)", "à faible production (<12 L)", "low-yield (<12 L)"),
        }
        desc = " / ".join(labels[f] for f in filters if f in labels)
        if n == 0:
            reply = _loc(
                lang,
                f"لا، لا توجد أي بقرة {desc} حاليًا من أصل {total_cows} بقرة مسجّلة.",
                f"Non, il n'y a aucune vache {desc} actuellement sur {total_cows} vaches enregistrées.",
                f"No, there are currently 0 {desc} cows out of {total_cows} registered.",
            )
            tables = []
        else:
            if act == "count":
                reply = _loc(
                    lang,
                    f"يوجد حاليًا {n} بقرة {desc} من أصل {total_cows} بقرة ({pct}%).",
                    f"Il y a actuellement {n} vache(s) {desc} sur {total_cows} ({pct} %).",
                    f"There are currently {n} {desc} cow(s) out of {total_cows} ({pct}%).",
                )
            else:
                reply = _loc(
                    lang,
                    f"نعم، توجد {n} بقرة {desc} من أصل {total_cows} بقرة ({pct}%).",
                    f"Oui, il y a {n} vache(s) {desc} sur {total_cows} ({pct} %).",
                    f"Yes, there are {n} {desc} cow(s) out of {total_cows} ({pct}%).",
                )
            cols = [
                _loc(lang, "رقم البقرة", "N°", "Tag"),
                _loc(lang, "المجموعة", "Groupe", "Group"),
                _loc(lang, "المرحلة", "Phase", "Phase"),
                _loc(lang, "متوسط الحليب (7ي)", "Lait moy. (7j)", "Milk avg (7d)"),
                _loc(lang, "الحالة الصحية", "Santé", "Health"),
            ]
            trows = [[r["number"], r["group"], r["phase_label"], r["avg_milk"], r["health"]] for r in rows[:25]]
            tables = [{"title": _loc(lang, f"الأبقار {desc} ({n})", f"Vaches {desc} ({n})", f"{desc.title()} Cows ({n})"), "columns": cols, "rows": trows}]

        return {
            "reply": reply,
            "action": "list_herd_table",
            "data": {
                "status": "ok", "intent": "list_herd_table", "group": "herd",
                "cows_list": rows, "active_cows": [r["number"] for r in rows],
                "cows_count": n, "total_cows": total_cows,
                "mentioned_counts": {"cows": n}, "tables": tables,
                "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            },
            "confidence": 0.95,
        }

    # Bulls (adult breeding males) existence/count — check animals table; dairy herds with 0 bulls get direct negative reply
    if etype == "bulls" and act in {"count", "existence", "table_list"}:
        bull_count = 0
        try:
            for a in db.rows("animals"):
                sex_s = str(a.get("sex") or "").strip().lower()
                cat_s = str(a.get("current_category_code") or "").strip().lower()
                st_s = str(a.get("status") or "").strip().lower()
                if sex_s in {"m", "male", "mâle"} and any(
                    k in f"{cat_s} {st_s}" for k in ("bull", "taureau", "repro", "فحل", "ثور")
                ):
                    bull_count += 1
        except Exception:
            bull_count = 0
        if bull_count == 0:
            reply = _loc(
                lang,
                "لا، لا يوجد أي ثور في المزرعة (0 ثور مسجّل).",
                "Non, il n'y a aucun taureau dans la ferme (0 taureau enregistré).",
                "No, there are no bulls on the farm (0 registered bulls).",
            )
        else:
            reply = _loc(
                lang,
                f"يوجد حاليًا {bull_count} ثورًا مسجّلًا في المزرعة.",
                f"Il y a actuellement {bull_count} taureau(x) enregistré(s) dans la ferme.",
                f"There are currently {bull_count} registered bull(s) on the farm.",
            )
        return {
            "reply": reply,
            "action": "query_herd_count",
            "data": {
                "status": "ok", "intent": "herd_summary", "group": "herd",
                "bulls": bull_count, "mentioned_counts": {"bulls": bull_count},
                "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            },
            "confidence": 0.96,
        }

    # Multi-species count/existence — check live species_animals table when available (returns 0 if empty)
    if (
        etype
        and etype.startswith("species:")
        and act in {"count", "existence", "table_list"}
        and not frame.get("has_health_terms")
        and not frame.get("has_clinical_symptoms")
    ):
        sp = etype.split(":", 1)[1]
        sp_to_code = {
            "sheep": "sheep",
            "camel": "camels",
            "poultry": "chicken",
            "turkey": "turkey",
            "pigeon": "pigeons",
            "fish": "fish",
        }
        db_code = sp_to_code.get(sp)
        sp_count = 0
        if db_code:
            try:
                row = db.con.execute(
                    "SELECT COALESCE(SUM(count), 0) AS total FROM species_animals "
                    "WHERE LOWER(animal_type_code)=LOWER(?) AND COALESCE(status,'active')!='inactive'",
                    (db_code,),
                ).fetchone()
                sp_count = int((row["total"] if isinstance(row, dict) or hasattr(row, "keys") else row[0]) or 0) if row else 0
            except Exception:
                sp_count = 0
        sp_labels = {
            "sheep": ("أغنام", "moutons", "sheep"),
            "goat": ("ماعز", "chèvres", "goats"),
            "camel": ("إبل", "chameaux", "camels"),
            "horse": ("خيول", "chevaux", "horses"),
            "poultry": ("دواجن", "volailles", "poultry"),
            "turkey": ("ديك رومي", "dindes", "turkeys"),
            "pigeon": ("حمام", "pigeons", "pigeons"),
            "fish": ("أسماك", "poissons", "fish"),
        }
        ar_n, fr_n, en_n = sp_labels.get(sp, (sp, sp, sp))
        if sp_count > 0:
            reply = _loc(
                lang,
                f"يوجد حاليًا {sp_count} من {ar_n} مسجلة في المزرعة.",
                f"Il y a actuellement {sp_count} {fr_n} enregistré(s) dans la ferme.",
                f"There are currently {sp_count} {en_n} registered on the farm.",
            )
        else:
            reply = _loc(
                lang,
                f"لا، لا توجد أي {ar_n} في المزرعة (0 مسجّل).",
                f"Non, il n'y a aucun élevage de {fr_n} dans la ferme (0 enregistré).",
                f"No, there are no {en_n} on the farm (0 registered).",
            )
        return {
            "reply": reply,
            "action": "query_herd_count",
            "data": {
                "status": "ok", "intent": "herd_summary", "group": "herd",
                sp: sp_count, "mentioned_counts": {sp: sp_count},
                "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            },
            "confidence": 0.96,
        }

    # Single-category heifers count/existence ("هل يوجد عجلات في المزرعة", "combien de génisses")
    if not filters and etype == "heifers" and act in {"count", "existence"}:
        try:
            heifers = db.rows("heifers")
        except Exception:
            heifers = []
        n = len(heifers)
        if n == 0:
            reply = _loc(
                lang,
                "لا، لا توجد أي عجلة في المزرعة حاليًا (0 عجلة).",
                "Non, il n'y a aucune génisse dans la ferme actuellement (0 génisse).",
                "No, there are currently 0 heifers on the farm.",
            )
        elif act == "existence":
            reply = _loc(
                lang,
                f"نعم، توجد {n} عجلات في المزرعة حاليًا.",
                f"Oui, il y a actuellement {n} génisse(s) dans la ferme.",
                f"Yes, there are currently {n} heifer(s) on the farm.",
            )
        else:
            reply = _loc(
                lang,
                f"يوجد حاليًا {n} عجلات في المزرعة.",
                f"Il y a actuellement {n} génisse(s) dans la ferme.",
                f"There are currently {n} heifer(s) on the farm.",
            )
        return {
            "reply": reply,
            "action": "query_herd_count",
            "data": {
                "status": "ok", "intent": "herd_summary", "group": "herd",
                "heifers": n, "mentioned_counts": {"heifers": n},
                "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            },
            "confidence": 0.95,
        }

    # Single-category calves count/existence ("هل يوجد عجول", "كم عجل عندنا")
    if not filters and etype == "calves" and act in {"count", "existence"}:
        try:
            calves = db.rows("calves")
        except Exception:
            calves = []
        n = len(calves)
        if n == 0:
            reply = _loc(
                lang,
                "لا، لا يوجد أي عجل في المزرعة حاليًا (0 عجل).",
                "Non, il n'y a aucun veau dans la ferme actuellement (0 veau).",
                "No, there are currently 0 calves on the farm.",
            )
        elif act == "existence":
            reply = _loc(
                lang,
                f"نعم، يوجد {n} عجلًا في المزرعة حاليًا.",
                f"Oui, il y a actuellement {n} veau(x) dans la ferme.",
                f"Yes, there are currently {n} calf/calves on the farm.",
            )
        else:
            reply = _loc(
                lang,
                f"يوجد حاليًا {n} عجلًا في المزرعة.",
                f"Il y a actuellement {n} veau(x) dans la ferme.",
                f"There are currently {n} calf/calves on the farm.",
            )
        return {
            "reply": reply,
            "action": "query_herd_count",
            "data": {
                "status": "ok", "intent": "herd_summary", "group": "herd",
                "calves": n, "mentioned_counts": {"calves": n},
                "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            },
            "confidence": 0.95,
        }

    # General cow/herd count ("كم بقرة في المزرعة", "how many cows do we have",
    # "combien de vaches au total").  Filtered counts are handled above; this is
    # the unfiltered total so a plain "how many cows" never falls into did_you_mean.
    if not filters and etype in {"cows", "herd"} and act in {"count", "existence"}:
        try:
            cows = db.rows("cows")
        except Exception:
            cows = []
        n = len(cows)
        if n == 0:
            reply = _loc(
                lang,
                "لا، لا توجد أي بقرة مسجّلة في المزرعة حاليًا (0 بقرة).",
                "Non, il n'y a aucune vache enregistrée dans la ferme actuellement (0 vache).",
                "No, there are currently 0 registered cows on the farm.",
            )
        elif act == "existence":
            reply = _loc(
                lang,
                f"نعم، يوجد حاليًا {n} بقرة في المزرعة.",
                f"Oui, il y a actuellement {n} vache(s) dans la ferme.",
                f"Yes, there are currently {n} cow(s) in the farm.",
            )
        else:
            reply = _loc(
                lang,
                f"يوجد حاليًا {n} بقرة في المزرعة.",
                f"Il y a actuellement {n} vache(s) dans la ferme.",
                f"There are currently {n} cow(s) in the farm.",
            )
        return {
            "reply": reply,
            "action": "calc_herd_summary",
            "data": {
                "status": "ok", "intent": "herd_summary", "group": "herd",
                "cows": n, "total_cows": n, "mentioned_counts": {"cows": n},
                "entities": entities, "lang": lang,
                "quick_actions": [{"label": _loc(lang, "فتح القطيع", "Ouvrir Troupeau", "Open Herd"), "kind": "nav", "target": "#/herd", "primary": True}],
            },
            "confidence": 0.95,
        }

    return None
