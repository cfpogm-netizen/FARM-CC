"""Tests pour la gestion dédiée des inséminations (paillettes) et l'alerte >= 4 IA sans gestation."""
import pathlib
import sys
import tempfile
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from backend.core import logic as L
from backend.core.db import DB
from backend.api import FarmApi


def _ok(res):
    assert res["ok"], res
    return res["data"]


def test_animal_form_excludes_ia_slots_and_preserves_existing_data():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "t.db")
        try:
            cow_id = db.insert("cows", {"number": "C10", "race": "H", "ia1": "2026-01-10", "ia2": "2026-02-10"})
            heifer_id = db.insert("heifers", {"number": "G10", "ia1": "2026-03-01"})
            api = FarmApi(db, frontend="test")

            cow_fields = {f["key"] for f in _ok(api.call("animal_form", ["cow"]))["fields"]}
            heifer_fields = {f["key"] for f in _ok(api.call("animal_form", ["heifer"]))["fields"]}
            calf_fields = {f["key"] for f in _ok(api.call("animal_form", ["calf"]))["fields"]}

            for i in range(1, 8):
                assert f"ia{i}" not in cow_fields
                assert f"ia{i}" not in heifer_fields
                assert f"ia{i}" not in calf_fields
            assert "iaf" in cow_fields and "iaf" in heifer_fields

            # Modifier la fiche ne doit pas écraser ia1/ia2 existants
            _ok(api.call("save_animal", ["cow", {"id": cow_id, "number": "C10", "race": "M"}]))
            cow_row = next(r for r in db.rows("cows") if r["id"] == cow_id)
            assert cow_row["race"] == "M"
            assert cow_row["ia1"] == "2026-01-10" and cow_row["ia2"] == "2026-02-10"

            _ok(api.call("save_animal", ["heifer", {"id": heifer_id, "number": "G10", "notes": "ok"}]))
            heifer_row = next(r for r in db.rows("heifers") if r["id"] == heifer_id)
            assert heifer_row["ia1"] == "2026-03-01"
        finally:
            db.con.close()


