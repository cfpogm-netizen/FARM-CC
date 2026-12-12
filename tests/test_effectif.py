"""Tests de la phase 10 : effectif manuel, naissances prévues, moteur jour par
jour, validation, import/modèle CSV, phases de lactation, rapports et i18n.

Rappel des règles vérifiées ici :

* l'effectif de base vient uniquement de ``effectif_monthly`` (report du dernier
  mois connu quand le mois courant n'est pas saisi) ;
* les naissances prévues viennent uniquement de ``expected_births`` et leur
  nombre est toujours explicite ;
* aucune valeur d'effectif par défaut (« 35 vaches », « 19 génisses ») n'existe ;
* les libellés visibles sont traduits par ``localization``.
"""
from __future__ import annotations

import csv
import os
import pathlib
import sys
import tempfile
from datetime import date, timedelta

from backend.core.config import GESTATION_DAYS
from backend.core.db import DB
import services.effectif as E

_QT_APP = None


def _qt_app():
    global _QT_APP
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    if _QT_APP is None:
        from PyQt6.QtWidgets import QApplication
        _QT_APP = QApplication.instance() or QApplication(sys.argv)
    return _QT_APP


def _db():
    folder = tempfile.TemporaryDirectory()
    return DB(pathlib.Path(folder.name) / "herd.db"), folder


