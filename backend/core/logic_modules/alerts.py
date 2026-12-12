"""Moteur de détection et tableau des alertes troupeau & reproduction."""
from __future__ import annotations

import calendar
import math
import re
import unicodedata
from datetime import date, datetime, timedelta
from statistics import mean

from backend.code_preload.default_values import (
    COW_SETTINGS_DEFAULTS,
    GLOBAL_APP_DEFAULTS,
    IA_KEYS,
    PHASE_SHARE_TOLERANCE_PCT,
    RACES,
)

from .herd import _d, _fmt, _cow_last_ia, calf_status, cow_status, fmt_date, heifer_status, pregnancy_result_positive


ALERT_CATEGORIES = [
    {"id": "ia", "title": "Alerte insémination", "kind": "cow", "alert": "ALERTE INSÉMINATION", "severity": "danger", "color": "#d64545"},
    {"id": "ia_repeat", "title": "4+ inséminations sans gestation", "kind": "cow", "alert": "ALERTE 4 INSÉMINATIONS", "severity": "danger", "color": "#d64545"},
    {"id": "dg", "title": "À diagnostiquer (vaches)", "kind": "cow", "alert": "À DIAGNOSTIQUER", "severity": "warning", "color": "#e08a1e"},
    {"id": "dry", "title": "Tarissement proche", "kind": "cow", "alert": "TARISSEMENT", "severity": "warning", "color": "#e08a1e"},
    {"id": "calving", "title": "Vêlage proche", "kind": "cow", "alert": "VÊLAGE PROCHE", "severity": "danger", "color": "#d64545"},
    {"id": "heifer_ia_repeat", "title": "Génisses : 4+ inséminations sans gestation", "kind": "heifer", "alert": "ALERTE 4 INSÉMINATIONS", "severity": "danger", "color": "#d64545"},
    {"id": "heifer_dg", "title": "Génisses à diagnostiquer", "kind": "heifer", "alert": "À DIAGNOSTIQUER", "severity": "warning", "color": "#e08a1e"},
    {"id": "heifer_calving", "title": "Génisses : vêlage proche", "kind": "heifer", "alert": "VÊLAGE PROCHE", "severity": "danger", "color": "#d64545"},
    {"id": "weaning", "title": "Sevrage proche (veaux)", "kind": "calf", "alert": "SEVRAGE PROCHE", "severity": "info", "color": "#2f7fc1"},
    {"id": "withdrawal", "title": "Lait à écarter", "kind": "health", "alert": "RETRAIT LAIT", "severity": "danger", "color": "#d64545"},
    {"id": "campaign", "title": "Campagnes sanitaires à venir", "kind": "campaign", "alert": "CAMPAGNE SANITAIRE", "severity": "info", "color": "#2f7fc1"},
    {"id": "return_heat", "title": "Retour en chaleur à vérifier", "kind": "reproduction", "alert": "RETOUR EN CHALEUR", "severity": "warning", "color": "#e08a1e"},
    {"id": "abortion", "title": "Avortement suspecté", "kind": "reproduction", "alert": "AVORTEMENT SUSPECTÉ", "severity": "danger", "color": "#d64545"},
    {"id": "milk_drop", "title": "Baisse soudaine de lait", "kind": "milk", "alert": "BAISSE DE LAIT", "severity": "warning", "color": "#e08a1e"},
    {"id": "tasks_due", "title": "Tâches à faire aujourd'hui", "kind": "task", "alert": "TÂCHE À FAIRE", "severity": "info", "color": "#2f7fc1"},
]


CAT_BY_ID = {c["id"]: c for c in ALERT_CATEGORIES}


_CAT_LOOKUP = {(c["kind"], c["alert"]): c for c in ALERT_CATEGORIES}


def _ia_dates(row, n):
    return [d for d in (_d(row, f"ia{i}") for i in range(1, n + 1)) if d]


def _when(days, verb="dans"):
    if days is None:
        return ""
    return f"{verb} {days} j" if days >= 0 else f"en retard de {-days} j"


