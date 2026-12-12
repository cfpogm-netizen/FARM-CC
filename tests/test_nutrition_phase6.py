"""Tests de la phase 6 : rations d'élevage, limites de lait et alertes nutrition."""
from datetime import date

import pytest

from services.nutrition import (
    calf_ration,
    growth_requirement,
    max_milk_limits,
    nutrition_alerts,
)

CONCENTRATE = {"id": 1, "name": "Concentré", "ms": 88, "ufl": 1.1, "pdin": 210,
               "pdie": 170, "ca": 5, "p": 22, "price": 0.30, "qty": 500}
HAY = {"id": 2, "name": "Foin", "ms": 50, "ufl": 0.7, "pdin": 10, "pdie": 8,
       "ca": 9, "p": 3, "cb": 35, "price": 0.08, "qty": 2000}


# ---------------------------------------------------------------- besoins
def test_growth_requirement_scales_with_gain():
    low = growth_requirement("C2", 250, 400)
    high = growth_requirement("C2", 250, 900)
    for nutrient in ("ufl", "pdin", "pdie", "p", "ca"):
        assert high[nutrient] > low[nutrient]
        assert low[nutrient] > 0
    # 250 kg : capacités d'ingestion MS attendues (3 % et 4,5 % du poids)
    assert low["intake_min_kg_dm"] == 7.5
    assert low["intake_max_kg_dm"] == 11.25
    # Le gain est reporté tel quel
    assert high["gain_kg_day"] == 0.9


def test_growth_requirement_uses_db_reference_growth_key():
    reference = {"growth": {"pdin_per_kg_gain": 100.0}}
    need = growth_requirement("C3", 400, 800, reference)
    baseline = growth_requirement("C3", 400, 800)
    # écart = (100 - 45) * 0,8 kg de gain, arrondi à 2 décimales de chaque côté
    assert need["pdin"] - baseline["pdin"] == pytest.approx((100.0 - 45.0) * 0.8, abs=0.05)


# ---------------------------------------------------------------- rations
def test_calf_ration_c2_feasible():
    result = calf_ration([CONCENTRATE, HAY], "C2", 250, 700)
    assert result["status"] == "optimal"
    assert 7.5 <= result["total_ms"] <= 11.25
    assert result["cost"] > 0
    for entry in result["supply_vs_need"].values():
        assert entry["ok"], entry
    assert [f["name"] for f in result["per_feed"] if f["kg_dm"] > 0]  # au moins un aliment


def test_calf_ration_infeasible_points_at_protein():
    result = calf_ration([HAY], "C2", 250, 700)
    assert result["status"] == "infeasible"
    # Le foin seul ne couvre ni PDIN ni PDIE : c'est l'un des deux qui est limitant.
    assert result["limiting"] in ("pdin", "pdie")


def test_calf_ration_no_feeds_available():
    result = calf_ration([], "C4", 350, 600)
    assert result["status"] == "infeasible"
    assert result["per_feed"] == []


# ---------------------------------------------------------------- lait max
def test_max_milk_limits_lowest_is_limiting():
    limits = max_milk_limits(
        totals={"ufl": 30.0, "pdin": 200.0},
        needs={"ufl": 15.5, "pdin": 150.0},
        total_dm_kg=15.0,
        intake_capacity_kg=30.0,
    )
    assert limits["limiting"] == "by_protein"
    assert limits["by_protein"] == pytest.approx(1.0)
    assert limits["by_energy"] > limits["by_protein"]
    assert limits["max_milk_l_day"] == limits["by_protein"]


def test_max_milk_limits_capacity_can_limit():
    limits = max_milk_limits(
        totals={"ufl": 60.0, "pdin": 500.0},
        needs={"ufl": 10.0, "pdin": 50.0},
        total_dm_kg=28.0,
        intake_capacity_kg=30.0,
    )
    # Capacité : (30 - 28) kg MS / 0,45 kg MS/L = 4,4 L — plus faible que l'énergie (100 L)
    assert limits["limiting"] == "by_capacity"


# ---------------------------------------------------------------- alertes
def test_nutrition_alert_analysis_too_old():
    today = date(2026, 11, 16)
    old = [{"id": 1, "name": "Foin", "analysis_date": "2026-03-01"}]
    alerts = nutrition_alerts(old, today=today)
    assert [a["type"] for a in alerts] == ["analysis_too_old"]

    fresh = [{"id": 2, "name": "Orge", "analysis_date": "2026-06-01"}]
    assert nutrition_alerts(fresh, today=today) == []


