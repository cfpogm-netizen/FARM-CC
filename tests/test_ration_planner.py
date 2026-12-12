"""Tests du rationnement par phase (module pur ``services.ration_planner``)."""
from datetime import date, timedelta

import pytest

from services.ration_planner import (
    aggregate_rations,
    build_constraints,
    calculate_ration,
    normalize_rules,
    phase_rules_for,
    resolve_phase,
    total_dry_matter,
)


def test_schema_adds_group_link_and_feed_category_and_seeds_phase_rules():
    import pathlib
    import tempfile

    from backend.core.db import DB

    folder = tempfile.mkdtemp()
    db = DB(pathlib.Path(folder) / "herd.db")
    try:
        cow_columns = {row["name"] for row in db.con.execute("PRAGMA table_info(cows)")}
        feed_columns = {row["name"] for row in db.con.execute("PRAGMA table_info(feeds)")}
        assert {"group_id"} <= cow_columns
        assert {"category"} <= feed_columns
        rules = db.inra_requirements()["phase_rules"]
        assert rules["phases"]["1"]["ufl_per_kg_dm"] == 0.70

        # les aliments de la liste de référence sont classés une fois, sans écraser
        # le choix de l'utilisateur lors des synchronisations suivantes
        db.sync_fodder_feeds_to_ration()
        hay = next(row for row in db.rows("feeds") if row["fodder_idx"] == 10)
        assert hay["category"] == "hay"
        db.update("feeds", hay["id"], {"category": "forage"})
        db.sync_fodder_feeds_to_ration()
        assert next(row for row in db.rows("feeds")
                    if row["fodder_idx"] == 10)["category"] == "forage"
    finally:
        db.con.close()

TODAY = date(2026, 11, 22)


def _feeds_for_phase(phase, pdin_ufl=120.0):
    """Trois aliments dont chaque kg MS atteint la cible de la phase.

    Le solveur reste libre de répartir les catégories imposées ; tous les aliments ont
    donc la même valeur nutritionnelle pour que le test porte sur les contraintes.
    """
    rules = phase_rules_for(phase)
    ufl = float(rules["ufl_per_kg_dm"])
    pdin = pdin_ufl * ufl
    return [
        {"id": 1, "name": "Concentré", "category": "concentrate", "dm_pct": 88.0,
         "ufl": ufl, "pdin": pdin, "pdie": pdin * 0.9, "price_per_kg": 0.54},
        {"id": 2, "name": "Foin", "category": "hay", "dm_pct": 88.0,
         "ufl": ufl, "pdin": pdin, "pdie": pdin * 0.9, "price_per_kg": 0.45},
        {"id": 3, "name": "Ensilage", "category": "forage", "dm_pct": 32.0,
         "ufl": ufl, "pdin": pdin, "pdie": pdin * 0.9, "price_per_kg": 0.16},
    ]


# --------------------------------------------------------------------------- phase
def test_phase_boundaries_follow_90_225_300_days():
    def phase(dim):
        return resolve_phase(last_calving=TODAY - timedelta(days=dim), today=TODAY)["phase"]

    assert phase(0) == 1
    assert phase(90) == 1
    assert phase(91) == 2
    assert phase(225) == 2
    assert phase(226) == 3
    assert phase(300) == 3
    assert phase(400) == 3          # sans gestation : reste en phase 3
    assert phase(600) == 3


def test_dry_phase_boundaries_at_60_and_61_days_before_calving():
    def phase(days_to_calving):
        return resolve_phase(
            last_calving=TODAY - timedelta(days=150),
            expected_calving=TODAY + timedelta(days=days_to_calving),
            today=TODAY,
        )["phase"]

    assert phase(60) == 4
    assert phase(61) == 2      # 150 j de lactation, hors tarissement
    assert phase(10) == 4


def test_dry_phase_overrides_lactation_phase():
    resolved = resolve_phase(
        last_calving=TODAY - timedelta(days=30),
        expected_calving=TODAY + timedelta(days=30),
        today=TODAY,
    )
    assert resolved["phase"] == 4
    assert resolved["days_in_milk"] == 30
    assert resolved["days_to_calving"] == 30