def _write_csv(path, headers, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as target:
        writer = csv.writer(target)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


class FakeApp:
    """Faux conteneur d'application pour tester les pages sans fenêtre."""

    def __init__(self, db):
        self.db = db
        self.cfg = db.settings()
        self.language = "fr"
        self.refreshed = 0

    def refresh_all(self):
        self.refreshed += 1


# ------------------------------------------------------------------ schéma / migration
def test_schema_and_idempotent_migration():
    db, folder = _db()
    try:
        tables = {row[0] for row in db.con.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"effectif_monthly", "expected_births"} <= tables

        category_columns = {row["name"] for row in db.con.execute("PRAGMA table_info(categories)")}
        assert "name_fr" in category_columns
        feed_columns = {row["name"] for row in db.con.execute("PRAGMA table_info(feeds)")}
        assert {"name_fr", "name_ar"} <= feed_columns

        # les noms localisés sont remplis sans écraser les noms existants
        first_name = db.con.execute("SELECT name_fr FROM categories WHERE code='C1'").fetchone()
        assert first_name["name_fr"] == "Veaux (0–3 mois)"
        db.insert("feeds", {"name": "Foin de luzerne", "ms": 88})
        db.con.execute("UPDATE feeds SET name_fr=NULL WHERE name='Foin de luzerne'")
        db.con.commit()

        path = db.path
        db.con.close()
        reopened = DB(path)          # migration rejouée : idempotente
        try:
            assert reopened.count("effectif_monthly") == 0
            assert reopened.count("expected_births") == 0
            feed = reopened.con.execute(
                "SELECT name, name_fr FROM feeds WHERE name='Foin de luzerne'").fetchone()
            assert feed["name"] == "Foin de luzerne"
            assert feed["name_fr"] == "Foin de luzerne"
            assert reopened.con.execute("SELECT COUNT(*) FROM categories WHERE code='C1'").fetchone()[0] == 1
        finally:
            reopened.con.close()
    finally:
        folder.cleanup()


# ------------------------------------------------------------------ CRUD
def test_effectif_crud_upsert_and_months():
    db, folder = _db()
    try:
        first = db.set_effectif("2026-01", "COW", 35, "saisie manuelle")
        same = db.set_effectif("2026-01", "COW", 40)
        assert first == same                     # upsert, pas de doublon
        row = db.effectif_for_month("2026-01")[0]
        assert (row["category"], row["head_count"]) == ("COW", 40)
        assert row["notes"] is None              # la dernière saisie fait foi

        db.set_effectif("2026-01", "C1", 4)
        db.set_effectif("2025-12", "COW", 33)
        assert db.effectif_months() == ["2026-01", "2025-12"]
        assert [r["category"] for r in db.effectif_for_month("2026-01")] == ["C1", "COW"]

        # repli sur le dernier mois connu pour un mois sans saisie
        fallback = db.effectif_for_month_or_latest("2026-02")
        assert {r["category"]: r["head_count"] for r in fallback} == {"C1": 4, "COW": 40}
        assert db.effectif_for_month_or_latest("2025-01") == []

        db.delete_effectif(row["id"])
        assert {r["category"] for r in db.effectif_for_month("2026-01")} == {"C1"}

        try:
            db.set_effectif("2026-13", "COW", 3)
            raise AssertionError("un mois invalide doit être rejeté")
        except ValueError:
            pass
        try:
            db.set_effectif("2026-01", "XX", 3)
            raise AssertionError("une catégorie inconnue doit être rejetée")
        except ValueError:
            pass
        try:
            db.set_effectif("2026-01", "COW", -1)
            raise AssertionError("un effectif négatif doit être rejeté")
        except ValueError:
            pass
    finally:
        db.con.close()
        folder.cleanup()


def test_expected_births_crud_and_explicit_count():
    db, folder = _db()
    try:
        rid = db.set_expected_birth("2026-02-10", 3)
        assert db.set_expected_birth("2026-02-10", 6) == rid     # unique par date
        assert db.set_expected_birth("2026-03-01", 1) != rid
        rows = db.expected_birth_rows()
        assert [(r["date"], r["number_of_births"]) for r in rows] == [
            ("2026-02-10", 6), ("2026-03-01", 1)]
        windowed = db.expected_birth_rows("2026-02-01", "2026-02-28")
        assert [r["date"] for r in windowed] == ["2026-02-10"]

        for bad in (None, "", -2, 1.5):
            try:
                db.set_expected_birth("2026-04-01", bad)
                raise AssertionError(f"nombre de naissances invalide accepté : {bad!r}")
            except ValueError:
                pass
        try:
            db.set_expected_birth("pas une date", 1)
            raise AssertionError("une date invalide doit être rejetée")
        except ValueError:
            pass

        db.delete_expected_birth(rid)
        assert [r["date"] for r in db.expected_birth_rows()] == ["2026-03-01"]
    finally:
        db.con.close()
        folder.cleanup()


# ------------------------------------------------------------------ mois et catégories
def test_month_helpers_and_category_normalisation():
    assert E.normalize_month("2026-03") == "2026-03"
    assert E.normalize_month(date(2026, 3, 15)) == "2026-03"
    assert E.normalize_month("03/2026") == "2026-03"
    assert E.month_start("2026-02") == date(2026, 2, 1)
    assert E.month_end("2026-02") == date(2026, 2, 28)
    assert E.month_end("2024-02") == date(2024, 2, 29)
    assert E.add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert E.months_between_keys("2025-11", "2026-02") == [
        "2025-11", "2025-12", "2026-01", "2026-02"]

    assert E.normalize_category("C1") == "C1"
    assert E.normalize_category("cow") == "COW"
    assert E.normalize_category("C5 — Génisses ≥ 12 mois") == "C5"
    assert E.normalize_category("Génisses gestantes") == "C6"
    assert E.normalize_category("عجول") == "C1"
    try:
        E.normalize_category("licornes")
        raise AssertionError("catégorie inconnue acceptée")
    except ValueError:
        pass


# ------------------------------------------------------------------ moteur jour par jour
def test_daily_series_carries_forward_and_has_no_defaults():
    monthly = [{"month": "2026-01", "category": "COW", "head_count": 10},
               {"month": "2026-01", "category": "C5", "head_count": 4},
               # ce mois postérieur ne doit pas influencer février
               {"month": "2026-03", "category": "COW", "head_count": 99}]
    series = E.daily_series(monthly, [], date(2026, 2, 1), date(2026, 2, 3))
    assert [day["base_month"] for day in series] == ["2026-01"] * 3
    assert [day["total"] for day in series] == [14, 14, 14]
    assert series[0]["counts"] == {"C1": 0, "C2": 0, "C3": 0, "C4": 0, "C5": 4,
                                   "C6": 0, "COW": 10}
    assert series[0]["month"] == "2026-02"

    empty = E.daily_series([], [], date(2026, 2, 1), date(2026, 2, 2))
    assert all(day["total"] == 0 and day["base_month"] is None for day in empty)

    try:
        E.daily_series([], [], date(2026, 2, 5), date(2026, 2, 1))
        raise AssertionError("période inversée acceptée")
    except ValueError:
        pass


def test_expected_births_create_cohorts_that_age():
    monthly = [{"month": "2026-01", "category": "COW", "head_count": 8}]
    births = [{"date": "2026-02-01", "number_of_births": 3}]

    def snapshot(day):
        return E.daily_series(monthly, births, date.fromisoformat(day),
                              date.fromisoformat(day))[0]

    born = snapshot("2026-02-01")
    assert born["births"] == 3 and born["counts"]["C1"] == 3
    assert born["total"] == 11                       # 8 vaches + 3 nouveau-nés
    assert snapshot("2026-04-30")["counts"]["C1"] == 3
    assert snapshot("2026-05-01")["counts"]["C2"] == 3
    assert snapshot("2026-08-01")["counts"]["C3"] == 3
    assert snapshot("2026-11-01")["counts"]["C4"] == 3
    assert snapshot("2027-02-01")["counts"]["C5"] == 3
    # les naissances restent comptées une seule fois, dans la catégorie d'âge
    assert snapshot("2027-02-01")["total"] == 11

    # plusieurs dates et plusieurs naissances par date
    more = [{"date": "2026-02-01", "number_of_births": 3},
            {"date": "2026-02-01", "number_of_births": 2},
            {"date": "2026-02-10", "number_of_births": 1}]
    assert snapshot("2026-02-01")["counts"]["C1"] == 3   # `births` non fusionné ici
    series = E.daily_series(monthly, more, date(2026, 2, 1), date(2026, 2, 10))
    assert series[0]["total"] == 13
    assert series[-1]["births"] == 1
    assert series[-1]["counts"]["C1"] == 6
    assert series[-1]["total"] == 14

    # une naissance sans nombre explicite est ignorée, pas supposée à 1
    ignored = E.daily_series(monthly, [{"date": "2026-02-01"}],
                             date(2026, 2, 1), date(2026, 2, 1))[0]
    assert ignored["counts"]["C1"] == 0 and ignored["total"] == 8

    # un comptage saisi après coup reprend déjà les veaux : pas de double comptage
    updated = monthly + [
        {"month": "2026-03", "category": "COW", "head_count": 8},
        {"month": "2026-03", "category": "C1", "head_count": 3},
    ]
    march = E.daily_series(updated, births, date(2026, 3, 10), date(2026, 3, 10))[0]
    assert march["base_month"] == "2026-03"
    assert march["counts"]["C1"] == 3
    assert march["total"] == 11


def test_series_summary_and_category_totals():
    series = E.daily_series([{"month": "2026-01", "category": "C1", "head_count": 2}],
                            [{"date": "2026-01-15", "number_of_births": 2}],
                            date(2026, 1, 1), date(2026, 1, 31))
    summary = E.series_summary(series)
    assert summary["first"]["total"] == 2
    assert summary["last"]["total"] == 4
    assert summary["min"] == 2 and summary["max"] == 4
    assert summary["births"] == 2
    assert E.series_summary([])["average"] is None
    assert E.category_totals({"C1": 3, "COW": 5, "inconnu": 9})["COW"] == 5
    assert "inconnu" not in E.category_totals({"C1": 3, "COW": 5, "inconnu": 9})


# ------------------------------------------------------------------ validation
def test_validation_warnings_and_errors():
    monthly = [{"month": "2026-01", "category": "COW", "head_count": 12}]
    births = [{"date": "2026-02-10", "number_of_births": 2},
              {"date": "2026-06-01", "number_of_births": 1}]
    warnings = E.validate(monthly, births, date(2026, 1, 1), date(2026, 2, 28))
    messages = [item["message"] for item in warnings]
    assert "Mois sans effectif saisi : report du dernier mois connu." in messages
    assert any(item["detail"] == "2026-02 ← 2026-01" for item in warnings)
    assert "Catégories sans effectif pour ce mois (report ou zéro)." in messages
    assert "Naissance prévue hors de la période analysée." in messages

    empty = E.validate([], [], date(2026, 2, 1), date(2026, 2, 28))
    assert any(item["message"] == "Aucun effectif mensuel saisi." for item in empty)
    assert any(item["message"] == "Aucun effectif de référence avant ce mois." for item in empty)

    invalid = E.validate(
        [{"month": "13/2026", "category": "XX", "head_count": "beaucoup"}],
        [{"date": "", "number_of_births": None}],
        date(2026, 2, 1), date(2026, 2, 28))
    invalid_messages = [item["message"] for item in invalid]
    assert "Mois invalide." in invalid_messages
    assert "Catégorie inconnue." in invalid_messages
    assert "Effectif négatif ou invalide." in invalid_messages
    assert "Date de naissance prévue manquante ou invalide." in invalid_messages
    assert all(item["level"] in {"info", "warning", "error"} for item in invalid)

    assert E.validate([], [], date(2026, 2, 5), date(2026, 2, 1))[0]["level"] == "error"


# ------------------------------------------------------------------ import / modèle CSV
def test_csv_parser_wide_long_and_births():
    folder = tempfile.TemporaryDirectory()
    try:
        root = pathlib.Path(folder.name)

        wide = _write_csv(root / "wide.csv", ["Mois", "C1", "C5", "COW"],
                          [["2026-01", "4", "", "35"]])
        parsed = E.parse_effectif_csv(wide)
        assert parsed["births"] == []
        assert {(r["month"], r["category"], r["head_count"]) for r in parsed["effectif"]} == {
            ("2026-01", "C1", 4), ("2026-01", "COW", 35)}

        long = _write_csv(root / "long.csv", ["month", "category", "head_count", "notes"],
                          [["2026-02", "C2", "7", "lot A"]])
        parsed = E.parse_effectif_csv(long)
        assert parsed["effectif"] == [{"month": "2026-02", "category": "C2",
                                       "head_count": 7, "notes": "lot A"}]

        births = _write_csv(root / "births.csv", ["Date", "Nombre de naissances"],
                            [["2026-03-05", "3"]])
        parsed = E.parse_effectif_csv(births)
        assert parsed["effectif"] == []
        assert parsed["births"] == [{"date": "2026-03-05", "number_of_births": 3,
                                     "notes": None}]

        combined = _write_csv(root / "combined.csv", list(E.TEMPLATE_COLUMNS), [
            ["Effectif", "2026-04", "C3", "6", "", "", ""],
            ["Naissance", "", "", "", "2026-04-20", "2", "jumelles"],
        ])
        parsed = E.parse_effectif_csv(combined)
        assert parsed["effectif"][0]["category"] == "C3"
        assert parsed["births"][0] == {"date": "2026-04-20", "number_of_births": 2,
                                       "notes": "jumelles"}

        for name, headers, rows in (
            ("unknown", ["foo", "bar"], [["1", "2"]]),
            ("bad_month", ["month", "category", "head_count"], [["2026-13", "C1", "2"]]),
            ("bad_birth", ["date", "number_of_births"], [["2026-01-01", ""]]),
        ):
            bad = _write_csv(root / f"{name}.csv", headers, rows)
            try:
                E.parse_effectif_csv(bad)
                raise AssertionError(f"CSV invalide accepté : {name}")
            except ValueError:
                pass
    finally:
        folder.cleanup()


def test_excel_import_accepts_monthly_counts_and_births():
    from datetime import datetime
    import openpyxl

    folder = tempfile.TemporaryDirectory()
    db, db_folder = _db()
    try:
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["Mois", "C1", "C5", "COW"])
        sheet.append(["2026-06", 4, 2, 36])
        sheet.append([None, None, None, None])
        sheet.append(["2026-07", 5, None, 37])
        counts = pathlib.Path(folder.name) / "effectif.xlsx"
        workbook.save(counts)

        parsed = E.parse_effectif_file(counts)
        assert {(r["month"], r["category"], r["head_count"]) for r in parsed["effectif"]} == {
            ("2026-06", "C1", 4), ("2026-06", "C5", 2), ("2026-06", "COW", 36),
            ("2026-07", "C1", 5), ("2026-07", "COW", 37)}
        assert parsed["births"] == []

        result = db.import_effectif_csv(counts)
        assert result == {"effectif": 5, "births": 0}
        assert {r["category"]: r["head_count"] for r in db.effectif_for_month("2026-06")} == {
            "C1": 4, "C5": 2, "COW": 36}

        birth_book = openpyxl.Workbook()
        birth_sheet = birth_book.active
        birth_sheet.append(["Type", "Date", "Nombre de naissances", "Observations"])
        birth_sheet.append(["Naissance", datetime(2026, 6, 15), 3, "triplés"])
        births = pathlib.Path(folder.name) / "naissances.xlsx"
        birth_book.save(births)
        parsed = E.parse_effectif_file(births)
        assert parsed["births"] == [{"date": "2026-06-15", "number_of_births": 3,
                                     "notes": "triplés"}]
        assert db.import_effectif_csv(births) == {"effectif": 0, "births": 1}
        assert db.expected_birth_rows()[0]["number_of_births"] == 3

        empty = openpyxl.Workbook()
        empty_path = pathlib.Path(folder.name) / "vide.xlsx"
        empty.save(empty_path)
        try:
            E.parse_effectif_file(empty_path)
            raise AssertionError("classeur vide accepté")
        except ValueError:
            pass
    finally:
        db.con.close()
        db_folder.cleanup()
        folder.cleanup()


