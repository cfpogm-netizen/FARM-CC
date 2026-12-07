from datetime import date

from services.costs import (
    cost_per_cow_per_day,
    cost_per_litre,
    cost_totals,
    feed_share,
    margin,
    replacement_cost,
    scale_ration_to_pen,
)
from services.genealogy import flatten_pedigree, get_offspring, get_pedigree
from services.reports import build_report, compare


def test_genealogy_offspring_and_pedigree():
    animals = [
        {"id": 1, "number": "A1", "dam_id": None, "sire_id": 3, "sex": "F"},
        {"id": 2, "number": "A2", "dam_id": 1, "sire_id": 4, "sex": "F"},
        {"id": 3, "number": "S1", "dam_id": None, "sire_id": None, "sex": "M"},
        {"id": 4, "number": "S2", "dam_id": None, "sire_id": None, "sex": "M"},
        {"id": 5, "number": "A3", "dam_id": 1, "sire_id": 4, "sex": "F"},
    ]

    offspring = get_offspring(1, animals)
    assert [animal["number"] for animal in offspring] == ["A2", "A3"]
    assert get_offspring(None, animals) == []

    tree = get_pedigree(2, animals, depth=2)
    assert tree["animal"]["number"] == "A2"
    assert tree["dam"]["animal"]["number"] == "A1"
    assert tree["sire"]["animal"]["number"] == "S2"
    assert tree["dam"]["sire"]["animal"]["number"] == "S1"

    rows = flatten_pedigree(tree)
    assert rows[0]["level"] == 0 and rows[0]["number"] == "A2"
    assert any(row["level"] == 2 for row in rows)


def test_genealogy_handles_unknown_and_cycles():
    assert get_pedigree(99, [], depth=3)["animal"] is None
    cyclic = [
        {"id": 1, "number": "A1", "dam_id": 2, "sire_id": None},
        {"id": 2, "number": "A2", "dam_id": 1, "sire_id": None},
    ]
    tree = get_pedigree(1, cyclic, depth=5)
    assert tree["dam"]["animal"]["number"] == "A2"
    assert tree["dam"]["dam"]["animal"] is None


def test_cost_totals_and_kpis():
    rows = [
        {"category": "feed", "amount": 1200.0},
        {"category": "feed", "amount": 300.0},
        {"category": "vet", "amount": 250.0},
        {"category": "labor", "amount": 550.0},
    ]
    totals = cost_totals(rows)
    assert totals["by_category"]["feed"] == 1500.0
    assert totals["total"] == 2300.0

    assert cost_per_cow_per_day(2300, 50, 30) == 1.53
    assert cost_per_litre(2300, 10000) == 0.23
    assert feed_share(1500, 2300) == 65.22
    assert margin(4000, 2300) == 1700.0
    assert cost_per_cow_per_day(2300, 0, 30) is None
    assert cost_per_litre(2300, 0) is None
    assert feed_share(1500, 0) is None


def test_scale_ration_to_pen_and_replacement_cost():
    scaled = scale_ration_to_pen([
        {"id": 1, "name": "Maïs", "kg_ms": 5.0, "kg_brut": 5.7, "cost": 2.0},
        {"id": 2, "name": "Foin", "kg_ms": 4.0, "kg_brut": 4.5, "cost": 1.5},
    ], head_count=10, days=7)
    assert scaled["head_count"] == 10
    assert scaled["days"] == 7
    assert scaled["per_feed"][0]["kg_dm"] == 350.0
    assert scaled["per_feed"][0]["kg_as_fed"] == 399.0
    assert scaled["total_cost"] == 245.0

    entries = [
        {"date": "2024-01-10", "amount": 120.0},
        {"date": "2024-03-01", "amount": 200.0},
        {"date": "2024-09-01", "amount": 500.0},
    ]
    assert replacement_cost(entries, "2024-06-01") == {"total": 320.0, "entries": 2}
    assert replacement_cost(entries) == {"total": 820.0, "entries": 3}


def test_build_report_and_compare():
    report = build_report(
        "monthly", date(2024, 5, 1), date(2024, 5, 31),
        {"production": {"milk_total": 12500, "milk_per_cow_day": 21.4},
         "costs": {"cost_per_litre": 0.28, "total_cost": 3500}},
    )
    assert report["period"]["type"] == "monthly"
    assert report["period"]["days"] == 31
    assert report["indicators"]["milk_total"] == 12500

    previous = build_report(
        "monthly", date(2024, 4, 1), date(2024, 4, 30),
        {"production": {"milk_total": 12000, "milk_per_cow_day": 21.4},
         "costs": {"cost_per_litre": 0.31, "total_cost": 3400}},
    )
    rows = {row["key"]: row for row in compare(report, previous)}
    assert rows["milk_total"]["difference"] == 500
    assert rows["milk_total"]["better"] is True
    assert rows["cost_per_litre"]["better"] is True
    assert rows["total_cost"]["better"] is False
    assert rows["milk_per_cow_day"]["better"] is None
    assert rows["milk_per_cow_day"]["pct_change"] == 0.0


def test_build_report_validation():
    try:
        build_report("weekly", date(2024, 5, 1), date(2024, 5, 31))
    except ValueError as error:
        assert "invalide" in str(error)
    else:
        raise AssertionError("weekly should be rejected")

    try:
        build_report("monthly", date(2024, 5, 31), date(2024, 5, 1))
    except ValueError:
        pass
    else:
        raise AssertionError("reversed period should be rejected")
