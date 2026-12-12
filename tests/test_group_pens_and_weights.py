"""Parcs = groupes, poids des vaches et affectation automatique par période."""
from __future__ import annotations

import pathlib
import tempfile
from datetime import date, timedelta

from backend.core.db import DB
from backend.api import FarmApi

TODAY = date(2026, 11, 23)


def _api(folder: str):
    db = DB(pathlib.Path(folder) / "herd.db")
    db.ensure_default_cow_groups()
    # frontend="test" : sans le thread heartbeat, qui garde un handle SQLite
    # ouvert et casse le nettoyage TemporaryDirectory sous Windows (WinError 32).
    return db, FarmApi(db, frontend="test")


def _days_ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def test_one_pen_per_group_with_group_name():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            data = api.pens()
            groups = data["groups"]
            pens = data["pens"]
            nursrie_pens = [pen for pen in pens if pen.get("is_nursrie") or pen.get("code") == "NURSRIE"]
            group_pens = [pen for pen in pens if not (pen.get("is_nursrie") or pen.get("code") == "NURSRIE")]
            assert len(nursrie_pens) == 1
            assert len(group_pens) == len(groups)
            for pen, group in zip(group_pens, groups):
                assert pen["group_id"] == group["id"]
                assert pen["name"] == group["name"]
                assert pen["category_code"] == "COW"
        finally:
            db.con.close()


def test_sync_group_pens_is_idempotent():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            api.pens()
            api.pens()
            codes = [pen["code"] for pen in db.rows("pens")]
            assert len(codes) == len(set(codes))
            assert "NURSRIE" in codes
            assert len(codes) == len(db.rows("cow_groups")) + 1
        finally:
            db.con.close()


def test_cows_assigned_to_group_by_days_in_milk():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            api.save_animal("cow", {"number": "V1", "last_calving": _days_ago(30)})
            api.save_animal("cow", {"number": "V2", "last_calving": _days_ago(150)})
            db.assign_cows_to_groups(TODAY)
            by_number = {cow["number"]: cow for cow in db.rows("cows")}
            assert by_number["V1"]["group_id"] == 1   # phase 1 (0-90 j)
            assert by_number["V2"]["group_id"] == 2   # phase 2 (91-225 j)
            pens = api.pens()["pens"]
            occupancy = {pen["name"]: pen["occupied"] for pen in pens}
            assert occupancy["Haute production (30 L)"] == 1
            assert occupancy["Production moyenne (20 L)"] == 1
        finally:
            db.con.close()


def test_dry_cow_assigned_to_dry_group_from_expected_calving():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            # iaf 253 jours avant le vêlage prévu → vêlage dans ~30 j → tarissement.
            api.save_animal("cow", {
                "number": "VT",
                "last_calving": _days_ago(200),
                "iaf": _days_ago(253),
            })
            db.assign_cows_to_groups(TODAY)
            cow = db.rows("cows")[0]
            assert cow["group_id"] == 3            # phase 4 (tarissement)
        finally:
            db.con.close()


def test_dry_date_forces_dry_group():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            api.save_animal("cow", {
                "number": "VT",
                "last_calving": _days_ago(150),
                "dry_date": _days_ago(5),
            })
            db.assign_cows_to_groups(TODAY)
            assert db.rows("cows")[0]["group_id"] == 3
        finally:
            db.con.close()


def test_cow_without_matching_phase_keeps_no_group():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            # 400 jours en lait : au-delà de la phase 3 (300 j) et pas tarie.
            api.save_animal("cow", {"number": "VA", "last_calving": _days_ago(400)})
            db.assign_cows_to_groups(TODAY)
            cow = db.rows("cows")[0]
            assert cow["group_id"] is None
            data = api.pens()
            assert [a for a in data["animals"] if a["pen_id"] is None]
        finally:
            db.con.close()


def test_cow_weight_field_persists_latest_weight():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            form = api.animal_form("cow")
            field = next(f for f in form["fields"] if f["key"] == "weight")
            assert field["type"] == "float"

            cow_id = api.save_animal("cow", {"number": "V1", "weight": 600})
            assert db.latest_weight("cow", cow_id) == 600.0

            api.save_animal("cow", {"number": "V1", "id": cow_id, "weight": 650})
            assert db.latest_weight("cow", cow_id) == 650.0

            record = api.animal("cow", cow_id)
            assert record["record"]["weight"] == 650.0
            assert record["summary"]["weight"] == 650.0
        finally:
            db.con.close()


def test_assign_cow_group_moves_group_and_pen():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            # Sans date de vêlage, l'auto-affectation laisse la vache tranquille :
            # l'affectation manuelle fait autorité.
            cow_id = api.save_animal("cow", {"number": "V1"})
            db.assign_cows_to_groups(TODAY)
            api.assign_cow_group(cow_id, 2)
            cow = next(c for c in db.rows("cows") if c["id"] == cow_id)
            assert cow["group_id"] == 2
            pens = api.pens()["pens"]
            pen = next(p for p in pens if p["group_id"] == 2)
            v1 = next(a for a in api.pens()["animals"] if a["number"] == "V1")
            assert v1["pen_id"] == pen["id"]
        finally:
            db.con.close()


def test_delete_group_blocked_when_cows_assigned_and_pen_cleaned_when_empty():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _api(folder)
        try:
            api.save_animal("cow", {"number": "V1", "last_calving": _days_ago(30)})
            db.assign_cows_to_groups(TODAY)
            assigned_gid = db.rows("cows")[0]["group_id"]
            try:
                api.delete_record("cow_groups", assigned_gid)
            except ValueError:
                pass
            else:                                 # pragma: no cover
                raise AssertionError(" suppression should be blocked")

            empty_gid = next(g["id"] for g in db.rows("cow_groups") if g["id"] != assigned_gid)
            api.delete_record("cow_groups", empty_gid)
            assert not [p for p in db.rows("pens") if p["group_id"] == empty_gid]
        finally:
            db.con.close()