def test_template_headers_are_translated_and_importable():
    from backend.core.localization import AR, NAV, translated

    assert E.template_headers("fr") == list(E.TEMPLATE_COLUMNS)
    arabic = E.template_headers("ar")
    assert arabic[0] == "النوع" and arabic[3] == "العدد"
    assert arabic != list(E.TEMPLATE_COLUMNS)
    assert NAV["Effectif"] == "عدد القطيع"
    for text in ("Effectif du troupeau", "Ajouter un effectif", "Naissances prévues",
                 "Importer un fichier Excel ou CSV", "Télécharger le modèle",
                 "Pré-remplir depuis les animaux", "Effectif total", "Effectif moyen",
                 "Évolution jour par jour", "Contrôles et avertissements",
                 "Nombre de naissances", "Phase", "Têtes", "Le fichier Excel est vide.",
                 "Le fichier ne contient aucune ligne exploitable."):
        assert AR.get(text), f"traduction arabe manquante : {text}"
        assert translated(text, "ar") != text
    assert translated("Phase inconnue", "ar") == "مرحلة غير معروفة"
    assert translated("Aucun effectif mensuel saisi.", "ar") != "Aucun effectif mensuel saisi."
    # chiffres latins en arabe (0-9), jamais de chiffres arabes
    category_ar = translated("C1 — Veaux (0–3 mois)", "ar")
    assert "0" in category_ar and "3" in category_ar
    assert not any("٠" <= ch <= "٩" for ch in category_ar)
    from backend.core.localization import format_decimal
    assert format_decimal(1234.5, "fr") == "1 234,50"
    assert format_decimal(1234.5, "ar") == "1 234.50"
    assert format_decimal(12, "fr") == "12,00"

    db, folder = _db()
    try:
        model = db.export_effectif_template(pathlib.Path(folder.name) / "modele_ar.csv", "ar")
        with open(model, newline="", encoding="utf-8-sig") as source:
            assert next(csv.reader(source)) == arabic

        uploaded = _write_csv(pathlib.Path(folder.name) / "upload_ar.csv", arabic, [
            ["عدد", "2026-05", "C2", "9", "", "", ""],
            ["ولادة", "", "", "", "2026-05-12", "4", ""],
        ])
        result = db.import_effectif_csv(uploaded)
        assert result == {"effectif": 1, "births": 1}
        assert db.effectif_for_month("2026-05")[0]["head_count"] == 9
        assert db.expected_birth_rows()[0]["number_of_births"] == 4

        import openpyxl
        model_xlsx = db.export_effectif_template(
            pathlib.Path(folder.name) / "modele_ar.xlsx", "ar")
        workbook = openpyxl.load_workbook(model_xlsx)
        sheet = workbook.active
        assert [cell.value for cell in sheet[1]] == arabic
        assert sheet.sheet_view.rightToLeft is True
        assert sheet.title and sheet.title != "Sheet"
    finally:
        db.con.close()
        folder.cleanup()


