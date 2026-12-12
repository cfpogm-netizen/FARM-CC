"""Tests phase 8 : rapports — calcul des sections, comparaison, archivage, export PDF/Excel."""
import pathlib
import tempfile
from datetime import date

from backend.core.db import DB
from services.reports import compare, herd_report, previous_period, report_period_bounds


def _db():
    folder = tempfile.TemporaryDirectory()
    return DB(pathlib.Path(folder.name) / "herd.db"), folder


def _populate(db):
    """Données minimales (novembre 2026) : une vache, deux génisses, lait, coûts,
    pesées, parc, alerte. La période précédente (octobre) reste vide : ses valeurs
    seront donc 0, ce que les tests exploitent."""
    db.set_setting("milk_price", "0.5")
    v1 = db.insert("animals", {"number": "V-1", "birth_date": "2023-01-01", "sex": "F"})
    db.insert("repro_events", {"animal_id": v1, "event_type": "calving", "date": "2023-06-01"})
    g2 = db.insert("animals", {"number": "G-2", "birth_date": "2026-11-15", "sex": "F"})
    db.insert("animals", {"number": "G-3", "birth_date": "2025-12-01", "sex": "F"})

    p1 = db.add_pen("P1", None, "C1", 10)
    db.update("animals", g2, {"current_pen_id": p1})
    db.insert("repro_events", {"animal_id": v1, "event_type": "ai", "date": "2026-11-05"})
    db.insert("repro_events", {"animal_id": v1, "event_type": "pregnancy_check", "date": "2026-11-30",
                               "result": "positive"})
    db.insert("milk_records", {"animal_id": v1, "date": "2026-11-05", "kg": 20.0})
    db.insert("milk_records", {"animal_id": v1, "date": "2026-11-06", "kg": 22.0})
    db.insert("milk_center_payments", {"day": "2026-11-15", "liters": 400, "price_per_liter": 0.5,
                                       "amount_paid": 200})
    db.insert("costs", {"date": "2026-11-10", "category": "feed", "amount": 1000})
    db.insert("costs", {"date": "2026-11-12", "category": "vet", "amount": 200})
    db.insert("weights", {"animal_type": "heifer", "animal_id": g2, "day": "2026-11-01", "weight": 90.0})
    db.insert("weights", {"animal_type": "heifer", "animal_id": g2, "day": "2026-11-30", "weight": 117.0})
    db.add_alert("gmq_low", "GMQ bas", animal_id=g2, severity="warning")
    return v1, g2


def test_report_period_bounds_and_previous():
    assert report_period_bounds("monthly", date(2026, 11, 16)) == (date(2026, 11, 1), date(2026, 11, 30))
    assert report_period_bounds("semi_annual", date(2026, 11, 16)) == (date(2026, 7, 1), date(2026, 12, 31))
    assert report_period_bounds("annual", date(2026, 11, 16)) == (date(2026, 1, 1), date(2026, 12, 31))
    assert previous_period("monthly", date(2026, 11, 1)) == (date(2026, 10, 1), date(2026, 10, 31))
    # le semestre 2 (juil–déc) précédent commence en janvier de la même année
    assert previous_period("semi_annual", date(2026, 7, 1)) == (date(2026, 1, 1), date(2026, 6, 30))
    # l'année précédente : décembre 2025 → année 2025
    assert previous_period("annual", date(2027, 1, 1)) == (date(2026, 1, 1), date(2026, 12, 31))
    try:
        report_period_bounds("weekly", date(2026, 11, 16))
        raise AssertionError("weekly doit être rejeté")
    except ValueError:
        pass


def test_herd_report_sections():
    db, folder = _db()
    try:
        _populate(db)
        report = herd_report(db, "monthly", date(2026, 11, 16))
        assert set(report["sections"]) == {"herd", "production", "feeding", "growth",
                                           "reproduction", "costs", "pens", "alerts"}
        herd = report["sections"]["herd"]
        assert herd["head_count"] == 3
        assert herd["by_category"].get("COW") == 1
        assert herd["by_category"].get("C1") == 1      # G-2 née le 1/11 → < 3 mois au 30/11
        assert herd["by_category"].get("C4") == 1      # G-3 née le 01/12/2025 → 11 mois

        prod = report["sections"]["production"]
        assert prod["milk_total"] == 42.0
        assert prod["milk_records"] == 2

        costs = report["sections"]["costs"]
        assert costs["total_cost"] == 1200.0
        assert costs["feed_cost"] == 1000.0
        assert costs["feed_share"] == 83.33
        assert costs["milk_litres_period"] == 400.0

        repro = report["sections"]["reproduction"]
        assert repro["conception_rate"] == 100.0
        assert repro["ai_per_conception"] == 1.0

        growth = report["sections"]["growth"]
        assert "gmq_C1" in growth, growth
        assert growth["gmq_C1"] == round((117 - 90) * 1000 / 29, 0)

        assert report["sections"]["alerts"]["open_count"] == 1
        assert report["sections"]["pens"]["P1"]["occupied"] == 1
        assert report["sections"]["pens"]["P1"]["capacity"] == 10

        # période précédente : aucun lait en octobre
        assert "previous" in report
        assert report["previous"]["sections"]["production"]["milk_total"] == 0.0

        rows = {r["key"]: r for r in compare(report, report["previous"])}
        assert rows["milk_total"]["value"] == 42.0
        assert rows["milk_total"]["difference"] == 42.0
        assert rows["milk_total"]["better"] is True
        assert rows["total_cost"]["value"] == 1200.0
        # coût « lower is better » : 0 → 1200, il a augmenté, donc c'est pire
        assert rows["total_cost"]["better"] is False
    finally:
        db.con.close()
        folder.cleanup()


def test_report_storage_round_trip():
    db, folder = _db()
    try:
        _populate(db)
        report = herd_report(db, "monthly", date(2026, 11, 16))
        stored = db.save_report(report)
        assert stored >= 1
        listed = db.list_reports()
        assert listed[0]["id"] == stored
        assert listed[0]["type"] == "monthly"
        payload = db.load_report(stored)["payload"]
        assert payload["period"]["type"] == "monthly"
        assert payload["sections"]["costs"]["total_cost"] == 1200.0
        # le rapport chargé reste comparable (dates sérialisées en chaînes)
        rows = {r["key"]: r for r in compare(payload, payload["previous"])}
        assert rows["milk_total"]["value"] == 42.0
        try:
            db.load_report(99999)
            raise AssertionError("un rapport inconnu doit lever ValueError")
        except ValueError:
            pass
    finally:
        db.con.close()
        folder.cleanup()


def test_exports_produce_files():
    from services.report_export import export_excel, export_pdf
    db, folder = _db()
    try:
        _populate(db)
        report = herd_report(db, "monthly", date(2026, 11, 16))
        rows = compare(report, report["previous"])
        xlsx = pathlib.Path(folder.name) / "rapport.xlsx"
        export_excel(report, rows, xlsx)
        assert xlsx.is_file() and xlsx.stat().st_size > 1000
        import openpyxl
        workbook = openpyxl.load_workbook(xlsx)
        assert workbook.sheetnames == ["Rapport", "Comparaison"]
        pdf = pathlib.Path(folder.name) / "rapport.pdf"
        export_pdf(report, rows, pdf)
        assert pdf.is_file() and pdf.stat().st_size > 1000
        content = pdf.read_bytes()
        assert content[:4] == b"%PDF"
    finally:
        db.con.close()
        folder.cleanup()
