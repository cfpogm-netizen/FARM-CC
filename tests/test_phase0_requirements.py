"""Phase 0 tests: mandatory VL14, hard ration/feed caps, coverage deviation & adjustment workflow, and NURSRIE pen."""
from __future__ import annotations

import pathlib
import tempfile
from datetime import date, timedelta

from backend.core.db import DB
from backend.api import FarmApi

TODAY = date(2026, 11, 25)


def _setup_api(folder: str):
    db = DB(pathlib.Path(folder) / "phase0.db")
    db.ensure_default_cow_groups()
    # frontend="test" : sans le thread heartbeat, qui garde un handle SQLite
    # ouvert et casse le nettoyage TemporaryDirectory sous Windows (WinError 32).
    api = FarmApi(db, frontend="test")
    return db, api


def _seed_feeds(db: DB, *, include_vl14: bool = True, vl14_max: float | None = None,
                conc_max: float | None = None):
    # Ensure schema supports feeds and clean existing seeded rows for deterministic LP
    db.con.execute("DELETE FROM feeds")
    db.con.commit()
    ids = {}
    ids["hay"] = db.insert("feeds", {
        "name": "Luzerne foin", "category": "hay", "fodder_idx": 10,
        "ms": 88.0, "ufl": 0.65, "pdin": 95.0, "pdie": 85.0, "p": 2.4, "ca": 14.0, "cb": 28.0,
        "price": 35.0, "qty": 10.0,
    })
    ids["silage"] = db.insert("feeds", {
        "name": "Ensilage maïs", "category": "forage", "fodder_idx": 3,
        "ms": 34.0, "ufl": 0.90, "pdin": 50.0, "pdie": 65.0, "p": 2.0, "ca": 2.5, "cb": 20.0,
        "price": 16.0, "qty": 18.0,
    })
    ids["straw"] = db.insert("feeds", {
        "name": "Paille", "category": "forage", "fodder_idx": 2,
        "ms": 88.0, "ufl": 0.42, "pdin": 22.0, "pdie": 40.0, "p": 0.8, "ca": 2.0, "cb": 42.0,
        "price": 18.0, "qty": 4.0,
    })
    ids["conc"] = db.insert("feeds", {
        "name": "Aliment VL 18%", "category": "concentrate", "fodder_idx": 12,
        "ms": 88.0, "ufl": 1.05, "pdin": 135.0, "pdie": 130.0, "p": 6.5, "ca": 10.0, "cb": 8.0,
        "price": 62.0, "qty": 5.0, "max_qty": conc_max,
    })
    if include_vl14:
        ids["vl14"] = db.insert("feeds", {
            "name": "Aliment VL14", "category": "concentrate", "fodder_idx": 14,
            "ms": 88.0, "ufl": 0.98, "pdin": 100.0, "pdie": 105.0, "p": 5.5, "ca": 9.0, "cb": 9.0,
            "price": 50.0, "qty": 2.0, "max_qty": vl14_max,
        })
    # Also activate matching fodder_feeds stock_units so api.ration() doesn't mark them out of stock
    db.con.execute("UPDATE fodder_feeds SET stock_units=0")
    for fidx in (2, 3, 10, 12) + ((14,) if include_vl14 else ()):
        db.con.execute("UPDATE fodder_feeds SET stock_units=100 WHERE idx=?", (fidx,))
    db.con.commit()
    return ids


def test_mandatory_vl14_for_dry_cows_and_infeasible_without_it():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _setup_api(folder)
        try:
            dry_grp = next(g for g in db.rows("cow_groups") if g["physio_state"] == "dry_period")
            _seed_feeds(db, include_vl14=True)
            res = api.call("ration", [dry_grp["id"]])
            assert res["ok"]
            rep = res["data"]["report"]
            assert rep["dry_mandatory_vl14"] is True
            vl14_item = next((x for x in rep["per_feed"] if x.get("is_vl14") or "VL14" in x["name"].replace(" ", "").upper()), None)
            assert vl14_item is not None and vl14_item["kg_brut"] > 0

            # Disable VL14 stock -> infeasible with structured conflict
            _seed_feeds(db, include_vl14=False)
            res_missing = api.call("ration", [dry_grp["id"]])
            assert res_missing["ok"]
            rep_missing = res_missing["data"]["report"]
            assert rep_missing["status"] == "infeasible"
            assert "VL14" in rep_missing["message"]

            # VL14 with max_qty == 0 -> infeasible
            _seed_feeds(db, include_vl14=True, vl14_max=0.0)
            res_zero = api.call("ration", [dry_grp["id"]])
            assert res_zero["ok"]
            assert res_zero["data"]["report"]["status"] == "infeasible"

            # Toggle dry_mandatory_vl14 off in settings -> feasible even without VL14
            _seed_feeds(db, include_vl14=False)
            saved = api.call("save_settings", [{"switches": {"dry_mandatory_vl14": False}}])
            assert saved["ok"]
            res_off = api.call("ration", [dry_grp["id"]])
            assert res_off["ok"]
            assert res_off["data"]["report"]["dry_mandatory_vl14"] is False
        finally:
            db.con.close()