def alert_entries(cows, heifers, calves, today, cfg, health_events=None, campaigns=None,
                  reproduction_events=None, cow_milk=None, tasks=None) -> list[dict]:
    """Toutes les alertes actives : une entrée par (animal, alerte), avec une clé stable.

    La clé contient la date « ancre » de l'alerte (vêlage, dernière IA, date prévue...) : une même alerte
    n'est notifiée qu'une seule fois, mais elle est renotifiée si la situation change (nouvelle IA, nouveau vêlage).
    """
    out = []

    def push(cat, number, anchor, message):
        out.append({"key": f"{cat['id']}:{number}:{anchor.isoformat() if anchor else 'x'}", "category": cat["id"],
                    "severity": cat["severity"], "number": number,
                    "title": f"{cat['title']} — {number}", "message": message})

    for c in cows:
        st = cow_status(c, today, cfg)
        n = c["number"]
        for a in st["alerts"]:
            cat = _CAT_LOOKUP[("cow", a)]
            if a == "ALERTE INSÉMINATION":
                push(cat, n, _d(c, "last_calving"), f"Vache {n} : {st['days_since_calving']} jours après vêlage, sans chaleur ni insémination.")
            elif a == "À DIAGNOSTIQUER":
                last = _cow_last_ia(c)
                push(cat, n, last, f"Vache {n} : dernière IA le {fmt_date(last)} ({(today - last).days} j) — diagnostic de gestation à faire.")
            elif a == "TARISSEMENT":
                push(cat, n, st["exp_dry"], f"Vache {n} : tarissement prévu le {fmt_date(st['exp_dry'])} ({_when(st['days_to_dry'])}).")
            elif a == "VÊLAGE PROCHE":
                push(cat, n, st["exp_calving"], f"Vache {n} : vêlage prévu le {fmt_date(st['exp_calving'])} ({_when(st['days_to_calving'])}).")
            elif a == "ALERTE 4 INSÉMINATIONS":
                last = _cow_last_ia(c)
                push(cat, n, last, f"Vache {n} : {st['n_ia']} inséminations sans gestation — consulter le vétérinaire ou changer la paillette.")
    for h in heifers:
        st = heifer_status(h, today, cfg)
        n = h["number"]
        h_ias = list(h.get("_cycle_ia_dates") or []) or _ia_dates(h, 5)
        for a in st["alerts"]:
            cat = _CAT_LOOKUP[("heifer", a)]
            if a == "À DIAGNOSTIQUER":
                last = max(h_ias)
                push(cat, n, last, f"Génisse {n} : dernière IA le {fmt_date(last)} ({(today - last).days} j) — diagnostic à faire.")
            elif a == "ALERTE 4 INSÉMINATIONS":
                last = max(h_ias, default=None)
                push(cat, n, last, f"Génisse {n} : {st['n_ia']} inséminations sans gestation — consulter le vétérinaire ou changer la paillette.")
            else:
                push(cat, n, st["exp_calving"], f"Génisse {n} : vêlage prévu le {fmt_date(st['exp_calving'])} ({_when((st['exp_calving'] - today).days)}).")
    for v in calves:
        st = calf_status(v, today, cfg)
        for a in st["alerts"]:
            push(_CAT_LOOKUP[("calf", a)], v["number"], st["weaning_date"],
                 f"Veau {v['number']} : sevrage prévu le {fmt_date(st['weaning_date'])} ({_when(st['days_to_weaning'])}).")
    for event in health_events or []:
        start, end = _d(event, "event_date"), _d(event, "withdrawal_until")
        if not start or not end or not (start <= today <= end):
            continue
        cat = CAT_BY_ID["withdrawal"]
        number = event.get("animal_number") or f"{event['animal_type']} #{event['animal_id']}"
        push(cat, number, end,
             f"Lait de {number} à écarter jusqu'au {fmt_date(end)} (événement du {fmt_date(start)}).")
        out[-1]["key"] = f"withdrawal:{event['id']}:{end.isoformat()}"
    for campaign in campaigns or []:
        day = _d(campaign, "campaign_date")
        if not day or not (today <= day <= today + timedelta(days=30)):
            continue
        cat = CAT_BY_ID["campaign"]
        push(cat, campaign["title"], day,
             f"{campaign.get('campaign_type', 'Campagne')} : {campaign['title']} le {fmt_date(day)} ({_when((day - today).days)}).")
        out[-1]["key"] = f"campaign:{campaign['id']}:{day.isoformat()}"
    animal_numbers = {
        (kind, animal["id"]): animal["number"]
        for kind, animals in (("cow", cows), ("heifer", heifers))
        for animal in animals if animal.get("id") is not None
    }
    breeding = [event for event in reproduction_events or [] if event.get("event_type") == "insemination"]
    heat_dates = [event for event in reproduction_events or [] if event.get("event_type") == "heat"]
    for ia in breeding:
        ia_day = _d(ia, "event_date")
        if not ia_day:
            continue
        pending = [heat for heat in heat_dates if heat.get("animal_type") == ia.get("animal_type")
                   and heat.get("animal_id") == ia.get("animal_id")
                   and (heat_day := _d(heat, "event_date")) is not None
                   and ia_day < heat_day <= today]
        confirmed = any(event.get("animal_type") == ia.get("animal_type")
                        and event.get("animal_id") == ia.get("animal_id")
                        and event.get("event_type") == "pregnancy_check"
                        and (check_day := _d(event, "event_date")) is not None
                        and check_day >= ia_day
                        and pregnancy_result_positive(event.get("result"))
                        for event in reproduction_events or [])
        abortion = any(event.get("animal_type") == ia.get("animal_type")
                       and event.get("animal_id") == ia.get("animal_id")
                       and event.get("event_type") == "abortion"
                       and (abortion_day := _d(event, "event_date")) is not None
                       and abortion_day >= ia_day
                       for event in reproduction_events or [])
        if pending or confirmed or abortion or not (18 <= (today - ia_day).days <= 24):
            continue
        number = animal_numbers.get((ia.get("animal_type"), ia.get("animal_id")), str(ia["animal_id"]))
        cat = CAT_BY_ID["return_heat"]
        push(cat, number, ia_day, f"Vache {number} : surveiller un retour en chaleur environ 21 jours après l'IA.")
        out[-1]["key"] = f"return_heat:{ia['animal_type']}:{ia['animal_id']}:{ia_day.isoformat()}"
    grouped_milk = {}
    for point in cow_milk or []:
        grouped_milk.setdefault(point["cow_number"], []).append(point)
    for number, readings in grouped_milk.items():
        readings.sort(key=lambda row: row["day"])
        if len(readings) < 2:
            continue
        previous, latest = readings[-2:]
        previous_day, latest_day = _d(previous, "day"), _d(latest, "day")
        old, new = float(previous["liters"]), float(latest["liters"])
        if not previous_day or not latest_day or not 1 <= (latest_day - previous_day).days <= 3 or old <= 0:
            continue
        drop = (old - new) / old
        if new >= old or drop < 0.25 or not 0 <= (today - latest_day).days <= 2:
            continue
        cat = CAT_BY_ID["milk_drop"]
        push(cat, number, latest_day,
             f"Vache {number} : production passée de {old:g} à {new:g} L ({drop:.0%} de baisse).")
        out[-1]["key"] = f"milk_drop:{number}:{latest_day.isoformat()}"
    for event in reproduction_events or []:
        if event.get("event_type") != "abortion":
            continue
        cat = CAT_BY_ID["abortion"]
        event_day = _d(event, "event_date")
        if not event_day:
            continue
        number = animal_numbers.get((event.get("animal_type"), event.get("animal_id")),
                                    str(event.get("animal_id", "")))
        push(cat, number, event_day, f"{number} : avortement suspecté le {fmt_date(event_day)}.")
        out[-1]["key"] = f"abortion:{event.get('animal_type')}:{event.get('animal_id')}:{event.get('id', event_day)}"
    for task in tasks or []:
        if task.get("completed") or not _d(task, "due_date") or _d(task, "due_date") > today:
            continue
        cat = CAT_BY_ID["tasks_due"]
        push(cat, task.get("title", "Tâche"), _d(task, "due_date"),
             f"Tâche en retard ou à faire aujourd'hui : {task['title']} ({fmt_date(_d(task, 'due_date'))}).")
        out[-1]["key"] = f"task:{task['id']}:{task['due_date']}"
    return out