# ------------------------------------------------------------------ lactation
def test_lactation_phases_and_transitions():
    cfg = {"phase1_max_days": 90, "phase2_max_days": 225, "phase3_max_days": 300,
           "dry_before_calving": 60}
    assert E.lactation_phase(10, None, cfg) == "peak"
    assert E.lactation_phase(90, None, cfg) == "peak"
    assert E.lactation_phase(91, None, cfg) == "declining"
    assert E.lactation_phase(225, None, cfg) == "declining"
    assert E.lactation_phase(226, None, cfg) == "late"
    assert E.lactation_phase(305, None, cfg) == "late"
    assert E.lactation_phase(600, None, cfg) == "late"   # > 300 j sans gestation : reste phase 3
    assert E.lactation_phase(150, 45, cfg) == "dry"
    assert E.lactation_phase(150, 10, cfg) == "dry"
    assert E.lactation_phase(150, 61, cfg) == "declining"
    assert E.lactation_phase(None, None, cfg) is None
    assert E.lactation_phase(-1, None, cfg) is None

    # les seuils sont configurables
    assert E.lactation_phase(95, None, {**cfg, "phase1_max_days": 100}) == "peak"

    transitions = E.phase_transitions("2026-01-01", "2027-01-01", cfg)
    assert [item["phase"] for item in transitions] == ["peak", "declining", "late", "dry"]
    assert transitions[0]["start"] == date(2026, 1, 1)
    assert transitions[0]["end"] == date(2026, 4, 1)
    assert transitions[1]["start"] == date(2026, 4, 2)
    assert transitions[1]["end"] == date(2026, 8, 14)
    assert transitions[2]["start"] == date(2026, 8, 15)
    assert transitions[2]["end"] == date(2026, 11, 1)
    assert transitions[3]["start"] == date(2026, 11, 2)      # 60 j avant le vêlage
    assert transitions[3]["end"] == date(2027, 1, 1)

    # sans date de vêlage suivant : cycle par défaut de 300 + 60 jours
    automatic = E.phase_transitions("2026-01-01", None, cfg)
    assert automatic[-1]["end"] == date(2026, 12, 27)
    assert E.phase_transitions(None, None, cfg) == []
    assert E.phase_transitions("2026-06-01", "2026-01-01", cfg) == []


