"""Tests des règles métier et alertes de reproduction (phase 5)."""
from datetime import date, timedelta

from backend.core.config import GESTATION_DAYS, MAX_AI_ATTEMPTS
from services.repro import (
    repro_alerts,
    validate_repro_event,
)


def heifer(events, birth=date(2024, 1, 1), weights=None, **extra):
    animal = {
        "id": 1, "number": "H-1", "sex": "F", "has_calved": False,
        "birth_date": birth.isoformat(), "repro_events": events,
    }
    if weights is not None:
        animal["weights"] = [{"date": w[0].isoformat(), "weight_kg": w[1]} for w in weights]
    animal.update(extra)
    return animal


# ---------------------------------------------------------------- validate
def test_ai_blocked_for_young_or_light_heifer():
    young = heifer([], birth=date(2026, 6, 1))  # ~5 months in November 2026
    errors, _ = validate_repro_event(young, [], "ai", date(2026, 11, 1))
    assert any("âge" in message for message in errors)

    light = heifer([], weights=[(date(2025, 10, 1), 300.0)], birth=date(2025, 6, 1))
    errors, _ = validate_repro_event(light, [], "ai", date(2026, 11, 1))
    assert any("poids" in message for message in errors)

    eligible = heifer([], weights=[(date(2025, 10, 1), 420.0)], birth=date(2024, 6, 1))
    errors, warnings = validate_repro_event(eligible, [], "ai", date(2026, 11, 1))
    assert not errors and not warnings


def test_pregnancy_check_too_early_is_blocked():
    events = [{"event_type": "ai", "date": date(2026, 10, 25).isoformat()}]
    errors, _ = validate_repro_event(heifer(events), events, "pregnancy_check", date(2026, 11, 1))
    assert any("trop tôt" in message for message in errors)

    errors, _ = validate_repro_event(heifer(events), events, "pregnancy_check", date(2026, 11, 25))
    assert not errors


def test_calving_without_confirmed_pregnancy_warns():
    animal = heifer([{"event_type": "ai", "date": "2026-08-01"}])
    _, warnings = validate_repro_event(animal, animal["repro_events"], "calving", date(2026, 11, 1))
    assert any("sans gestation confirmée" in message for message in warnings)

    with_check = [{"event_type": "ai", "date": "2026-08-01"},
                  {"event_type": "pregnancy_check", "date": "2026-09-01", "result": "positive"}]
    _, warnings = validate_repro_event(heifer(with_check), with_check, "calving", date(2026, 11, 1))
    assert not warnings


# ---------------------------------------------------------------- alerts
def test_heat_return_alert_in_window_18_24():
    animal = heifer([{"event_type": "ai", "date": "2026-10-14"}])
    alerts = repro_alerts([animal], date(2026, 11, 1))  # 18 jours après l'IA
    assert [a["type"] for a in alerts] == ["heat_return"]

    # J25 : plus dans la fenêtre
    alerts = repro_alerts([animal], date(2026, 11, 8))
    assert not [a for a in alerts if a["type"] == "heat_return"]

    # un événement plus récent (nouvelle chaleur) lève l'alerte
    followed = heifer([
        {"event_type": "ai", "date": "2026-10-14"},
        {"event_type": "heat", "date": "2026-10-25"},
    ])
    alerts = repro_alerts([followed], date(2026, 11, 1))
    assert not [a for a in alerts if a["type"] == "heat_return"]


def test_pregnancy_check_due_alert_30_35():
    animal = heifer([{"event_type": "ai", "date": "2026-10-06"}])
    alerts = repro_alerts([animal], date(2026, 11, 5))  # J30
    assert [a["type"] for a in alerts] == ["pregnancy_check_due"]
    assert alerts[0]["severity"] == "info"

    alerts = repro_alerts([animal], date(2026, 11, 20))  # J45 : trop tard
    assert not [a for a in alerts if a["type"] == "pregnancy_check_due"]


