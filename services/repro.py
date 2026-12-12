"""Services de reproduction et de calculs de fertilité."""
from __future__ import annotations

from datetime import date, timedelta

from backend.core.config import (
    HEAT_RETURN_WINDOW,
    MAX_AI_ATTEMPTS,
    PREGNANCY_CHECK_DAYS,
    GESTATION_DAYS,
)
from services.core import drying_off_date, expected_calving_date, parse_date

__all__ = [
    "ai_is_fertile", "ai_per_conception", "calving_interval", "calving_to_conception",
    "calving_to_first_ai", "drying_off_date", "expected_calving_date", "fertile_ai_events",
    "first_service_conception_rate", "herd_pregnancy_rate", "interval_between_ai",
    "overall_conception_rate", "period_bounds", "repro_alerts", "validate_repro_event",
]


def _event_dates(events, event_type):
    out = []
    for event in events or []:
        if event.get("event_type") != event_type:
            continue
        value = parse_date(event.get("date") or event.get("event_date"))
        if value is not None:
            out.append(value)
    return sorted(out)


def _ai_event_dates(events):
    """Dates des inséminations (types ``ai`` et ``insemination``)."""
    out = []
    for event in events or []:
        if event.get("event_type") not in {"ai", "insemination"}:
            continue
        value = parse_date(event.get("date") or event.get("event_date"))
        if value is not None:
            out.append(value)
    return sorted(out)


def _positive_result(value):
    text = str(value or "").lower()
    return "posit" in text or "gest" in text or "fert" in text


def interval_between_ai(events):
    """Retourne les intervalles jours entre inséminations successives."""
    dates = _event_dates(events, "ai")
    return [
        {"from_date": start, "to_date": end, "days": (end - start).days}
        for start, end in zip(dates, dates[1:])
    ]


def calving_to_first_ai(events, calving_date):
    """Nombre de jours entre le vêlage et la première IA suivante."""
    calving = parse_date(calving_date)
    if calving is None:
        return None
    post_calving = [d for d in _event_dates(events, "ai") if d >= calving]
    if not post_calving:
        return None
    return (min(post_calving) - calving).days


def calving_to_conception(events, calving_date):
    """Nombre de jours entre le vêlage et la première confirmation de gestation."""
    calving = parse_date(calving_date)
    if calving is None:
        return None
    candidates = []
    for event in events or []:
        if event.get("event_type") == "pregnancy_check":
            date_value = parse_date(event.get("date") or event.get("event_date"))
            if date_value is not None and date_value >= calving and _positive_result(event.get("result")):
                candidates.append(date_value)
    if not candidates:
        return None
    return (min(candidates) - calving).days


def calving_interval(events):
    """Retourne les intervalles entre vêlages successifs."""
    dates = _event_dates(events, "calving")
    return [
        {"from_date": start, "to_date": end, "days": (end - start).days}
        for start, end in zip(dates, dates[1:])
    ]


def ai_is_fertile(ai_event, events):
    """Vrai si cette IA est la plus récente avant un diagnostic positif."""
    ai_date = parse_date(ai_event.get("date") or ai_event.get("event_date"))
    if ai_date is None:
        return False
    positive_checks = []
    for event in events or []:
        if event.get("event_type") not in {"pregnancy_check", "diagnostic"}:
            continue
        check_date = parse_date(event.get("date") or event.get("event_date"))
        if check_date is None or check_date < ai_date:
            continue
        if (check_date - ai_date).days <= 120 and _positive_result(event.get("result")):
            positive_checks.append(check_date)
    if not positive_checks:
        return False
    latest_positive = max(positive_checks)
    latest_ai_before_check = None
    for event in events or []:
        if event.get("event_type") not in {"ai", "insemination"}:
            continue
        candidate_date = parse_date(event.get("date") or event.get("event_date"))
        if candidate_date is None or candidate_date > latest_positive:
            continue
        if latest_ai_before_check is None or candidate_date > latest_ai_before_check:
            latest_ai_before_check = candidate_date
    return latest_ai_before_check == ai_date


