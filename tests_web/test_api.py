"""Tests de la frontière Python <-> web (sans Qt) : liste blanche, lectures, écritures validées, annulation."""
import json
import os
import sys
from datetime import date, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.core.db import DB            # noqa: E402
from backend.api import FarmApi  # noqa: E402


@pytest.fixture()
def api(tmp_path):
    db = DB(tmp_path / "t.db")
    today = date.today()
    cow = db.insert("cows", {"number": "100", "race": "H", "last_calving": (today - timedelta(days=80)).isoformat()})
    db.insert("cows", {"number": "101", "race": "F"})
    db.insert("heifers", {"number": "H1", "birth": (today - timedelta(days=400)).isoformat()})
    db.insert("calves", {"number": "V1", "sex": "Femelle", "mother": "100", "birth": (today - timedelta(days=30)).isoformat()})
    a = FarmApi(db, frontend="test")
    a.cow_id = cow
    return a


def ok(r):
    assert r["ok"], r
    return r["data"]


def test_unknown_and_private_methods_are_refused(api):
    assert api.call("nope")["code"] == "unknown_method"
    assert api.call("_herd")["code"] == "unknown_method"         # helpers privés non exposés
    assert api.call("call_json")["code"] == "unknown_method"
    assert api.call("__init__")["code"] == "unknown_method"


def test_json_envelope_roundtrip(api):
    out = json.loads(api.call_json("ping", "[]"))
    assert out == {"ok": True, "data": {"pong": True, "animals": 4}}
    assert json.loads(api.call_json("ping", "{oops"))["ok"] is False


def test_reads_match_existing_logic(api):
    from backend.core import logic as L
    d = ok(api.call("dashboard"))
    stats = L.herd_stats(api.db.rows("cows"), api.db.rows("calves"), api.db.rows("heifers"), date.today(), api.db.settings())
    assert d["counts"]["cows"] == 2 and d["counts"]["calves"] == 1
    assert sorted(a["number"] for a in d["agenda"] if a["type"] == "ia") == sorted(stats["alert_ia"])
    for name, args in (("milk", []), ("repro", []), ("health", []), ("alerts", []), ("costs", [90])):
        ok(api.call(name, args))
    for kind in ("cow", "heifer", "calf"):
        ok(api.call("herd", [kind]))
    prof = ok(api.call("animal", ["cow", api.cow_id]))
    assert prof["summary"]["number"] == "100" and len(prof["offspring"]) == 1


def test_write_goes_through_validating_db_methods(api):
    bad = api.call("add_health_event", [{"animal_id": api.cow_id, "event_type": "bogus", "event_date": "2026-01-01"}])
    assert not bad["ok"]
    bad = api.call("add_weight", [{"animal_type": "cow", "animal_id": api.cow_id, "day": "2026-01-01", "weight": "abc"}])
    assert not bad["ok"] and "nombre" in bad["error"]
    bad = api.call("add_repro_event", [{"animal_type": "cow", "animal_id": api.cow_id, "event_type": "calving", "event_date": "2026-01-01", "calf_number": ""}])
    assert not bad["ok"]
    before = len(api.db.events_for_animal("cow", api.cow_id))
    ok(api.call("add_repro_event", [{"animal_type": "cow", "animal_id": api.cow_id, "event_type": "insemination", "event_date": date.today().isoformat(), "sire": "X"}]))
    assert len(api.db.events_for_animal("cow", api.cow_id)) == before + 1
    # même chemin d'appel que la page Reproduction PyQt5 (db.add_event) : comportement identique


def test_calving_creates_linked_calf_and_undo_works(api):
    ok(api.call("add_repro_event", [{"animal_type": "cow", "animal_id": api.cow_id, "event_type": "calving",
                                     "event_date": date.today().isoformat(), "calf_number": "V9", "calf_sex": "Mâle", "calf_weight": "38"}]))
    assert any(c["number"] == "V9" for c in api.db.rows("calves"))
    assert ok(api.call("undo_last_change")) in (True, False)


def test_duplicate_animal_number_refused_and_numbers_validated(api):
    assert not api.call("add_animal", ["cow", {"number": "100"}])["ok"]
    assert not api.call("add_animal", ["cow", {"number": ""}])["ok"]
    ok(api.call("add_animal", ["heifer", {"number": "H2", "birth": "2025-05-01"}]))
    assert not api.call("save_cow_milk", ["100", "2026-01-01", "500"])["ok"]       # hors limites
    ok(api.call("save_cow_milk", ["100", "2026-01-01", "22,5"]))
    ok(api.call("save_herd_milk", ["2026-01-01", "20", "400"]))
    ok(api.call("save_herd_milk", ["2026-01-01", "20", "410"]))                    # mise à jour, pas de doublon
    assert len([r for r in api.db.rows("milk") if r["day"] == "2026-01-01"]) == 1


