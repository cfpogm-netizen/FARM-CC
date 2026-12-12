"""Paramètres par défaut, statuts troupeau, historique et vêlages à venir."""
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


DEFAULT_SETTINGS = {**COW_SETTINGS_DEFAULTS, **GLOBAL_APP_DEFAULTS}

MONTHS = [
    "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre",
]


def parse_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Date invalide : « {s} » (format attendu JJ/MM/AAAA)")


def fmt_date(d) -> str:
    d = parse_date(d) if not isinstance(d, date) else d
    return d.strftime("%d/%m/%Y") if d else ""


def pregnancy_result_positive(value: str | None) -> bool:
    normalized = unicodedata.normalize("NFKD", value or "")
    normalized = "".join(char for char in normalized if not unicodedata.combining(char)).lower()
    if "negat" in normalized or "non gestante" in normalized or "avort" in normalized:
        return False
    return "positive" in normalized or "pregnant" in normalized or "gestante" in normalized


def _d(row, key):
    try:
        return parse_date(row.get(key))
    except ValueError:
        return None


def _cow_last_ia(cow):
    dates = list(cow.get("_cycle_ia_dates") or [])
    if not dates:
        dates = [_d(cow, key) for key in IA_KEYS]
    iaf = _d(cow, "iaf")
    if iaf:
        dates.append(iaf)
    return max((d for d in dates if d), default=None)


def _fmt(n, nd=0):
    if n is None:
        return ""
    return f"{n:.{nd}f}" if nd else str(int(round(n)))


def cow_status(cow: dict, today: date, cfg: dict) -> dict:
    last_calv = _d(cow, "last_calving")
    prev_calv = _d(cow, "prev_calving")
    heat1 = _d(cow, "heat1")
    ias = list(cow.get("_cycle_ia_dates") or [])
    if not ias:
        ias = [_d(cow, k) for k in IA_KEYS]
        ias = [x for x in ias if x]
    iaf = _d(cow, "iaf")
    pregnant = bool(iaf or cow.get("_pregnant_confirmed"))

    race = (cow.get("race") or "").strip()
    gest = int(cfg.get(f"gest_{race}", cfg["default_gestation"])) if race else int(cfg["default_gestation"])

    exp_calving = iaf + timedelta(days=gest) if iaf else None
    exp_dry = exp_calving - timedelta(days=int(cfg["dry_before_calving"])) if exp_calving else None
    d_dry = (exp_dry - today).days if exp_dry else None
    d_calv = (exp_calving - today).days if exp_calving else None
    since_calv = (today - last_calv).days if last_calv else None
    last_ia = _cow_last_ia(cow)

    alerts = []
    if d_dry is not None and 0 <= d_dry <= cfg["dry_alert_days"]:
        alerts.append("TARISSEMENT")
    if d_calv is not None and -cfg["calving_alert_after"] <= d_calv <= cfg["calving_alert_before"]:
        alerts.append("VÊLAGE PROCHE")
    if since_calv is not None and not heat1 and not ias and not iaf and since_calv > cfg["ia_alert_days"]:
        alerts.append("ALERTE INSÉMINATION")
    if last_ia and (today - last_ia).days > cfg["dg_days"]:
        alerts.append("À DIAGNOSTIQUER")
    if len(ias) >= 4 and not pregnant:
        alerts.append("ALERTE 4 INSÉMINATIONS")

    lact_months = round((today - last_calv).days / 30.5, 1) if last_calv else None
    # Excel : AO = mois de lactation si vêlage connu et (pas de vêlage prévu ou vêlage prévu dans > 60 j)
    lact_avg = lact_months if (last_calv and (d_calv is None or d_calv > 60)) else None

    return {
        "gestation": gest,
        "exp_calving": exp_calving, "exp_dry": exp_dry,
        "days_to_dry": d_dry, "days_to_calving": d_calv, "days_since_calving": since_calv,
        "ivc1": (heat1 - last_calv).days if heat1 and last_calv else None,
        "vi1": (ias[0] - last_calv).days if ias and last_calv else None,
        "vif": (iaf - last_calv).days if iaf and last_calv else None,
        "ivv": (last_calv - prev_calv).days if last_calv and prev_calv else None,
        "lact_months": lact_months, "lact_avg": lact_avg,
        "n_ia": len(ias), "alerts": alerts,
    }


def cow_display(cow, st):
    return {
        "exp_dry": fmt_date(st["exp_dry"]), "exp_calving": fmt_date(st["exp_calving"]),
        "since_calving": _fmt(st["days_since_calving"]), "n_ia": str(st["n_ia"] or ""),
        "vif": _fmt(st["vif"]), "alerts": " · ".join(st["alerts"]),
    }


