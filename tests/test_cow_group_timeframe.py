"""Période (phase de lactation) des groupes, saisie à la création/modification."""
from __future__ import annotations

import pathlib
import sqlite3
import tempfile

import pytest

from backend.core.db import DB
from services.ration_planner import timeframe_for_state
from backend import schema


def _db(folder: str) -> DB:
    return DB(pathlib.Path(folder) / "herd.db")


def test_group_has_timeframe_column_and_seeded_phases():
    with tempfile.TemporaryDirectory() as folder:
        db = _db(folder)
        try:
            columns = {row["name"] for row in db.con.execute("PRAGMA table_info(cow_groups)")}
            assert "physio_state" in columns

            db.ensure_default_cow_groups()
            groups = {row["name"]: row for row in db.rows("cow_groups")}
            assert groups["Haute production (30 L)"]["physio_state"] == "early_lactation"
            assert groups["Production moyenne (20 L)"]["physio_state"] == "mid_lactation"
            assert groups["Vaches taries (0 L)"]["physio_state"] == "dry_period"
        finally:
            db.con.close()


def test_existing_groups_are_backfilled_when_the_column_is_migrated():
    with tempfile.TemporaryDirectory() as folder:
        path = pathlib.Path(folder) / "herd.db"
        con = sqlite3.connect(path)
        con.execute(
            "CREATE TABLE cow_groups(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE,"
            " weight REAL, milk_target REAL, intake_min REAL, intake_max REAL)"
        )
        con.execute("INSERT INTO cow_groups(name, milk_target) VALUES('Vaches taries (0 L)', 0)")
        con.execute("INSERT INTO cow_groups(name, milk_target) VALUES('Haute production (30 L)', 30)")
        con.commit()
        con.close()

        db = DB(path)
        try:
            states = {row["name"]: row["physio_state"] for row in db.rows("cow_groups")}
            assert states["Vaches taries (0 L)"] == "dry_period"
            assert states["Haute production (30 L)"] == "early_lactation"
        finally:
            db.con.close()


def test_form_spec_exposes_required_timeframe_with_choices():
    spec = schema.spec("cow_groups")
    field = next(item for item in spec["fields"] if item["key"] == "physio_state")
    assert field["required"] is True
    assert set(item["value"] for item in field["choices"]) == {
        "early_lactation", "mid_lactation", "late_lactation", "dry_period",
    }
    assert schema.defaults("cow_groups")["physio_state"] == "early_lactation"

    clean = schema.coerce("cow_groups", {
        "name": "Lot test", "physio_state": "late_lactation", "weight": 600,
    })
    assert clean["physio_state"] == "late_lactation"

    with pytest.raises(ValueError):
        schema.coerce("cow_groups", {"name": "Lot test", "physio_state": "unknown"})


def test_timeframe_days_follow_the_configurable_phase_rules():
    rules = {
        "days": {"peak_max": 100, "declining_max": 200, "late_max": 300, "dry_before_calving": 45},
    }
    assert timeframe_for_state("early_lactation", rules)["start"] == 0
    assert timeframe_for_state("early_lactation", rules)["end"] == 100
    assert timeframe_for_state("mid_lactation", rules) == {
        "phase": 2, "state": "mid_lactation", "start": 101, "end": 200,
    }
    assert timeframe_for_state("late_lactation", rules)["start"] == 201
    assert timeframe_for_state("dry_period", rules)["days_before_calving"] == 45
    assert timeframe_for_state("", rules) is None