def fertile_ai_events(events):
    """Retourne les IA fécondes avec la date du diagnostic positif associé."""
    out = []
    positive_checks = [
        event for event in events or []
        if event.get("event_type") in {"pregnancy_check", "diagnostic"} and _positive_result(event.get("result"))
    ]
    for candidate in positive_checks:
        check_date = parse_date(candidate.get("date") or candidate.get("event_date"))
        if check_date is None:
            continue
        ai_candidates = []
        for ai_event in events or []:
            if ai_event.get("event_type") not in {"ai", "insemination"}:
                continue
            ai_date = parse_date(ai_event.get("date") or ai_event.get("event_date"))
            if ai_date is not None and ai_date <= check_date and (check_date - ai_date).days <= 120:
                ai_candidates.append((ai_date, ai_event))
        if not ai_candidates:
            continue
        ai_date, ai_event = max(ai_candidates, key=lambda item: item[0])
        out.append({
            "ai_event": ai_event,
            "ai_date": ai_date,
            "pregnancy_check_date": check_date,
            "result": candidate.get("result"),
        })
    return out


def _animal_events(animal_or_events):
    if isinstance(animal_or_events, dict):
        return animal_or_events.get("repro_events") or animal_or_events.get("events") or []
    return animal_or_events or []


def period_bounds(reference_date=None, period_type=None):
    """Retourne la plage (start, end) pour un filtre par mois, semestre ou année."""
    if period_type in (None, "all"):
        return None, None
    period_name = str(period_type).lower()
    ref_date = parse_date(reference_date or date.today())
    if ref_date is None:
        return None, None
    if period_name == "month":
        start = date(ref_date.year, ref_date.month, 1)
        next_month = ref_date.month + 1 if ref_date.month < 12 else 1
        next_year = ref_date.year + (1 if ref_date.month == 12 else 0)
        end = date(next_year, next_month, 1) - timedelta(days=1)
        return start, end
    if period_name == "semester":
        semester = (ref_date.month - 1) // 6
        start_month = semester * 6 + 1
        end_month = start_month + 5
        start = date(ref_date.year, start_month, 1)
        if end_month >= 12:
            end = date(ref_date.year, 12, 31)
        else:
            end = date(ref_date.year, end_month + 1, 1) - timedelta(days=1)
        return start, end
    if period_name == "year":
        return date(ref_date.year, 1, 1), date(ref_date.year, 12, 31)
    raise ValueError(f"Période invalide : {period_type!r}")


def _filter_events_by_period(events, period_type=None, reference_date=None):
    start_date, end_date = period_bounds(reference_date, period_type)
    if start_date is None and end_date is None:
        return list(events or [])
    filtered = []
    for event in events or []:
        item_date = parse_date(event.get("date") or event.get("event_date"))
        if item_date is None:
            continue
        if item_date < start_date:
            continue
        if end_date is not None and item_date > end_date:
            continue
        filtered.append(event)
    return filtered


def first_service_conception_rate(animals, period_type=None, reference_date=None):
    """Taux de conception au premier service (pour un lot d'animaux ou d'événements)."""
    animals = animals or []
    with_first_ai = 0
    pregnant_at_first_ai = 0
    for animal in animals:
        events = _filter_events_by_period(_animal_events(animal), period_type, reference_date)
        ai_dates = _event_dates(events, "ai")
        if not ai_dates:
            continue
        with_first_ai += 1
        first_ai = min(ai_dates)
        if ai_is_fertile({"date": first_ai}, events):
            pregnant_at_first_ai += 1
    if with_first_ai == 0:
        return 0.0
    return (pregnant_at_first_ai / with_first_ai) * 100.0


def overall_conception_rate(animals, period_type=None, reference_date=None):
    """Taux de conception global = IA fécondes / IA totales × 100."""
    total_ai = 0
    total_fertile = 0
    for animal in animals or []:
        events = _filter_events_by_period(_animal_events(animal), period_type, reference_date)
        ai_events = [event for event in events if event.get("event_type") in {"ai", "insemination"}]
        total_ai += len(ai_events)
        total_fertile += len(fertile_ai_events(events))
    if total_ai == 0:
        return 0.0
    return (total_fertile / total_ai) * 100.0