def test_expected_calving_derived_from_insemination_date():
    resolved = resolve_phase(
        last_calving=TODAY - timedelta(days=238),
        insemination_date=TODAY - timedelta(days=238),
        today=TODAY,
        gestation_days=283,
    )
    assert resolved["expected_calving"] == (TODAY + timedelta(days=45)).isoformat()
    assert resolved["expected_calving_source"] == "insemination"
    assert resolved["phase"] == 4


def test_missing_dates_are_named_not_guessed():
    resolved = resolve_phase(today=TODAY)
    assert resolved["phase"] is None
    assert resolved["missing"] == ["last_calving"]


def test_new_calving_resets_the_phase():
    old = resolve_phase(last_calving=TODAY - timedelta(days=300), today=TODAY)
    new = resolve_phase(last_calving=TODAY - timedelta(days=3), today=TODAY)
    assert old["phase"] == 3
    assert new["phase"] == 1


def test_phase_thresholds_come_from_settings():
    rules = normalize_rules(settings={"phase1_max_days": 60})
    assert rules["days"]["peak_max"] == 60
    assert resolve_phase(last_calving=TODAY - timedelta(days=70), today=TODAY,
                         rules=rules)["phase"] == 2


# --------------------------------------------------------------------------- règles
def test_default_phase_rules_match_the_specification():
    expected = {
        1: ([115, 145], 0.70, 60, 16, 24),
        2: ([105, 135], 0.60, 40, 20, 40),
        3: ([75, 132], 0.50, 20, 40, 40),
        4: ([62, 130], 0.40, 20, 60, 20),
    }
    for phase, (ratio, ufl, concentrate, hay, remainder) in expected.items():
        rules = phase_rules_for(phase)
        assert rules["pdin_ufl"] == ratio
        assert rules["ufl_per_kg_dm"] == ufl
        assert (rules["concentrate_pct"], rules["hay_pct"], rules["remainder_pct"]) == (
            concentrate, hay, remainder)


def test_constraints_convert_percentages_to_dry_matter_kg():
    constraints = build_constraints(1, 20.0)
    assert constraints["concentrate_kg_dm"] == pytest.approx(12.0)
    assert constraints["hay_kg_dm"] == pytest.approx(3.2)
    assert constraints["remainder_kg_dm"] == pytest.approx(4.8)
    assert constraints["ufl_kg_dm_range"] == pytest.approx((0.65, 0.75))


def test_total_dry_matter_reuses_intake_capacity():
    # 650 kg, 30 L, début de lactation : 6,5 × 2,3 + 0,45 × 30 = 28,45 kg MS
    assert total_dry_matter(1, 650, 30) == pytest.approx(28.45)
    # les bornes du groupe restent prioritaires
    assert total_dry_matter(1, 650, 30, intake_max=22) == pytest.approx(22.0)
    assert total_dry_matter(1, 650, 30, intake_min=30) == pytest.approx(30.0)


# --------------------------------------------------------------------------- solveur
@pytest.mark.parametrize("phase,milk", [(1, 30), (2, 20), (3, 10), (4, 0)])
def test_each_phase_yields_a_ration_within_its_targets(phase, milk):
    days_in_milk = {1: 30, 2: 150, 3: 250, 4: 250}[phase]
    dry_date = {"expected_calving": TODAY + timedelta(days=30)} if phase == 4 else {}
    result = calculate_ration(
        last_calving=TODAY - timedelta(days=days_in_milk),
        weight_kg=650,
        milk_kg=milk,
        feeds=_feeds_for_phase(phase),
        today=TODAY,
        **dry_date,
    )
    assert result["status"] == "optimal", result.get("conflicts")
    assert result["phase"] == phase
    assert all(check["ok"] for check in result["checks"])

    targets = phase_rules_for(phase)
    assert result["achieved"]["pdin_ufl"] == pytest.approx(120.0, abs=1.0)
    assert result["achieved"]["ufl_per_kg_dm"] == pytest.approx(targets["ufl_per_kg_dm"], abs=1e-3)
    assert result["achieved"]["concentrate_pct"] == pytest.approx(targets["concentrate_pct"], abs=0.5)
    assert result["achieved"]["hay_pct"] == pytest.approx(targets["hay_pct"], abs=0.5)
    assert result["achieved"]["remainder_pct"] == pytest.approx(targets["remainder_pct"], abs=0.5)

    total_dm = sum(item["kg_dm"] for item in result["per_feed"])
    assert total_dm == pytest.approx(result["total_dm_kg"], abs=0.01)
    assert result["cost"] > 0


