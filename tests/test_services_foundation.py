from datetime import date

from services.core import (
    DEFAULT_GROWTH_TARGETS,
    drying_off_date,
    expected_calving_date,
    get_category,
    get_category_substate,
    gmq,
    gmq_between_weighings,
    gmq_per_category,
    months_between,
    pen_occupancy,
    suggest_pen,
    update_categories,
)
from services.nutrition import (
    DEFAULT_REFERENCE,
    PHYSIOLOGICAL_STATES,
    feed_analysis,
    group_needs,
    intake_capacity,
    optimize_ration,
    ration_balance,
    ration_coverage,
    reference_values,
    requirements,
)
from services.repro import (
    ai_is_fertile,
    ai_per_conception,
    calving_interval,
    calving_to_conception,
    calving_to_first_ai,
    fertile_ai_events,
    first_service_conception_rate,
    herd_pregnancy_rate,
    interval_between_ai,
    overall_conception_rate,
    period_bounds,
)
from tests.fixtures import build_animal


def test_months_between_and_category_boundaries():
    assert months_between(date(2024, 1, 15), date(2024, 4, 15)) == 3
    assert get_category(build_animal(birth_date=date(2024, 1, 15)), date(2024, 4, 15)) == "C2"
    assert get_category(build_animal(birth_date=date(2023, 1, 15)), date(2024, 1, 15)) == "C5"


def test_pregnancy_and_heifer_substate_logic():
    animal = build_animal(
        birth_date=date(2023, 1, 15),
        repro_events=[
            {"event_type": "ai", "date": "2024-01-05"},
            {"event_type": "pregnancy_check", "date": "2024-01-28"},
        ],
    )
    assert get_category_substate(animal, date(2024, 1, 30)) == "C5-B"

    pregnant = build_animal(
        birth_date=date(2023, 1, 15),
        is_pregnant_confirmed=True,
        expected_calving_date=date(2024, 6, 15),
    )
    assert get_category(pregnant, date(2024, 1, 15)) == "C6"
    assert get_category_substate(pregnant, date(2024, 6, 5)) == "C6-B"


def test_reproduction_date_helpers():
    assert expected_calving_date(date(2024, 1, 10)) == date(2024, 10, 19)
    assert drying_off_date(date(2024, 10, 19)) == date(2024, 8, 20)


def test_category_boundaries_and_pen_suggestions():
    assert get_category(build_animal(birth_date=date(2024, 1, 15)), date(2024, 4, 15)) == "C2"
    assert get_category(build_animal(birth_date=date(2023, 1, 15)), date(2024, 1, 15)) == "C5"
    assert suggest_pen("C3") == "PEN-03"

    animal = build_animal(
        birth_date=date(2023, 1, 15),
        current_category_code="C4",
        repro_events=[{"event_type": "pregnancy_check", "date": "2024-01-10"}],
    )
    result = update_categories([animal], date(2024, 1, 20))
    assert result["updates"] and result["updates"][0]["to"] == "C5"
    assert animal["current_category_code"] == "C5"
    assert get_category_substate(animal, date(2024, 1, 20)) == "C5-B"

    pens = [{"id": 1, "code": "A01", "capacity": 10}, {"id": 2, "code": "A02", "capacity": 8}]
    animals = [{"id": 1, "current_pen_id": 1}, {"id": 2, "current_pen_id": 1}, {"id": 3, "current_pen_id": 2}]
    occupancy = pen_occupancy(pens, animals)
    assert occupancy[0]["occupied"] == 2 and occupancy[0]["available"] == 8


def test_growth_module_gmq_and_targets():
    assert abs(gmq(30, "2024-01-01", 50, "2024-01-11") - 2000.0) < 1e-6

    weights = [
        {"animal_id": 9, "date": "2024-01-01", "weight_kg": 30},
        {"animal_id": 9, "date": "2024-01-11", "weight_kg": 50},
        {"animal_id": 9, "date": "2024-02-01", "weight_kg": 80},
    ]
    trend = gmq_between_weighings(weights)
    assert len(trend) == 2
    assert abs(trend[0]["gmq_g_day"] - 2000.0) < 1e-6

    animal = {
        "id": 9,
        "birth_date": "2024-01-01",
        "weights": weights,
    }
    result = gmq_per_category(animal, weights)
    assert result[0]["category"] == "C1"
    assert "gmq_g_day" in result[0]
    assert DEFAULT_GROWTH_TARGETS["C1"]["min_gmq_g_day"] == 500