def test_repeat_breeder_critical_alert():
    events = [{"event_type": "calving", "date": "2026-04-01"}]
    for i, day in enumerate((date(2026, 6, 1), date(2026, 7, 1), date(2026, 8, 1))):
        events.append({"event_type": "ai", "date": day.isoformat()})
        events.append({"event_type": "pregnancy_check", "date": (day + timedelta(days=35)).isoformat(),
                       "result": "negative"})
    animal = heifer(events, has_calved=True, birth=date(2020, 1, 1))
    alerts = repro_alerts([animal], date(2026, 11, 1))
    repeat = [a for a in alerts if a["type"] == "repeat_breeder"]
    assert len(repeat) == 1
    assert repeat[0]["severity"] == "critical"
    assert str(MAX_AI_ATTEMPTS) in repeat[0]["message"] or "3" in repeat[0]["message"]


def test_calving_due_and_drying_off_alerts():
    today = date(2026, 11, 1)
    ai_day = today - timedelta(days=GESTATION_DAYS - 10)  # vêlage dans 10 jours
    animal = heifer([
        {"event_type": "calving", "date": "2024-01-01"},
        {"event_type": "ai", "date": ai_day.isoformat()},
        {"event_type": "pregnancy_check", "date": (ai_day + timedelta(days=35)).isoformat(),
         "result": "positive"},
    ], has_calved=True, birth=date(2020, 1, 1))
    alerts = repro_alerts([animal], today)
    types = {a["type"] for a in alerts}
    assert "calving_due" in types
    assert [a for a in alerts if a["type"] == "calving_due"][0]["severity"] == "warning"

    # J5 (<= 7 jours) : critique
    ai_day = today - timedelta(days=GESTATION_DAYS - 5)
    animal2 = heifer([
        {"event_type": "ai", "date": ai_day.isoformat()},
        {"event_type": "pregnancy_check", "date": (ai_day + timedelta(days=35)).isoformat(),
         "result": "positive"},
    ], has_calved=True, birth=date(2020, 1, 1))
    alerts = repro_alerts([animal2], today)
    assert [a for a in alerts if a["type"] == "calving_due"][0]["severity"] == "critical"

    # tarissement : vêlage dans 70 jours → tarissement dans 10 jours
    ai_day = today - timedelta(days=GESTATION_DAYS - 70)
    animal3 = heifer([
        {"event_type": "ai", "date": ai_day.isoformat()},
        {"event_type": "pregnancy_check", "date": (ai_day + timedelta(days=35)).isoformat(),
         "result": "positive"},
    ], has_calved=True, birth=date(2020, 1, 1))
    alerts = repro_alerts([animal3], today)
    assert [a for a in alerts if a["type"] == "drying_off_due"]


def test_no_ai_after_calving_alert():
    animal = heifer([{"event_type": "calving", "date": "2026-07-01"}],
                    has_calved=True, birth=date(2020, 1, 1))
    alerts = repro_alerts([animal], date(2026, 11, 1))  # 123 jours après vêlage
    no_ai = [a for a in alerts if a["type"] == "no_ai_after_calving"]
    assert no_ai and "123" in no_ai[0]["message"]

    recent = heifer([{"event_type": "calving", "date": "2026-10-01"}],
                    has_calved=True, birth=date(2020, 1, 1))
    assert not [a for a in repro_alerts([recent], date(2026, 11, 1)) if a["type"] == "no_ai_after_calving"]


def test_heifer_service_due_alert():
    animal = heifer([],
                    birth=date(2025, 5, 1),
                    weights=[(date(2026, 10, 15), 380.0)])
    alerts = repro_alerts([animal], date(2026, 11, 1))
    assert [a for a in alerts if a["type"] == "heifer_service_due"]

    # une IA enregistrée lève l'alerte
    animal["repro_events"].append({"event_type": "ai", "date": "2026-10-20"})
    assert not [a for a in repro_alerts([animal], date(2026, 11, 1)) if a["type"] == "heifer_service_due"]