def test_expected_calving_suggestions_do_not_assume_calf_count():
    animals = [
        {"repro_events": [{"event_type": "insemination", "date": "2026-01-01"}]},
        {"repro_events": [{"event_type": "insemination", "date": "2026-01-10",
                           "result": "negative"}]},
        {"repro_events": [{"event_type": "insemination", "date": "2025-01-01"}]},
        {"repro_events": []},
    ]
    suggestions = E.expected_calving_suggestions(animals, date(2026, 2, 1))
    assert suggestions == [{"date": date(2026, 1, 1) + timedelta(days=GESTATION_DAYS), "cows": 1}]
    assert "number_of_births" not in suggestions[0]
    assert E.expected_calving_suggestions([], date(2026, 2, 1)) == []

    db, folder = _db()
    try:
        animal = db.insert("animals", {"number": "V-9", "birth_date": "2020-01-01",
                                       "sex": "F", "current_category_code": "COW"})
        db.insert("repro_events", {"animal_id": animal, "event_type": "insemination",
                                   "date": "2026-03-01"})
        assert db.expected_calving_suggestions(date(2026, 4, 1)) == [
            {"date": date(2026, 3, 1) + timedelta(days=GESTATION_DAYS), "cows": 1}]
    finally:
        db.con.close()
        folder.cleanup()