def test_nutrition_alert_ration_over_capacity():
    ration = {"status": "optimal", "total_ms": 32.0,
              "supply_vs_need": {"pdin": {"needed": 100, "supply": 120},
                                 "pdie": {"needed": 100, "supply": 120}}}
    alerts = nutrition_alerts([], ration_result=ration, group={"intake_max": 30.0})
    types = {a["type"] for a in alerts}
    assert "ration_over_capacity" in types
    assert [a for a in alerts if a["type"] == "ration_over_capacity"][0]["severity"] == "critical"


def test_nutrition_alert_protein_imbalance():
    ration = {"status": "optimal", "total_ms": 25.0,
              "supply_vs_need": {"pdin": {"needed": 100, "supply": 150},
                                 "pdie": {"needed": 100, "supply": 100}}}
    alerts = nutrition_alerts([], ration_result=ration, group={"intake_max": 30.0})
    assert [a for a in alerts if a["type"] == "protein_imbalance"]

    balanced = {"status": "optimal", "total_ms": 25.0,
                "supply_vs_need": {"pdin": {"needed": 100, "supply": 120},
                                   "pdie": {"needed": 100, "supply": 115}}}
    assert not [a for a in nutrition_alerts([], ration_result=balanced) if a["type"] == "protein_imbalance"]


# ---------------------------------------------------------------- base de données
def test_db_seeds_growth_reference_and_feed_analysis_date():
    import pathlib
    import tempfile

    from backend.core.db import DB

    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "test.db")
        try:
            reference = db.inra_requirements()
            assert "pdin_per_kg_gain" in reference["growth"]
            columns = {row["name"] for row in db.con.execute("PRAGMA table_info(feeds)")}
            assert "analysis_date" in columns
        finally:
            db.con.close()


def test_db_save_ration_persists_items_and_ignores_unknown_feeds():
    import pathlib
    import tempfile

    from backend.core.db import DB

    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "test.db")
        try:
            hay = db.insert("feeds", {"name": "Foin", "ms": 50, "price": 0.08})
            conc = db.insert("feeds", {"name": "Concentré", "ms": 88, "price": 0.30})
            ration_id = db.save_ration(
                "Vaches 305+",
                [{"id": hay, "name": "Foin", "kg_brut": 9.5, "kg_ms": 4.75},
                 {"id": conc, "name": "Concentré", "kg_brut": 6.2, "kg_ms": 5.46},
                 {"id": 999, "name": "Inconnu", "kg_brut": 1.0},          # aliment inconnu
                 {"id": hay, "name": "Foin", "kg_as_fed": 0.0}],          # quantité nulle
                "2026-11-16", notes="Ration optimisée, statut optimal", physio_state="early_lactation")
            assert ration_id > 0
            ration = next(r for r in db.rows("rations") if r["id"] == ration_id)
            assert ration["group_name"] == "Vaches 305+"
            assert ration["date"] == "2026-11-16"
            items = db.con.execute(
                "SELECT * FROM ration_items WHERE ration_id=? ORDER BY feed_id", (ration_id,)).fetchall()
            assert [(i["feed_id"], i["kg_as_fed"]) for i in items] == [(hay, 9.5), (conc, 6.2)]
        finally:
            db.con.close()


def test_db_import_feeds_csv_upserts_by_name():
    import csv
    import pathlib
    import tempfile

    from backend.core.db import DB

    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "test.db")
        try:
            existing = db.insert("feeds", {"name": "Foin", "ms": 50, "price": 0.08})
            path = pathlib.Path(folder) / "feeds.csv"
            with open(path, "w", newline="", encoding="utf-8") as target:
                writer = csv.writer(target)
                writer.writerow(["name", "ms", "ufl", "pdin", "price", "analysis_date"])
                writer.writerow(["Foin", "55", "0,7", "10", "0,09", "2026-10-01"])  # connu : mise à jour
                writer.writerow(["Luzerne", "90", "1,05", "40", "0,12", "2026-11-01"])  # nouveau
            assert db.import_feeds_csv(path) == 2
            by_name = {row["name"]: row for row in db.rows("feeds")}
            assert by_name["Foin"]["id"] == existing, "l'upsert ne doit pas dupliquer"
            assert by_name["Foin"]["ms"] == 55.0
            assert by_name["Foin"]["analysis_date"] == "2026-10-01"
            assert by_name["Luzerne"]["ufl"] == 1.05
        finally:
            db.con.close()