def herd_stats(cows, calves, heifers, today, cfg) -> dict:
    sts = [cow_status(c, today, cfg) for c in cows]

    def avg(key, nd=1):
        vals = [s[key] for s in sts if s[key] is not None]
        return round(mean(vals), nd) if vals else None

    def with_alert(name):
        return [c["number"] for c, s in zip(cows, sts) if name in s["alerts"]]

    weaning = [c["number"] for c in calves if "SEVRAGE PROCHE" in calf_status(c, today, cfg)["alerts"]]
    heif_sts = [heifer_status(h, today, cfg) for h in heifers]
    heif_dg = [h["number"] for h, s in zip(heifers, heif_sts) if "À DIAGNOSTIQUER" in s["alerts"]]
    heif_ia_repeat = [h["number"] for h, s in zip(heifers, heif_sts) if "ALERTE 4 INSÉMINATIONS" in s["alerts"]]
    return {
        "n_cows": len(cows), "n_heifers": len(heifers), "n_calves": len(calves),
        "n_calves_f": sum(1 for c in calves if (c.get("sex") or "").lower().startswith("f")),
        "n_calves_m": sum(1 for c in calves if (c.get("sex") or "").lower().startswith("m")),
        "alert_ia": with_alert("ALERTE INSÉMINATION"), "alert_dry": with_alert("TARISSEMENT"),
        "alert_calving": with_alert("VÊLAGE PROCHE"), "alert_dg": with_alert("À DIAGNOSTIQUER"),
        "alert_ia_repeat": with_alert("ALERTE 4 INSÉMINATIONS"),
        "alert_weaning": weaning, "alert_heifer_dg": heif_dg,
        "alert_heifer_ia_repeat": heif_ia_repeat,
        "avg_ivc1": avg("ivc1"), "avg_vi1": avg("vi1"), "avg_vif": avg("vif"), "avg_ivv": avg("ivv"),
        "avg_lact_months": avg("lact_avg"), "avg_days_since_calving": avg("days_since_calving"),
    }


def heifer_status(h: dict, today: date, cfg: dict) -> dict:
    ias = list(h.get("_cycle_ia_dates") or [])
    if not ias:
        ias = [d for d in (_d(h, f"ia{i}") for i in range(1, 6)) if d]
    iaf = _d(h, "iaf")
    pregnant = bool(iaf or h.get("_pregnant_confirmed"))
    exp = iaf + timedelta(days=int(cfg["default_gestation"])) if iaf else None
    alerts = []
    if ias and not iaf and (today - max(ias)).days > cfg["dg_days"]:
        alerts.append("À DIAGNOSTIQUER")
    if len(ias) >= 4 and not pregnant:
        alerts.append("ALERTE 4 INSÉMINATIONS")
    if exp and -cfg["calving_alert_after"] <= (exp - today).days <= cfg["calving_alert_before"]:
        alerts.append("VÊLAGE PROCHE")
    return {"n_ia": len(ias), "exp_calving": exp, "alerts": alerts}


def heifer_display(h, st):
    return {"n_ia": str(st["n_ia"] or ""), "exp_calving": fmt_date(st["exp_calving"]), "alerts": " · ".join(st["alerts"])}


def calf_status(c: dict, today: date, cfg: dict) -> dict:
    birth = _d(c, "birth")
    if not birth:
        return {"age_months": None, "weaning_date": None, "days_to_weaning": None, "alerts": []}
    wean = birth + timedelta(days=int(cfg["weaning_age"]))
    dtw = (wean - today).days
    alerts = ["SEVRAGE PROCHE"] if 0 <= dtw <= cfg["weaning_alert_days"] else []
    return {"age_months": round((today - birth).days / 30, 1), "weaning_date": wean, "days_to_weaning": dtw, "alerts": alerts}


def calf_display(c, st):
    return {"age": _fmt(st["age_months"], 1), "weaning_date": fmt_date(st["weaning_date"]),
            "days_to_weaning": _fmt(st["days_to_weaning"]), "alerts": " · ".join(st["alerts"])}


def milk_per_animal(r: dict):
    """Excel : =IF(C<>"", (F+E+C)/B, "")"""
    if r.get("delivered") in (None, "") or not r.get("lactating"):
        return None
    return (float(r.get("self_milk") or 0) + float(r.get("calves_milk") or 0) + float(r["delivered"])) / float(r["lactating"])


def milk_display(r, _st=None):
    v = milk_per_animal(r)
    return {"per_animal": _fmt(v, 2)}