def test_inseminations_crud_straw_metadata_and_4_ia_alert():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "t.db")
        try:
            today = date.today()
            cow_id = db.insert("cows", {"number": "C20", "race": "H", "last_calving": (today - timedelta(days=150)).isoformat()})
            heifer_id = db.insert("heifers", {"number": "G20", "birth": (today - timedelta(days=450)).isoformat()})
            calf_id = db.insert("calves", {"number": "V20", "sex": "Femelle", "birth": (today - timedelta(days=20)).isoformat()})
            api = FarmApi(db, frontend="test")

            # Les veaux ne peuvent pas avoir d'insémination
            assert not api.call("animal_inseminations", ["calf", calf_id])["ok"]

            # 3 inséminations => pas encore d'alerte 4+ IA
            serials = [("ST-001", "standard"), ("ST-002", "sexed"), ("ST-003", "standard")]
            saved_ids = []
            for idx, (serial, stype) in enumerate(serials, start=1):
                day = (today - timedelta(days=90 - idx * 20)).isoformat()
                item = _ok(api.call("save_animal_insemination", ["cow", cow_id, {
                    "event_date": day, "straw_serial": serial, "straw_type": stype,
                }]))
                saved_ids.append(item["id"])

            res3 = _ok(api.call("animal_inseminations", ["cow", cow_id]))
            assert res3["n_ia"] == 3
            assert not res3["alert_repeat"]
            assert [(x["straw_serial"], x["straw_type"]) for x in res3["items"]] == serials

            # 4e insémination sans gestation => alerte vétérinaire / changement de paillette
            fourth = _ok(api.call("save_animal_insemination", ["cow", cow_id, {
                "event_date": (today - timedelta(days=5)).isoformat(),
                "straw_serial": "ST-004",
                "straw_type": "sexed",
            }]))
            res4 = _ok(api.call("animal_inseminations", ["cow", cow_id]))
            assert res4["n_ia"] == 4
            assert res4["alert_repeat"] is True
            assert "ALERTE 4 INSÉMINATIONS" in res4["alerts"]

            # Vérifier présence dans fiche, alertes, tableau de bord et logic.alert_entries
            prof = _ok(api.call("animal", ["cow", cow_id]))
            assert "ALERTE 4 INSÉMINATIONS" in prof["summary"]["alerts"]
            assert len(prof["inseminations"]) == 4

            alerts_payload = _ok(api.call("alerts"))
            repeat_group = next(g for g in alerts_payload["groups"] if g["type"] == "ia_repeat")
            assert [a["number"] for a in repeat_group["animals"]] == ["C20"]

            dash = _ok(api.call("dashboard"))
            assert any(a["type"] == "ia_repeat" and a["number"] == "C20" for a in dash["agenda"])

            entries = L.alert_entries(db.rows("cows"), db.rows("heifers"), db.rows("calves"), today, L.DEFAULT_SETTINGS)
            cow_entries = [e for e in entries if e["category"] == "ia_repeat"]
            assert len(cow_entries) == 1
            assert "vétérinaire" in cow_entries[0]["message"] and "paillette" in cow_entries[0]["message"]

            # Modifier la 4e insémination conserve bien les métadonnées et le statut
            _ok(api.call("save_animal_insemination", ["cow", cow_id, {
                "id": fourth["id"],
                "event_date": (today - timedelta(days=4)).isoformat(),
                "straw_serial": "ST-004-B",
                "straw_type": "standard",
            }]))
            updated = next(x for x in _ok(api.call("animal_inseminations", ["cow", cow_id]))["items"] if x["id"] == fourth["id"])
            assert updated["straw_serial"] == "ST-004-B" and updated["straw_type"] == "standard"

            # Si elle devient gestante (iaf renseignée), l'alerte 4+ IA disparaît
            _ok(api.call("save_animal", ["cow", {"id": cow_id, "number": "C20", "iaf": (today - timedelta(days=4)).isoformat()}]))
            after_preg = _ok(api.call("animal_inseminations", ["cow", cow_id]))
            assert after_preg["pregnant"] is True
            assert after_preg["alert_repeat"] is False
            # La mise à jour de iaf ne doit pas perdre les paillettes
            assert any(x["straw_serial"] == "ST-001" for x in after_preg["items"])

            # Même scénario sur une génisse (4 IA non gestante) + suppression
            for idx in range(1, 5):
                _ok(api.call("save_animal_insemination", ["heifer", heifer_id, {
                    "event_date": (today - timedelta(days=100 - idx * 21)).isoformat(),
                    "straw_serial": f"H-ST-{idx}",
                    "straw_type": "sexed" if idx % 2 == 0 else "standard",
                }]))
            h_res = _ok(api.call("animal_inseminations", ["heifer", heifer_id]))
            assert h_res["n_ia"] == 4 and h_res["alert_repeat"] is True
            h_alerts = _ok(api.call("alerts"))
            h_group = next(g for g in h_alerts["groups"] if g["type"] == "heifer_ia_repeat")
            assert [a["number"] for a in h_group["animals"]] == ["G20"]

            # Suppression de la 4e IA => retombe à 3 => plus d'alerte
            _ok(api.call("delete_animal_insemination", ["heifer", heifer_id, h_res["items"][-1]["id"]]))
            h_res3 = _ok(api.call("animal_inseminations", ["heifer", heifer_id]))
            assert h_res3["n_ia"] == 3 and h_res3["alert_repeat"] is False
        finally:
            db.con.close()