def ai_per_conception(animals, period_type=None, reference_date=None):
    """Nombre moyen d'IA nécessaires pour obtenir une conception."""
    total_ai = 0
    total_fertile = 0
    for animal in animals or []:
        events = _filter_events_by_period(_animal_events(animal), period_type, reference_date)
        ai_events = [event for event in events if event.get("event_type") in {"ai", "insemination"}]
        total_ai += len(ai_events)
        total_fertile += len(fertile_ai_events(events))
    if total_fertile == 0:
        return 0.0
    return total_ai / total_fertile


def herd_pregnancy_rate(animals, period_type=None, reference_date=None):
    """Taux de gestation observé dans le troupeau."""
    animals_with_ai = 0
    pregnant_animals = 0
    for animal in animals or []:
        events = _filter_events_by_period(_animal_events(animal), period_type, reference_date)
        if not _event_dates(events, "ai"):
            continue
        animals_with_ai += 1
        if fertile_ai_events(events):
            pregnant_animals += 1
    if animals_with_ai == 0:
        return 0.0
    return (pregnant_animals / animals_with_ai) * 100.0


# -----------------------------------------------------------------------
# Phase 5.1 — règles métier de validation des événements
# -----------------------------------------------------------------------

#: Règles de phase 5.1 (valeurs par défaut, surchargeables via ``cfg``).
REPRO_RULES = {
    "pregnancy_check_min_days_after_ai": 28,
    "heifer_min_service_age_months": 12,
    "heifer_min_service_weight_kg": 350.0,
    "no_ai_after_calving_days": 60,   # X configurable (60-80)
    "calving_due_warning_days": 15,
    "calving_due_critical_days": 7,
    "drying_off_warning_days": 15,
}


def validate_repro_event(animal, events, event_type, event_date, cfg=None):
    """Valide un événement de reproduction avant saisie (phase 5.1).

    Retourne ``(erreurs, avertissements)`` — listes de messages en français.
    Les erreurs bloquent l'enregistrement, les avertissements non.
    """
    errors, warnings = [], []
    rules = {**REPRO_RULES, **(cfg or {})}
    day = parse_date(event_date)
    day = day if day is not None else date.today()
    kind = str(event_type or "").lower()
    my_events = events or []
    birth_date = parse_date(animal.get("birth_date")) if isinstance(animal, dict) else None
    latest_weight = _latest_weight_before(animal, day)

    if kind in {"ai", "insemination"}:
        # Règle d'éligibilité des génisses : âge ET poids minimaux.
        if animal.get("sex") in {"F", "Femelle", "female", "Fémelle"} and not animal.get("has_calved"):
            age_months = None
            if birth_date is not None:
                age_months = _months_between(birth_date, day)
            if age_months is not None and age_months < rules["heifer_min_service_age_months"]:
                errors.append(
                    f"Génisse non éligible à l'insémination : âge {age_months} mois "
                    f"(< {rules['heifer_min_service_age_months']} mois)."
                )
            if latest_weight is not None and latest_weight < rules["heifer_min_service_weight_kg"]:
                errors.append(
                    f"Génisse non éligible à l'insémination : poids {latest_weight:g} kg "
                    f"(< {rules['heifer_min_service_weight_kg']:g} kg)."
                )
            if birth_date is None and latest_weight is None:
                warnings.append("Génisse sans date de naissance ni poids : éligibilité non vérifiée.")

    if kind == "pregnancy_check":
        last_ai = _last_ai_before(my_events, day)
        if last_ai is not None and (day - last_ai).days < rules["pregnancy_check_min_days_after_ai"]:
            errors.append(
                f"Diagnostic de gestation trop tôt : {rules['pregnancy_check_min_days_after_ai']} jours "
                f"minimum après l'IA du {last_ai.isoformat()}."
            )

    if kind == "calving":
        cycle = _cycle_since_last_calving(my_events, day)
        if not any(_positive_result(e.get("result")) for e in cycle
                   if e.get("event_type") in {"pregnancy_check", "diagnosis"}):
            warnings.append("Vêlage enregistré sans gestation confirmée (diagnostic positif).")
    return errors, warnings


def _months_between(start, end):
    months = (end.year - start.year) * 12 + (end.month - start.month)
    if end.day < start.day:
        months -= 1
    return months