# ------------------------------------------------------------------ pré-remplissage
def test_seed_effectif_from_animals_is_explicit():
    db, folder = _db()
    try:
        assert db.seed_effectif_from_animals("2026-05") == 0

        cow = db.insert("animals", {"number": "V-1", "birth_date": "2020-01-01",
                                    "sex": "F", "current_category_code": "COW"})
        db.insert("repro_events", {"animal_id": cow, "event_type": "calving",
                                   "date": "2024-01-01"})
        db.insert("animals", {"number": "G-1", "birth_date": "2019-01-01",
                              "sex": "F", "current_category_code": "C5"})

        assert db.seed_effectif_from_animals("2026-05") == len(E.CATEGORY_CODES)
        rows = {row["category"]: row["head_count"] for row in db.effectif_for_month("2026-05")}
        assert rows["COW"] == 1 and rows["C5"] == 1
        assert rows["C1"] == 0 and rows["C2"] == 0
        assert db.effectif_for_month("2026-06") == []        # aucun autre mois touché
    finally:
        db.con.close()
        folder.cleanup()


# ------------------------------------------------------------------ rapports
def _populate_animals(db):
    cow = db.insert("animals", {"number": "V-1", "birth_date": "2020-01-01",
                                "sex": "F", "current_category_code": "COW"})
    db.insert("repro_events", {"animal_id": cow, "event_type": "calving",
                               "date": "2024-01-01"})
    db.insert("animals", {"number": "G-1", "birth_date": "2026-10-01",
                          "sex": "F", "current_category_code": "C1"})


