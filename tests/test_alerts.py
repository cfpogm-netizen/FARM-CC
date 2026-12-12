"""Tests du moteur d'alertes, de l'historique vache et des statistiques de lait individuel."""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import date
from backend.core import logic as L

CFG = dict(L.DEFAULT_SETTINGS)
TODAY = date(2026, 11, 12)


def test_alert_entries_and_stable_keys():
    cows = [{"number": "101", "last_calving": "2026-08-01"},
            {"number": "103", "last_calving": "2026-01-01", "ia1": "2026-09-10"}]
    e1 = L.alert_entries(cows, [], [], TODAY, CFG)
    assert {x["category"] for x in e1} == {"ia", "dg"}
    assert e1 == L.alert_entries(cows, [], [], TODAY, CFG)          # clés identiques => pas de doublon de notification
    cows[0]["last_calving"] = "2026-08-05"                           # situation modifiée => nouvelle clé
    assert {x["key"] for x in L.alert_entries(cows, [], [], TODAY, CFG)} != {x["key"] for x in e1}


def test_weaning_and_heifer_alerts():
    e = L.alert_entries([], [{"number": "G1", "ia1": "2026-08-01"}], [{"number": "V1", "birth": "2026-08-20"}], TODAY, CFG)
    assert {x["category"] for x in e} == {"heifer_dg", "weaning"}


def test_cow_fertile_ia_diagnosis_alert_stays_active():
    cow = {"number": "101", "iaf": "2026-09-28"}  # 45 jours avant TODAY
    entries = L.alert_entries([cow], [], [], TODAY, CFG)
    dg = [entry for entry in entries if entry["category"] == "dg"]

    assert len(dg) == 1
    assert "45 j" in dg[0]["message"]
    heads, rows = L.alert_table("dg", [cow], [], [], TODAY, CFG)
    assert rows == [["101", "", "28/09/2026", "45", "0"]]
    assert len(heads) == len(rows[0])

    later = L.alert_entries([cow], [], [], TODAY.replace(day=13), CFG)
    assert any(entry["key"] == dg[0]["key"] for entry in later)


def test_alert_table_matches_alerts():
    cows = [{"number": "101", "last_calving": "2026-08-01"}]
    heads, rows = L.alert_table("ia", cows, [], [], TODAY, CFG)
    assert rows == [["101", "", "01/08/2026", "103"]] and len(heads) == len(rows[0])


def test_milk_drop_alert_uses_grouped_milk_readings():
    readings = [
        {"cow_number": "101", "day": "2026-11-10", "liters": 40},
        {"cow_number": "101", "day": "2026-11-12", "liters": 28},
    ]

    alerts = L.alert_entries([], [], [], TODAY, CFG, cow_milk=readings)
    milk_drop = [entry for entry in alerts if entry["category"] == "milk_drop"]

    assert len(milk_drop) == 1
    assert milk_drop[0]["number"] == "101"
    assert "40 à 28 L" in milk_drop[0]["message"]


def test_cow_history_marks_forecasts():
    h = L.cow_history({"last_calving": "2026-02-01", "ia1": "2026-04-01", "iaf": "2026-04-01"}, TODAY, CFG)
    assert [x["forecast"] for x in h] == [False, False, True, True]
    assert h[1]["kind"] == "pregnant"                                # IA fécondante fusionnée avec l'IA n°1


def test_cow_history_uses_event_records():
    cow = {"last_calving": "2026-02-01", "ia1": "2026-04-01", "iaf": "2026-04-01"}
    events = [
        {"event_type": "calving", "event_date": "2026-02-01", "legacy_field": "last_calving"},
        {"event_type": "insemination", "event_date": "2026-04-01", "legacy_field": "ia1"},
        {"event_type": "insemination", "event_date": "2026-04-01", "legacy_field": "iaf"},
        {"event_type": "treatment", "event_date": "2026-05-01", "details": "Mammite"},
    ]
    history = L.cow_history(cow, TODAY, CFG, events)
    actual = [event for event in history if not event["forecast"]]

    assert len(actual) == 3
    assert actual[1]["label"] == "IA / SN n°1 — fécondante (gestation)"
    assert actual[2]["label"] == "Traitement — Mammite"


def test_cow_milk_stats():
    recs = [{"day": "2026-11-12", "liters": 20}, {"day": "2026-11-11", "liters": 30}, {"day": "2026-09-01", "liters": 10}]
    s = L.cow_milk_stats(recs, TODAY)
    assert s["n"] == 3 and s["avg"] == 20.0 and s["avg7"] == 25.0 and s["best"] == 30
    assert L.cow_milk_stats([], TODAY)["avg"] is None