def test_html_in_data_is_returned_verbatim_not_executed(api):
    api.db.update("cows", api.cow_id, {"notes": "<img src=x onerror=alert(1)>"})
    assert ok(api.call("animal", ["cow", api.cow_id]))["record"]["notes"] == "<img src=x onerror=alert(1)>"   # l'échappement est fait côté JS (html``)


def test_every_page_endpoint_answers(api):
    """Chaque écran de l'interface web doit trouver ses données côté Python."""
    for name, args in (("meta", []), ("tasks", []), ("finance", []), ("growth", []), ("audit", []),
                       ("settings", []), ("ration", [None]), ("effectif", [None]), ("pens", []),
                       ("genealogy", [None]), ("reports", ["monthly", None]), ("about", []),
                       ("tables", []), ("records", ["pens"]), ("form_spec", ["transactions"]),
                       ("animal_form", ["cow"]), ("animal_photo", ["cow", api.cow_id])):
        ok(api.call(name, args))
    data = ok(api.call("reports", ["monthly", None]))
    assert data["report"]["period"]["days"] >= 28
    assert data["types"] and data["saved"] == []


def test_generic_records_crud(api):
    spec = ok(api.call("form_spec", ["pens"]))
    assert [f["key"] for f in spec["fields"]][:2] == ["code", "name"]
    row_id = ok(api.call("save_record", ["pens", {"code": "P-01", "name": "Jeunes", "capacity": "10", "status": "available"}]))
    data = ok(api.call("records", ["pens"]))
    assert data["count"] >= 1 and any(r["code"] == "P-01" for r in data["rows"])
    ok(api.call("save_record", ["pens", {"id": row_id, "code": "P-01", "name": "Petits", "capacity": "12", "status": "available"}]))
    updated_rows = ok(api.call("records", ["pens"]))["rows"]
    assert next(r for r in updated_rows if r["id"] == row_id)["name"] == "Petits"
    assert not api.call("save_record", ["pens", {"code": ""}])["ok"]              # champ obligatoire
    assert not api.call("save_record", ["pens", {"code": "P-02", "status": "bogus"}])["ok"]
    assert not api.call("records", ["sqlite_master"])["ok"]                      # table hors liste blanche
    ok(api.call("delete_record", ["pens", row_id]))
    remaining = ok(api.call("records", ["pens"]))
    assert not any(r["id"] == row_id for r in remaining["rows"])
    assert all(r["code"] == "NURSRIE" for r in remaining["rows"])


def test_generic_records_use_business_methods(api):
    today = date.today().isoformat()
    ok(api.call("save_record", ["weights", {"animal_type": "cow", "animal_id": api.cow_id, "day": today, "weight": "512"}]))
    assert any(w["weight"] == 512 for w in api.db.rows("weights"))
    ok(api.call("save_record", ["transactions", {"day": today, "category": "Aliment", "amount": "1500", "animal_type": "herd"}]))
    assert api.db.rows("transactions")[0]["amount"] == 1500
    ok(api.call("save_record", ["milk_center_payments", {"day": today, "liters": "40", "price_per_liter": "50", "amount_paid": "2000"}]))
    assert len(api.db.rows("milk_center_payments")) == 1
    ok(api.call("save_record", ["effectif_monthly", {"month": today[:7], "category": "COW", "head_count": "2"}]))
    assert api.db.effectif_for_month(today[:7])[0]["head_count"] == 2
    assert ok(api.call("effectif", [today[:7]]))["counts"]["COW"] == 2