def test_species_female_inseminations_mandatory_straw_and_4_ia_alerts():
    with tempfile.TemporaryDirectory() as folder:
        db = DB(pathlib.Path(folder) / "t.db")
        try:
            today = date.today()
            api = FarmApi(db, frontend="test")

            # Numéro de série de paillette obligatoire sur vaches, génisses et autres femelles
            cow_id = db.insert("cows", {"number": "C99", "race": "H"})
            assert not api.call("save_animal_insemination", ["cow", cow_id, {
                "event_date": today.isoformat(), "straw_serial": "", "straw_type": "standard",
            }])["ok"]

            # Activer l'espèce ovine puis créer une brebis femelle et un bélier mâle
            _ok(api.call("toggle_animal_type", ["sheep", True]))
            ewe = _ok(api.call("save_species_animal", [{
                "animal_type_code": "sheep", "tag_or_batch": "OV-F1", "name": "Brebis 1", "sex": "Femelle", "count": 1, "status": "active",
            }]))
            ram = _ok(api.call("save_species_animal", [{
                "animal_type_code": "sheep", "tag_or_batch": "OV-M1", "name": "Bélier 1", "sex": "Mâle", "count": 1, "status": "active",
            }]))
            assert ewe["id"] and ram["id"]

            # Numéro de paillette obligatoire sur la femelle multi-espèces
            assert not api.call("save_animal_insemination", ["sheep", ewe["id"], {
                "event_date": today.isoformat(), "straw_serial": "  ", "straw_type": "sexed",
            }])["ok"]

            # Mâle refusé pour les inséminations femelles
            assert not api.call("save_animal_insemination", ["sheep", ram["id"], {
                "event_date": today.isoformat(), "straw_serial": "RAM-1", "straw_type": "standard",
            }])["ok"]

            # 3 inséminations -> pas encore d'alerte 4+ IA
            for idx in range(1, 4):
                _ok(api.call("save_animal_insemination", ["sheep", ewe["id"], {
                    "event_date": (today - timedelta(days=70 - idx * 17)).isoformat(),
                    "straw_serial": f"OV-ST-{idx}",
                    "straw_type": "sexed" if idx == 2 else "standard",
                    "inseminator": "Dr Sami",
                }]))
            s3 = _ok(api.call("animal_inseminations", ["sheep", ewe["id"]]))
            assert s3["n_ia"] == 3 and s3["alert_repeat"] is False
            assert s3["items"][1]["straw_type"] == "sexed"

            # 4e insémination sans gestation -> alerte dans modal, species_overview, alerts, dashboard, farm_dashboard
            fourth = _ok(api.call("save_animal_insemination", ["sheep", ewe["id"], {
                "event_date": (today - timedelta(days=3)).isoformat(),
                "straw_serial": "OV-ST-4",
                "straw_type": "sexed",
            }]))
            s4 = _ok(api.call("animal_inseminations", ["sheep", ewe["id"]]))
            assert s4["n_ia"] == 4 and s4["alert_repeat"] is True and s4["pregnant"] is False

            ov = _ok(api.call("species_overview", ["sheep"]))
            assert ov["kpis"]["ia_repeat_alerts_count"] == 1
            ewe_row = next(a for a in ov["animals"] if a["id"] == ewe["id"])
            assert ewe_row["is_female"] is True
            assert ewe_row["ia_count"] == 4
            assert ewe_row["ia_alert_repeat"] is True

            alerts_payload = _ok(api.call("alerts"))
            sp_group = next(g for g in alerts_payload["groups"] if g["type"] == "species_ia_repeat")
            assert any(a["species_code"] == "sheep" and a["number"] == "OV-F1" for a in sp_group["animals"])

            dash = _ok(api.call("dashboard"))
            assert any(a["type"] == "species_ia_repeat" and a["species_code"] == "sheep" for a in dash["agenda"])

            fdash = _ok(api.call("farm_dashboard"))
            assert any(
                a.get("kind") == "species_ia_repeat"
                and a.get("severity") == "critical"
                and "OV-F1" in (a.get("title") or "")
                and a.get("route") == "#/alerts/sheep"
                for a in fdash["alerts"]
            )

            # Marquer la 4e insémination comme fécondante -> alerte disparaît partout
            _ok(api.call("save_animal_insemination", ["sheep", ewe["id"], {
                "id": fourth["id"],
                "event_date": (today - timedelta(days=3)).isoformat(),
                "straw_serial": "OV-ST-4",
                "straw_type": "sexed",
                "is_fertile": True,
            }]))
            s_preg = _ok(api.call("animal_inseminations", ["sheep", ewe["id"]]))
            assert s_preg["pregnant"] is True and s_preg["alert_repeat"] is False
            ov_after = _ok(api.call("species_overview", ["sheep"]))
            assert ov_after["kpis"]["ia_repeat_alerts_count"] == 0
        finally:
            db.con.close()