def test_reproduction_service_calculations():
    events = [
        {"event_type": "ai", "date": "2024-01-05"},
        {"event_type": "ai", "date": "2024-02-04"},
        {"event_type": "pregnancy_check", "date": "2024-03-04", "result": "positive"},
        {"event_type": "calving", "date": "2023-11-22"},
    ]

    assert interval_between_ai(events)[0]["days"] == 30
    assert calving_to_first_ai(events, "2023-11-22") == 44
    assert calving_to_conception(events, "2023-11-22") == 103
    intervals = calving_interval([
        {"event_type": "calving", "date": "2023-11-22"},
        {"event_type": "calving", "date": "2024-11-20"},
        {"event_type": "calving", "date": "2025-11-15"},
    ])
    assert intervals[0]["days"] == 364
    assert intervals[1]["days"] == 360

    assert ai_is_fertile(events[0], events) is False
    assert ai_is_fertile(events[1], events) is True
    fertile = fertile_ai_events(events)
    assert len(fertile) == 1
    assert fertile[0]["ai_event"]["date"] == "2024-02-04"

    herd = [
        {"id": 1, "repro_events": [
            {"event_type": "ai", "date": "2024-01-05"},
            {"event_type": "pregnancy_check", "date": "2024-01-28", "result": "positive"},
        ]},
        {"id": 2, "repro_events": [
            {"event_type": "ai", "date": "2024-02-10"},
            {"event_type": "ai", "date": "2024-03-08"},
            {"event_type": "pregnancy_check", "date": "2024-04-01", "result": "positive"},
        ]},
        {"id": 3, "repro_events": [
            {"event_type": "ai", "date": "2024-05-01"},
            {"event_type": "pregnancy_check", "date": "2024-06-02", "result": "negative"},
        ]},
    ]
    assert round(first_service_conception_rate(herd), 2) == 33.33
    assert round(overall_conception_rate(herd), 2) == 50.0
    assert round(ai_per_conception(herd), 2) == 2.0
    assert round(herd_pregnancy_rate(herd), 2) == 66.67

    assert period_bounds("2024-05-15", "month") == (date(2024, 5, 1), date(2024, 5, 31))
    assert period_bounds("2024-05-15", "semester") == (date(2024, 1, 1), date(2024, 6, 30))
    assert round(overall_conception_rate(herd, "year", "2024-01-15"), 2) == 50.0


def test_nutrition_requirements_and_ration_engine():
    early = requirements(650, 30, 4.0, 3.2, "early_lactation", 0)
    assert early["ufl"] == 18.72
    assert early["ca"] == 148.33
    assert PHYSIOLOGICAL_STATES["dry_period"]["milk_kg"] == 0
    assert intake_capacity(650, 30, "early_lactation") == 28.45
    coverage = ration_coverage([
        {"kg_dm": 10, "ufl": 1.2, "pdin": 120, "pdie": 110, "ca": 7.5, "p": 6.5, "mg": 2.0},
    ], {"ufl": 20, "pdin": 240, "pdie": 220, "ca": 15, "p": 13, "mg": 4})
    assert coverage["coverage_pct"]["ufl"] == 60.0

    feed = feed_analysis({"name": "Maïs", "qty": 10, "ms": 88, "ufl": 1.08, "pdin": 105, "pdie": 110, "ca": 0.9, "p": 3.6, "mg": 0.3})
    assert feed["kg_dm"] == 8.8
    assert group_needs({"weight": 600, "milk_target": 30}, {})["ufl"] > 0
    group = {"id": 1, "name": "G1", "weight": 600, "milk_target": 30, "intake_min": 16, "intake_max": 22}
    result = optimize_ration([
        {"id": 1, "name": "Maïs", "ms": 88, "ufl": 1.08, "pdin": 105, "pdie": 110, "p": 3.6, "ca": 0.9, "cb": 3, "price": 8, "qty": 10},
        {"id": 2, "name": "Tourteau", "ms": 90, "ufl": 1.2, "pdin": 200, "pdie": 180, "p": 5.2, "ca": 12, "cb": 10, "price": 30, "qty": 10},
        {"id": 3, "name": "Foin", "ms": 88, "ufl": 0.7, "pdin": 70, "pdie": 80, "p": 2.5, "ca": 4.2, "cb": 30, "price": 5, "qty": 10},
    ], group)
    assert result["status"] == "optimal"
    assert result["milk_achieved"] == 30.0
    assert ration_balance([
        {"qty": 10, "ms": 88, "ufl": 1.08, "pdin": 105, "pdie": 110, "ca": 0.9, "p": 3.6, "cb": 3, "price": 8},
    ], group)["ms"] > 0


def test_nutrition_reference_overrides_come_from_the_database_seed():
    baseline = requirements(650, 30, 4.0, 3.2, "early_lactation", 0)
    assert baseline["ufl"] == 18.72

    reference = {"maintenance": {"ufl": 6.0}}
    assert requirements(650, 30, 4.0, 3.2, "early_lactation", 0, reference=reference)["ufl"] > baseline["ufl"]
    assert reference_values(reference)["per_litre"]["ufl"] == DEFAULT_REFERENCE["per_litre"]["ufl"]

    assert intake_capacity(650, 30, "early_lactation") == 28.45
    assert intake_capacity(650, 30, "early_lactation", reference={"intake_per_litre": {"early_lactation": 0.5}}) == 29.95