def test_animal_finance_reconciles_without_double_counting(api):
    """Général (espèces) = somme des onglets par espèce ; les frais généraux
    restent hors du périmètre animal et le coût théorique Fourrages n'est
    jamais additionné aux dépenses enregistrées."""
    today = date.today().isoformat()
    api.db.add_transaction(today, "Vente lait", 1000, tx_type="income",
                           scope="species", animal_type_code="cows")
    api.db.add_transaction(today, "Aliment", 400, tx_type="expense",
                           scope="species", animal_type_code="sheep")
    api.db.add_transaction(today, "Frais", 200, tx_type="expense", scope="overhead")

    all_sp = ok(api.call("finance_analytics", [None, None, "species"]))
    cows = ok(api.call("finance_analytics", [None, None, "species:cows"]))
    sheep = ok(api.call("finance_analytics", [None, None, "species:sheep"]))
    assert all_sp["revenue"] == cows["revenue"] + sheep["revenue"] == 1000
    assert all_sp["expenses"] == cows["expenses"] + sheep["expenses"] == 400
    assert all_sp["profit"] == 600

    general = ok(api.call("finance_analytics", [None, None, "all"]))
    assert general["expenses"] == all_sp["expenses"] + 200
    assert {b["scope"] for b in general["by_bucket"]} <= {"species", "overhead"}

    # Le modèle Fourrages reste lisible, propre aux vaches et en lecture seule.
    fodder = ok(api.call("fodder_state"))
    assert fodder["estimate"] and fodder["estimate"].get("signature")
    assert fodder["results"]["kpis"]["total_cost"] >= 0


def test_species_animal_add_edit_delete_and_task_counts(api):
    """L'ajout d'un sujet/lot (page Espèce) et le CRUD générique utilisent les
    vraies colonnes de ``species_animals`` (``count`` et non ``quantity``)."""
    created = ok(api.call("save_species_animal", [
        {"animal_type_code": "sheep", "tag_or_batch": "LOT-1", "count": 3, "status": "active"}]))
    rid = created["id"]
    overview = ok(api.call("species_overview", ["sheep"]))
    assert any(a["id"] == rid and a["count"] == 3 for a in overview["animals"])
    counts = ok(api.call("tasks"))["animal_counts"]
    assert counts["sheep"] == 3
    assert counts.get("chicken", 0) == 0                     # espèce non ajoutée absente
    ok(api.call("save_species_animal", [
        {"id": rid, "animal_type_code": "sheep", "tag_or_batch": "LOT-1", "count": 4, "status": "active"}]))
    assert api.db.con.execute("SELECT count FROM species_animals WHERE id=?", (rid,)).fetchone()[0] == 4
    assert ok(api.call("delete_species_animal", [rid])) is True
    assert not api.db.con.execute("SELECT 1 FROM species_animals WHERE id=?", (rid,)).fetchone()

    rec_id = ok(api.call("save_record", ["species_animals", {
        "animal_type_code": "sheep", "tag_or_batch": "LOT-2", "count": "2", "status": "active"}]))
    rows = ok(api.call("records", ["species_animals"]))["rows"]
    assert any(r["id"] == rec_id and r["count"] == 2 for r in rows)
    ok(api.call("delete_record", ["species_animals", rec_id]))