def test_hard_caps_manual_evaluation_and_automated_suggestion_confirmation():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _setup_api(folder)
        try:
            high_grp = next(g for g in db.rows("cow_groups") if g["physio_state"] == "early_lactation")
            fids = _seed_feeds(db, include_vl14=True, conc_max=2.0, vl14_max=1.5)

            # Manual evaluation: negative values rejected
            neg = api.call("evaluate_ration", [high_grp["id"], {str(fids["hay"]): -1}])
            assert not neg["ok"]

            # Manual evaluation exceeding max_qty flags cap_violations and keeps infeasible status
            over_cap = api.call("evaluate_ration", [high_grp["id"], {
                str(fids["hay"]): 6.0, str(fids["silage"]): 15.0, str(fids["conc"]): 4.0,
            }])
            assert over_cap["ok"]
            assert over_cap["data"]["cap_violations"]
            assert over_cap["data"]["status"] == "infeasible"

            # Manual evaluation with low feed -> under coverage & adjustment workflow trigger
            low_ev = api.call("evaluate_ration", [high_grp["id"], {
                str(fids["hay"]): 3.0, str(fids["silage"]): 5.0,
            }])
            assert low_ev["ok"]
            assert low_ev["data"]["unmet_nutrients"]
            assert low_ev["data"]["adjustment_workflow"]["needed"] is True

            # Automated suggestion never breaches feed caps (conc <= 2.0, vl14 <= 1.5) and never auto-applies
            prop_res = api.call("suggest_ration_adjustment", [high_grp["id"], {
                str(fids["hay"]): 3.0, str(fids["silage"]): 5.0,
            }])
            assert prop_res["ok"]
            prop = prop_res["data"]
            assert prop["requires_confirmation"] is True
            assert prop["applied"] is False
            assert prop["changes"]
            assert prop["explanations"]
            q_prop = prop["quantities"]
            assert float(q_prop.get(str(fids["conc"]), 0.0)) <= 2.0 + 1e-6
            assert float(q_prop.get(str(fids["vl14"]), 0.0)) <= 1.5 + 1e-6
            # DB feeds qty wasn't mutated silently
            conc_row = next(r for r in db.rows("feeds") if r["id"] == fids["conc"])
            assert conc_row["qty"] == 5.0

            # Over-coverage classification works cleanly
            api.call("save_settings", [{"values": {"over_coverage_pct": 105}}])
            heavy = api.call("evaluate_ration", [high_grp["id"], {
                str(fids["hay"]): 10.0, str(fids["silage"]): 20.0, str(fids["conc"]): 2.0, str(fids["vl14"]): 1.5,
            }])
            assert heavy["ok"]
            statuses = {k: v["status"] for k, v in heavy["data"]["supply_vs_need"].items()}
            assert "over" in statuses.values() or "under" in statuses.values()
        finally:
            db.con.close()


def test_nursrie_pen_threshold_eligibility_and_calf_ration():
    with tempfile.TemporaryDirectory() as folder:
        db, api = _setup_api(folder)
        try:
            today = date.today()
            young_birth = (today - timedelta(days=30)).isoformat()
            mid_birth = (today - timedelta(days=75)).isoformat()
            old_birth = (today - timedelta(days=110)).isoformat()

            c1 = api.call("save_animal", ["calf", {"number": "C-30", "sex": "Femelle", "birth": young_birth}])
            c2 = api.call("save_animal", ["calf", {"number": "C-75", "sex": "Mâle", "birth": mid_birth}])
            c3 = api.call("save_animal", ["calf", {"number": "C-110", "sex": "Femelle", "birth": old_birth}])
            assert c1["ok"] and c2["ok"] and c3["ok"]

            # Invalid nursrie_max_age_days rejected
            bad_age = api.call("save_settings", [{"values": {"nursrie_max_age_days": 0}}])
            assert not bad_age["ok"]
            bad_float = api.call("save_settings", [{"values": {"nursrie_max_age_days": 45.5}}])
            assert not bad_float["ok"]

            pens_data = api.call("pens")["data"]
            nursrie_pen = next(p for p in pens_data["pens"] if p.get("is_nursrie"))
            assert nursrie_pen["code"] == "NURSRIE"
            assert nursrie_pen["nursrie_max_age_days"] == 90
            in_nursrie = {a["number"] for a in pens_data["animals"] if a.get("group_name") == "NURSRIE"}
            assert in_nursrie == {"C-30", "C-75"}

            # Lower threshold to 60 days -> C-75 automatically moves out of NURSRIE
            ok_60 = api.call("save_settings", [{"values": {"nursrie_max_age_days": 60}}])
            assert ok_60["ok"]
            pens_60 = api.call("pens")["data"]
            in_nursrie_60 = {a["number"] for a in pens_60["animals"] if a.get("group_name") == "NURSRIE"}
            assert in_nursrie_60 == {"C-30"}

            # animal_form("calf") exposes pen_id including NURSRIE
            form = api.call("animal_form", ["calf"])["data"]
            pen_field = next(f for f in form["fields"] if f["key"] == "pen_id")
            assert any("NURSRIE" in ch["label"] for ch in pen_field["choices"])

            # NURSRIE selectable in ration() and evaluates suckling-calf nutrition
            _seed_feeds(db, include_vl14=True)
            rat = api.call("ration", ["NURSRIE"])
            assert rat["ok"]
            assert rat["data"]["selected"]["id"] == "NURSRIE"
            assert rat["data"]["report"]["is_nursrie"] is True
            ev = api.call("evaluate_ration", ["NURSRIE", {str(db.rows("feeds")[0]["id"]): 1.5}])
            assert ev["ok"]
            assert ev["data"]["is_nursrie"] is True
        finally:
            db.con.close()