def _latest_weight_before(animal, day):
    if not isinstance(animal, dict):
        return None
    rows = animal.get("weights") or []
    best = None
    for row in rows:
        weight_date = parse_date(row.get("date") or row.get("day"))
        weight_value = row.get("weight_kg")
        if weight_value is None:
            weight_value = row.get("weight")
        if weight_date is None or weight_value is None or weight_date > day:
            continue
        if best is None or weight_date > best[0]:
            best = (weight_date, float(weight_value))
    return best[1] if best else None


def _last_ai_before(events, day):
    ai_dates = [d for d in _event_dates(events, "ai") if d <= day]
    return max(ai_dates, default=None)


def _cycle_since_last_calving(events, day):
    """Événements du cycle de reproduction courant (depuis le dernier vêlage)."""
    last_calving = max((d for d in _event_dates(events, "calving") if d <= day), default=None)
    cycle = []
    for event in events or []:
        event_date = parse_date(event.get("date") or event.get("event_date"))
        if event_date is None or event_date > day:
            continue
        if last_calving is None or event_date >= last_calving:
            cycle.append(event)
    return cycle


def _confirmed_pregnancy(events, day, cycle_start=None):
    for event in events or []:
        if event.get("event_type") not in {"pregnancy_check", "diagnosis"}:
            continue
        check_date = parse_date(event.get("date") or event.get("event_date"))
        if check_date is None or check_date > day or not _positive_result(event.get("result")):
            continue
        if cycle_start is not None and check_date < cycle_start:
            continue
        return check_date
    return None


# -----------------------------------------------------------------------
# Phase 5.4 — moteur d'alertes de reproduction
# -----------------------------------------------------------------------