def test_solver_prefers_the_cheapest_feed_of_a_category():
    feeds = _feeds_for_phase(1)
    cheap = {**feeds[0], "id": 99, "name": "Concentré bon marché", "price_per_kg": 0.10}
    result = calculate_ration(
        last_calving=TODAY - timedelta(days=30), weight_kg=650, milk_kg=30,
        feeds=feeds + [cheap], today=TODAY,
    )
    assert result["status"] == "optimal"
    used = {item["id"] for item in result["per_feed"]}
    assert 99 in used
    assert 1 not in used


# --------------------------------------------------------------------------- conflits
def test_impossible_category_returns_structured_conflict_and_proposal():
    result = calculate_ration(
        last_calving=TODAY - timedelta(days=30), weight_kg=650, milk_kg=30,
        feeds=[{"id": 3, "name": "Ensilage", "category": "forage", "dm_pct": 32.0,
                "ufl": 0.7, "pdin": 84, "pdie": 70, "price_per_kg": 0.16}],
        today=TODAY,
    )
    assert result["status"] == "infeasible"
    keys = {conflict["key"] for conflict in result["conflicts"]}
    assert {"concentrate_pct", "hay_pct"} <= keys
    for conflict in result["conflicts"]:
        assert "required" in conflict and "achieved" in conflict and conflict["reason"]
    assert set(result["proposal"]) >= {
        "concentrate_pct", "hay_pct", "remainder_pct", "ufl_per_kg_dm_tolerance"}
    assert result["proposal"]["remainder_pct"] == pytest.approx(100.0, abs=0.5)


def test_no_classified_feed_returns_infeasible():
    result = calculate_ration(
        last_calving=TODAY - timedelta(days=30), weight_kg=650, milk_kg=30,
        feeds=[{"id": 1, "name": "Minéral", "category": "", "dm_pct": 95.0,
                "ufl": 0.0, "pdin": 0.0}],
        today=TODAY,
    )
    assert result["status"] == "infeasible"
    assert result["conflicts"][0]["key"] == "feeds"


def test_missing_inputs_are_reported_not_guessed():
    no_dates = calculate_ration(weight_kg=650, milk_kg=30,
                                feeds=_feeds_for_phase(1), today=TODAY)
    assert no_dates["status"] == "missing_data"
    assert "last_calving" in no_dates["missing"]

    no_weight = calculate_ration(last_calving=TODAY - timedelta(days=30), milk_kg=30,
                                 feeds=_feeds_for_phase(1), today=TODAY)
    assert no_weight["status"] == "missing_data"
    assert no_weight["missing"] == ["weight_kg"]


# --------------------------------------------------------------------------- groupe
def test_group_ration_aggregates_individual_rations():
    one = calculate_ration(last_calving=TODAY - timedelta(days=30), weight_kg=650,
                           milk_kg=30, feeds=_feeds_for_phase(1), today=TODAY)
    two = calculate_ration(last_calving=TODAY - timedelta(days=60), weight_kg=600,
                           milk_kg=30, feeds=_feeds_for_phase(1), today=TODAY)
    group = aggregate_rations([one, two])
    assert group["status"] == "optimal"
    assert group["heads"] == 2
    assert group["phase"] == 1
    assert group["total_dm_kg"] == pytest.approx(one["total_dm_kg"] + two["total_dm_kg"], abs=0.01)
    assert group["cost"] == pytest.approx(one["cost"] + two["cost"], abs=0.02)
    for item in group["per_feed"]:
        singles = [entry["kg_as_fed"] for row in (one, two)
                   for entry in row["per_feed"] if entry["id"] == item["id"]]
        assert item["kg_as_fed"] == pytest.approx(sum(singles), abs=0.01)
