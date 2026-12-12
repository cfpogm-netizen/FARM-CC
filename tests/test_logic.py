"""Vérifie le moteur de calcul (valeurs de référence relevées dans le classeur Excel d'origine)."""
import math
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import date
from backend.core import logic as L

CFG = dict(L.DEFAULT_SETTINGS)


def test_calving_and_dry_dates():
    st = L.cow_status({"iaf": "2025-03-12"}, date(2026, 11, 11), CFG)
    assert st["exp_calving"] == date(2025, 12, 19) and st["exp_dry"] == date(2025, 10, 20)


def test_insemination_alert():
    st = L.cow_status({"last_calving": "2026-08-01"}, date(2026, 11, 11), CFG)
    assert "ALERTE INSÉMINATION" in st["alerts"]
    assert not L.cow_status({"last_calving": "2026-08-01", "iaf": "2026-10-01"}, date(2026, 11, 11), CFG)["alerts"][:1] == ["ALERTE INSÉMINATION"]


def test_milk_per_animal():
    r = {"lactating": 34, "delivered": 1431, "calves_milk": 100, "self_milk": 4.5}
    assert round(L.milk_per_animal(r), 2) == 45.16


def test_ration_matches_excel():
    feeds = [{"ms": 43.36, "ufl": 0.96, "pdin": 40.04, "pdie": 103, "uel": .91, "p": .41, "ca": .22, "cb": 20.64, "price": 16, "qty": 10}]
    r = L.ration_totals(feeds, CFG)
    assert round(r["ms"], 3) == 4.336 and r["cost"] == 160


def test_group_needs_and_optimizer_are_consistent():
    group = {"id": 1, "name": "G1", "weight": 600, "milk_target": 30, "intake_min": 16, "intake_max": 22}
    feeds = [
        {"id": 1, "name": "Maïs", "ms": 88, "ufl": 1.08, "pdin": 105, "pdie": 110, "p": 3.6, "ca": 0.9, "cb": 3, "price": 8, "qty": 10},
        {"id": 2, "name": "Tourteau", "ms": 90, "ufl": 1.2, "pdin": 200, "pdie": 180, "p": 5.2, "ca": 12, "cb": 10, "price": 30, "qty": 10},
        {"id": 3, "name": "Foin", "ms": 88, "ufl": 0.7, "pdin": 70, "pdie": 80, "p": 2.5, "ca": 4.2, "cb": 30, "price": 5, "qty": 10},
    ]
    needs = L.group_nutrient_needs(CFG, group)
    assert needs["ufl"] > 0 and needs["pdin"] > 0

    result = L.optimize_ration(feeds, CFG, group)
    assert result["status"] == "optimal"
    assert result["milk_achieved"] == 30.0
    assert 16 <= result["total_ms"] <= 22
    assert math.isclose(sum(item["%_ms"] for item in result["per_feed"]), 100.0, rel_tol=1e-6)
    for nutrient in ("ufl", "pdin", "pdie", "p", "ca"):
        assert result["totals"][nutrient] >= needs[nutrient] - 1e-6


def test_optimizer_uses_comparable_milk_capacity_for_limiting_nutrient():
    group = {"id": 1, "name": "G1", "weight": 600, "milk_target": 0, "intake_min": 10, "intake_max": 12}
    needs = L.group_nutrient_needs(CFG, group)
    margins = {"ufl": 5, "pdin": 1000, "pdie": 1000, "p": 10, "ca": 1000}
    nutrients_per_kg = {name: (needs[name] + margins[name]) / 10 for name in margins}
    feeds = [
        {"id": feed_id, "name": f"Feed {feed_id}", "ms": 100, "cb": 20, "price": price, "qty": 1,
         **nutrients_per_kg}
        for feed_id, price in ((1, 1), (2, 2))
    ]

    result = L.optimize_ration(feeds, CFG, group)

    assert result["status"] == "optimal"
    assert math.isclose(result["supply_vs_need"]["ufl"]["margin"], 5, abs_tol=1e-6)
    assert math.isclose(result["supply_vs_need"]["p"]["margin"], 10, abs_tol=1e-6)
    assert result["limiting"] == "p"


def test_optimizer_does_not_report_zero_cost_per_litre_when_infeasible():
    group = {"id": 1, "name": "G1", "weight": 600, "milk_target": 20, "intake_min": 10, "intake_max": 12}
    feeds = [
        {"id": feed_id, "name": f"Feed {feed_id}", "ms": 100, "cb": 20, "price": price, "qty": 1,
         "ufl": 0, "pdin": 0, "pdie": 0, "p": 0, "ca": 0}
        for feed_id, price in ((1, 1), (2, 2))
    ]

    result = L.optimize_ration(feeds, CFG, group)

    assert result["status"] == "infeasible"
    assert result["milk_achieved"] == 0
    assert result["cost_per_litre"] is None
    assert L.optimize_ration([], CFG, group)["cost_per_litre"] is None