def cow_history(cow: dict, today: date, cfg: dict, events: list[dict] | None = None) -> list[dict]:
    """Chronologie des événements d'une vache (réels + prévisions), du plus ancien au plus récent."""
    ev = []

    def add(d, label, kind, forecast=False):
        if d:
            ev.append({"date": d, "label": label, "kind": kind, "forecast": forecast})

    if events is None:
        iaf = _d(cow, "iaf")
        add(_d(cow, "prev_calving"), "Vêlage précédent", "calving")
        add(_d(cow, "last_calving"), "Dernier vêlage", "calving")
        add(_d(cow, "heat1"), "1re chaleur", "heat")
        iaf_used = False
        for i, k in enumerate(IA_KEYS, 1):
            d = _d(cow, k)
            if d and iaf and d == iaf and not iaf_used:
                add(d, f"IA / SN n°{i} — fécondante (gestation)", "pregnant")
                iaf_used = True
            else:
                add(d, f"IA / SN n°{i}", "ia")
        if iaf and not iaf_used:
            add(iaf, "IA fécondante (gestation)", "pregnant")
        dry = _d(cow, "dry_date")
        add(dry, "Tarissement", "dry")
    else:
        fertile_dates = {
            _d(event, "event_date") for event in events
            if event.get("event_type") == "insemination" and event.get("legacy_field") == "iaf"
        }
        displayed_fertile_date = None
        event_labels = {
            "calving": ("Vêlage", "calving"),
            "heat": ("Chaleur", "heat"),
            "insemination": ("Insémination", "ia"),
            "pregnancy_check": ("Diagnostic de gestation", "pregnant"),
            "disease": ("Maladie", "health"),
            "treatment": ("Traitement", "health"),
            "vet_visit": ("Visite vétérinaire", "health"),
            "vaccination": ("Vaccination", "health"),
            "mastitis": ("Mammite", "health"),
            "somatic_cell_count": ("Cellules somatiques", "health"),
            "dry_off": ("Tarissement", "dry"),
            "weighing": ("Pesée", "weighing"),
            "culling": ("Réforme", "culling"),
            "birth": ("Naissance", "calving"),
        }
        for event in events:
            d = _d(event, "event_date")
            event_type = event.get("event_type")
            field = event.get("legacy_field")
            label, kind = event_labels.get(event_type, (event_type or "Événement", "event"))
            if field == "prev_calving":
                label = "Vêlage précédent"
            elif field == "last_calving":
                label = "Dernier vêlage"
            elif field == "heat1":
                label = "1re chaleur"
            elif field and field.startswith("ia") and field[2:].isdigit():
                label = f"IA / SN n°{field[2:]}"
                if d in fertile_dates and displayed_fertile_date != d:
                    label += " — fécondante (gestation)"
                    kind = "pregnant"
                    displayed_fertile_date = d
            elif field == "iaf":
                if d in fertile_dates and any(
                    other.get("event_type") == "insemination"
                    and other.get("legacy_field") != "iaf"
                    and _d(other, "event_date") == d for other in events
                ):
                    continue
                label, kind = "IA fécondante (gestation)", "pregnant"
            elif field == "dry_date":
                label = "Tarissement"
            details = event.get("details")
            if details:
                label = f"{label} — {details}"
            cell_count = event.get("somatic_cell_count")
            if cell_count is not None:
                label = f"{label} — {cell_count:g} cellules/ml"
            add(d, label, kind)
    st = cow_status(cow, today, cfg)
    has_dry_event = (_d(cow, "dry_date") if events is None else
                     any(event.get("event_type") == "dry_off" for event in events))
    if not has_dry_event:
        add(st["exp_dry"], "Tarissement prévu", "dry", True)
    add(st["exp_calving"], "Vêlage prévu", "calving", True)
    ev.sort(key=lambda e: e["date"])
    return ev


def upcoming_calvings(cows, heifers, today, cfg, months: int = 6) -> list[dict]:
    """Vêlages prévus par mois (vaches / génisses) sur les prochains mois ; les retards comptent dans le mois courant."""
    buckets = []
    y, m = today.year, today.month
    for _ in range(months):
        buckets.append({"y": y, "m": m, "label": f"{MONTHS[m - 1][:3]} {str(y)[2:]}", "cows": 0, "heifers": 0})
        m += 1
        if m == 13:
            y, m = y + 1, 1

    def put(d, key):
        if d is None:
            return
        for b in buckets:
            if (b["y"], b["m"]) == (d.year, d.month) or (d < today and (b["y"], b["m"]) == (today.year, today.month)):
                b[key] += 1
                return
    for c in cows:
        put(cow_status(c, today, cfg)["exp_calving"], "cows")
    for h in heifers:
        put(heifer_status(h, today, cfg)["exp_calving"], "heifers")
    return buckets