def test_report_prefers_manual_effectif_and_falls_back_to_animals():
    from services.reports import compare, herd_report

    db, folder = _db()
    try:
        _populate_animals(db)
        report = herd_report(db, "monthly", date(2026, 11, 16))
        assert report["sections"]["herd"]["source"] == "animals"
        assert report["sections"]["herd"]["head_count"] == 2

        db.set_effectif("2026-11", "COW", 40)
        db.set_effectif("2026-11", "C1", 5)
        db.insert("costs", {"date": "2026-11-05", "category": "feed", "amount": 4500})
        report = herd_report(db, "monthly", date(2026, 11, 16))
        herd = report["sections"]["herd"]
        assert herd["source"] == "effectif"
        assert herd["head_count"] == 45
        assert herd["by_category"] == {"COW": 40, "C1": 5}
        assert compare(report, report["previous"])        # la comparaison reste calculable

        # l'effectif pilote aussi les ratios par tête (alimentation, coûts)
        assert report["sections"]["feeding"]["feed_cost_per_cow_day"] == round(4500 / (45 * 30), 2)
        assert report["sections"]["costs"]["feed_per_cow_day"] == round(4500 / (45 * 30), 2)
    finally:
        db.con.close()
        folder.cleanup()


def test_exports_follow_language():
    from services.report_export import export_excel, export_pdf
    from services.reports import compare, herd_report

    db, folder = _db()
    try:
        _populate_animals(db)
        db.set_effectif("2026-11", "COW", 40)
        report = herd_report(db, "monthly", date(2026, 11, 16))
        rows = compare(report, report["previous"])

        french = pathlib.Path(folder.name) / "fr.xlsx"
        export_excel(report, rows, french, language="fr")
        import openpyxl
        workbook = openpyxl.load_workbook(french)
        assert workbook.sheetnames == ["Rapport", "Comparaison"]
        assert workbook["Rapport"].sheet_view.rightToLeft is not True

        arabic = pathlib.Path(folder.name) / "ar.xlsx"
        export_excel(report, rows, arabic, language="ar")
        workbook = openpyxl.load_workbook(arabic)
        assert workbook.sheetnames == ["تقرير", "مقارنة"]
        sheet = workbook["تقرير"]
        assert sheet.sheet_view.rightToLeft is True
        assert "إدارة قطيع الأبقار الحلوب" in sheet["A1"].value
        assert workbook["مقارنة"].sheet_view.rightToLeft is True
        assert workbook["مقارنة"]["A1"].value == "المؤشر"

        french_pdf = pathlib.Path(folder.name) / "fr.pdf"
        export_pdf(report, rows, french_pdf, language="fr")
        assert french_pdf.read_bytes()[:4] == b"%PDF"
        arabic_pdf = pathlib.Path(folder.name) / "ar.pdf"
        export_pdf(report, rows, arabic_pdf, language="ar")
        assert arabic_pdf.read_bytes()[:4] == b"%PDF"
    finally:
        db.con.close()
        folder.cleanup()


# ------------------------------------------------------------------ interface
def test_language_setting_persists():
    db, folder = _db()
    try:
        assert db.settings()["language"] == "fr"      # valeur par défaut
        db.set_setting("language", "ar")
    finally:
        path = db.path
        db.con.close()
    reopened = DB(path)
    try:
        assert reopened.settings()["language"] == "ar"
    finally:
        reopened.con.close()
        folder.cleanup()