def repro_alerts(animals, today=None, cfg=None):
    """Calcule les alertes de reproduction du troupeau (phase 5.4).

    Chaque animal est un dict avec ``id``, ``number`` (facultatif), ``sex``,
    ``has_calved``, ``birth_date`` et ``repro_events``. Retourne une liste
    d'alertes ``{type, animal_id, animal_number, message, severity, due_date, key}``.
    La clé ``key`` permet la déduplication (pas d'alerte ouverte en double).
    """
    today = parse_date(today) or date.today()
    rules = {**REPRO_RULES, **(cfg or {})}
    heat_low, heat_high = HEAT_RETURN_WINDOW
    out = []

    for animal in animals or []:
        events = animal.get("repro_events") or []
        animal_id = animal.get("id")
        number = animal.get("number") or f"#{animal_id}"
        cycle = _cycle_since_last_calving(events, today)
        ai_dates = sorted(d for d in _ai_event_dates(cycle) if d is not None and d <= today)
        confirmed = _confirmed_pregnancy(events, today)
        last_calving = max((d for d in _event_dates(events, "calving") if d <= today), default=None)
        fertile_dates = [
            parsed for event in events
            if event.get("event_type") in {"ai", "insemination"} and ai_is_fertile(event, events)
            for parsed in [parse_date(event.get("date") or event.get("event_date"))]
            if parsed is not None
        ]
        expected_calving = expected_calving_date(max(fertile_dates)) if fertile_dates else None

        # 1. Retour de chaleur à surveiller (J18-J24 après l'IA, si rien de nouveau).
        for ai_date in ai_dates:
            days_since = (today - ai_date).days
            if not (heat_low <= days_since <= heat_high):
                continue
            if confirmed and confirmed >= ai_date:
                continue
            followed_by = any(
                parse_date(e.get("date") or e.get("event_date")) is not None
                and ai_date < parse_date(e.get("date") or e.get("event_date")) <= today
                and e.get("event_type") in {"heat", "ai", "insemination", "abortion"}
                for e in events
            )
            if followed_by:
                continue
            out.append(_alert("heat_return", animal, number, "warning",
                              f"Surveiller un retour de chaleur (J{days_since}) après l'IA du {ai_date.isoformat()}.",
                              key=f"heat_return:{animal_id}:{ai_date.isoformat()}"))

        # 2. Diagnostic de gestation à faire (J30-J35 après la dernière IA).
        if ai_dates and not confirmed:
            last_ai = ai_dates[-1]
            days_since = (today - last_ai).days
            if PREGNANCY_CHECK_DAYS - 5 <= days_since <= PREGNANCY_CHECK_DAYS:
                out.append(_alert("pregnancy_check_due", animal, number, "info",
                                  f"Diagnostic de gestation à faire (J{days_since} après l'IA du {last_ai.isoformat()}).",
                                  due_date=today + timedelta(days=max(PREGNANCY_CHECK_DAYS - days_since, 0)),
                                  key=f"pregnancy_check_due:{animal_id}:{last_ai.isoformat()}"))

        # 3. Reproductrice difficile : MAX_AI_ATTEMPTS IA sans gestation dans le cycle.
        ai_count = len(ai_dates)
        if ai_count >= MAX_AI_ATTEMPTS and confirmed is None and last_calving is not None:
            extra_advice = (
                " — consulter le vétérinaire ou changer la paillette (semence)."
                if ai_count >= 4 else ""
            )
            out.append(_alert("repeat_breeder", animal, number, "critical",
                              f"Reproductrice difficile : {ai_count} inséminations depuis le vêlage du "
                              f"{last_calving.isoformat()} sans gestation confirmée{extra_advice}",
                              key=f"repeat_breeder:{animal_id}:{last_calving.isoformat()}"))

        # 4. Vêlage attendu (J15 avertissement, J7 critique) et tarissement à prévoir.
        if expected_calving is not None:
            days_to_calving = (expected_calving - today).days
            if 0 <= days_to_calving <= rules["calving_due_critical_days"]:
                severity, label = "critical", "dans moins de 8 jours"
            elif 0 <= days_to_calving <= rules["calving_due_warning_days"]:
                severity, label = "warning", f"dans {days_to_calving} jours"
            else:
                severity, label = None, None
            if severity:
                out.append(_alert("calving_due", animal, number, severity,
                                  f"Vêlage prévu le {expected_calving.isoformat()} ({label}).",
                                  due_date=expected_calving,
                                  key=f"calving_due:{animal_id}:{expected_calving.isoformat()}"))
            dry_date = drying_off_date(expected_calving)
            days_to_dry = (dry_date - today).days
            if 0 <= days_to_dry <= rules["drying_off_warning_days"]:
                out.append(_alert("drying_off_due", animal, number, "warning",
                                  f"Tarissement à prévoir le {dry_date.isoformat()} "
                                  f"(vêlage prévu le {expected_calving.isoformat()}).",
                                  due_date=dry_date,
                                  key=f"drying_off_due:{animal_id}:{dry_date.isoformat()}"))

        # 5. Pas d'IA X jours après vêlage (X configurable, 60-80).
        if last_calving is not None and not ai_dates and not confirmed:
            days_since_calving = (today - last_calving).days
            threshold = int(rules["no_ai_after_calving_days"])
            if 60 <= threshold <= 80 and days_since_calving > threshold:
                out.append(_alert("no_ai_after_calving", animal, number, "warning",
                                   f"{days_since_calving} jours après le vêlage du {last_calving.isoformat()}, "
                                   f"insémination non enregistrée.",
                                   key=f"no_ai_after_calving:{animal_id}:{last_calving.isoformat()}"))

        # 6. Génisse prête à l'insémination (âge + poids cible atteints, sans IA).
        if (animal.get("sex") in {"F", "Femelle", "female", "Fémelle"} and not animal.get("has_calved")
                and not confirmed and not ai_dates):
            birth_date = parse_date(animal.get("birth_date"))
            if birth_date is not None:
                age_months = _months_between(birth_date, today)
                if age_months >= rules["heifer_min_service_age_months"]:
                    latest_weight = _latest_weight_before(animal, today)
                    if latest_weight is not None and latest_weight >= rules["heifer_min_service_weight_kg"]:
                        out.append(_alert("heifer_service_due", animal, number, "warning",
                                          f"Génisse prête à l'insémination : {age_months} mois, "
                                          f"{latest_weight:g} kg (cible atteinte), aucune IA enregistrée.",
                                          key=f"heifer_service_due:{animal_id}:{birth_date.isoformat()}"))
    return out


def _alert(alert_type, animal, number, severity, message, due_date=None, key=None):
    return {
        "type": alert_type,
        "animal_id": animal.get("id") if isinstance(animal, dict) else None,
        "animal_number": number,
        "message": message,
        "severity": severity,
        "due_date": due_date,
        "key": key or f"{alert_type}:{animal.get('id') if isinstance(animal, dict) else ''}",
    }