def alert_table(cat_id, cows, heifers, calves, today, cfg, health_events=None, campaigns=None,
                reproduction_events=None, cow_milk=None, tasks=None):
    """(en-têtes, lignes) des animaux concernés par une catégorie d'alerte, triés par urgence."""
    cat = CAT_BY_ID[cat_id]
    rows = []                                  # (tri, [colonnes])
    if cat["kind"] == "health":
        heads = ["Animal", "Type d'événement", "Début", "Fin du retrait lait"]
        for event in health_events or []:
            start, end = _d(event, "event_date"), _d(event, "withdrawal_until")
            if start and end and start <= today <= end:
                number = event.get("animal_number") or f"{event['animal_type']} #{event['animal_id']}"
                rows.append(((end - today).days, [number, event["event_type"], fmt_date(start), fmt_date(end)]))
    elif cat["kind"] == "campaign":
        heads = ["Campagne", "Type", "Date", "Détails"]
        for campaign in campaigns or []:
            day = _d(campaign, "campaign_date")
            if day and today <= day <= today + timedelta(days=30):
                rows.append(((day - today).days, [campaign["title"], campaign["campaign_type"],
                                                  fmt_date(day), campaign.get("details") or ""]))
    elif cat["kind"] in {"reproduction", "milk", "task"}:
        heads = ["Animal / tâche", "Alerte"]
        for entry in alert_entries(cows, heifers, calves, today, cfg, health_events, campaigns,
                                   reproduction_events, cow_milk, tasks):
            if entry["category"] == cat_id:
                rows.append((entry["key"], [entry["number"], entry["message"]]))
    elif cat["kind"] == "cow":
        heads = {"ia": ["N° vache", "Race", "Dernier vêlage", "Jours depuis vêlage"],
                 "ia_repeat": ["N° vache", "Race", "Dernière IA", "Nb IA", "Action recommandée"],
                 "dg": ["N° vache", "Race", "Dernière IA", "Jours depuis l'IA", "Nb IA"],
                 "dry": ["N° vache", "Race", "IA fécondante", "Vêlage prévu", "Tarissement prévu", "Échéance"],
                 "calving": ["N° vache", "Race", "IA fécondante", "Vêlage prévu", "Échéance"]}[cat_id]
        for c in cows:
            st = cow_status(c, today, cfg)
            if cat["alert"] not in st["alerts"]:
                continue
            n, race = c["number"], c.get("race") or ""
            if cat_id == "ia":
                rows.append((-st["days_since_calving"], [n, race, fmt_date(c.get("last_calving")), str(st["days_since_calving"])]))
            elif cat_id == "ia_repeat":
                last = _cow_last_ia(c)
                rows.append((-st["n_ia"], [n, race, fmt_date(last), str(st["n_ia"]), "Consulter le vétérinaire ou changer la paillette"]))
            elif cat_id == "dg":
                last = _cow_last_ia(c)
                rows.append((-(today - last).days, [n, race, fmt_date(last), str((today - last).days), str(st["n_ia"])]))
            elif cat_id == "dry":
                rows.append((st["days_to_dry"], [n, race, fmt_date(c.get("iaf")), fmt_date(st["exp_calving"]), fmt_date(st["exp_dry"]), _when(st["days_to_dry"])]))
            else:
                rows.append((st["days_to_calving"], [n, race, fmt_date(c.get("iaf")), fmt_date(st["exp_calving"]), _when(st["days_to_calving"])]))
    elif cat["kind"] == "heifer":
        heads = (["N° génisse", "Dernière IA", "Jours depuis l'IA", "Nb IA"] if cat_id == "heifer_dg"
                 else ["N° génisse", "Dernière IA", "Nb IA", "Action recommandée"] if cat_id == "heifer_ia_repeat"
                 else ["N° génisse", "IA fécondante", "Vêlage prévu", "Échéance"])
        for h in heifers:
            st = heifer_status(h, today, cfg)
            if cat["alert"] not in st["alerts"]:
                continue
            h_ias = list(h.get("_cycle_ia_dates") or []) or _ia_dates(h, 5)
            if cat_id == "heifer_dg":
                last = max(h_ias)
                rows.append((-(today - last).days, [h["number"], fmt_date(last), str((today - last).days), str(st["n_ia"])]))
            elif cat_id == "heifer_ia_repeat":
                last = max(h_ias, default=None)
                rows.append((-st["n_ia"], [h["number"], fmt_date(last), str(st["n_ia"]), "Consulter le vétérinaire ou changer la paillette"]))
            else:
                d = (st["exp_calving"] - today).days
                rows.append((d, [h["number"], fmt_date(h.get("iaf")), fmt_date(st["exp_calving"]), _when(d)]))
    else:
        heads = ["N° veau", "Sexe", "N° mère", "Naissance", "Sevrage prévu", "Échéance"]
        for v in calves:
            st = calf_status(v, today, cfg)
            if cat["alert"] in st["alerts"]:
                rows.append((st["days_to_weaning"], [v["number"], v.get("sex") or "", v.get("mother") or "",
                                                     fmt_date(v.get("birth")), fmt_date(st["weaning_date"]), _when(st["days_to_weaning"])]))
    rows.sort(key=lambda t: t[0])
    return heads, [r for _, r in rows]