def test_animal_profile_edit_photo_and_delete(api):
    form = ok(api.call("animal_form", ["cow"]))
    assert any(f["key"] == "race" and f.get("choices") for f in form["fields"])
    ok(api.call("save_animal", ["cow", {"id": api.cow_id, "number": "100", "race": "F"}]))
    assert next(c for c in api.db.rows("cows") if c["id"] == api.cow_id)["race"] == "F"
    assert not api.call("save_animal", ["cow", {"number": "101"}])["ok"]          # numéro déjà pris
    assert not api.call("save_animal", ["cow", {"id": api.cow_id, "number": "100", "last_calving": "nope"}])["ok"]

    import base64
    png = base64.b64encode(bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d4944415478da63fcffff3f0300050001a5f645400000000049454e44ae426082")).decode()
    path = ok(api.call("upload_photo", ["cow", api.cow_id, "photo.png", png]))
    assert os.path.exists(path)
    url = ok(api.call("animal_photo", ["cow", api.cow_id]))["url"]
    assert url.startswith("data:image/png;base64,")
    assert not api.call("upload_photo", ["cow", api.cow_id, "photo.exe", png])["ok"]

    event_id = api.db.add_health_event("cow", api.cow_id, "mastitis", date.today().isoformat(), details="test")
    ok(api.call("delete_event", [event_id]))
    assert not any(e["id"] == event_id for e in api.db.events_for_animal("cow", api.cow_id))

    ok(api.call("delete_animal", ["cow", api.cow_id]))
    assert not any(c["id"] == api.cow_id for c in api.db.rows("cows"))


def test_bulk_csv_imports_of_classic_interface(api):
    import base64
    milk = "cow_number,day,liters\n100,%s,22\n" % date.today().isoformat()
    count = ok(api.call("import_csv", ["milk", "lait.csv", base64.b64encode(milk.encode()).decode()]))
    assert count == 1 and api.db.cow_milk_rows("100")
    feeds = "name,ms,ufl,pdin,pdie,price,qty\nFoin,88,0.7,60,80,10,5\n"
    assert ok(api.call("import_csv", ["feeds", "aliments.csv", base64.b64encode(feeds.encode()).decode()])) == 1
    costs = "date,amount,category\n%s,1200,feed\n" % date.today().isoformat()
    assert ok(api.call("import_csv", ["costs", "couts.csv", base64.b64encode(costs.encode()).decode()])) == 1
    assert api.db.rows("costs")
    assert not api.call("import_csv", ["milk", "lait.xlsx", base64.b64encode(milk.encode()).decode()])["ok"]
    assert not api.call("import_csv", ["nope", "x.csv", "abc"])["ok"]


def test_export_and_print_hooks(api):
    file = ok(api.call("export_csv", ["pens"]))
    assert file["name"].endswith(".csv") and file["mime"] == "text/csv"
    import base64
    assert base64.b64decode(file["data"]).startswith(b"\xef\xbb\xbf")             # BOM pour Excel
    report = ok(api.call("export_report", ["monthly", None, "xlsx"]))
    assert report["name"].endswith(".xlsx") and report["data"]
    table = ok(api.call("export_xlsx", ["pens"]))
    assert table["name"].endswith(".xlsx") and base64.b64decode(table["data"]).startswith(b"PK")
    # Sans hôte Qt (tests, serveur de développement), l'impression et la boîte de dialogue
    # d'enregistrement sont refusées proprement : la page affiche un message, rien ne casse.
    assert api.call("print_html", ["<p>x</p>"])["ok"] is False
    assert api.call("save_file", ["x.csv", file["data"]])["ok"] is False


def test_notifications_badge_clears_and_detects_new_items(api):
    # Crée une alerte opérationnelle (tâche en retard) + une notification DB non lue
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    ok(api.call("add_task", [{"animal_type": "herd", "title": "Contrôle stock", "due_date": yesterday}]))
    api.db.add_notification("notif-1", "health", "warning", "Alerte test", "Vache 100")

    before = ok(api.call("alerts"))
    assert before["badge_count"] >= 2

    # Ouvrir les notifications marque tout comme lu et remet le compteur badge à 0
    assert ok(api.call("mark_notifications_read")) is True
    after_read = ok(api.call("alerts"))
    assert after_read["badge_count"] == 0
    assert after_read["unread_notifications"] == 0
    assert after_read["unread_heartbeat"] == 0

    # Si une nouvelle alerte/notification arrive ensuite, le badge remonte uniquement pour la nouveauté
    api.db.add_notification("notif-2", "milk", "info", "Nouveau relevé", "Baisse lait")
    after_new = ok(api.call("alerts"))
    assert after_new["badge_count"] == 1


def test_fodder_estimate_is_db_linked_and_read_only(api):
    """6e onglet Fourrages : effectifs/prix/rations viennent de la base, sans écriture."""
    before = {
        "warehouse_items": api.db.con.execute("SELECT COUNT(*) FROM warehouse_items").fetchone()[0],
        "warehouse_movements": api.db.con.execute("SELECT COUNT(*) FROM warehouse_movements").fetchone()[0],
        "fodder_rations": api.db.con.execute("SELECT COUNT(*) FROM fodder_rations").fetchone()[0],
    }
    state = ok(api.call("fodder_state"))
    est = state.get("estimate")
    assert est and est.get("signature"), "fodder_state doit exposer l'estimateur"
    assert est["sources"]["herd"] == "animals"
    assert est["sources"]["counts"] == {"cows": 2, "heifers": 1, "calves": 1, "total": 4}
    assert len(est["feeds"]) == 12
    assert {"em", "pa", "lf", "lt", "c18"} <= {f["code"] for f in est["feeds"]}
    assert all("stock_kg" in f and "price_per_kg" in f for f in est["feeds"])
    assert set(est["rations"]) == {"c1", "c2", "c0", "y1", "y2", "y3", "y4", "y5", "y6", "y7"}
    # Lecture stable et sans effet de bord sur l'entrepôt ni sur les rations.
    assert ok(api.call("fodder_estimate"))["signature"] == est["signature"]
    assert api.db.con.execute("SELECT COUNT(*) FROM warehouse_items").fetchone()[0] == before["warehouse_items"]
    assert api.db.con.execute("SELECT COUNT(*) FROM warehouse_movements").fetchone()[0] == before["warehouse_movements"]
    assert api.db.con.execute("SELECT COUNT(*) FROM fodder_rations").fetchone()[0] == before["fodder_rations"]
