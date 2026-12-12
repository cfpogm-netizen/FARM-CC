"""Tests du programme ovin (3 agnelages en 2 ans, live_production, GMQ, tâches).

Couvre le port de « Gestion du troupeau ovin.html » dans les conventions
multi-espèces : catalogue à 9 types (dont live_production distinct de meat),
colonnaires additifs de species_animals, section sheep_program des réglages,
tâches sanitaires & validation des types de production.
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from backend.core.db import DB
from services import farm_expansion as fe
from services.farm_expansion import migrations as fe_migrations
from backend.api import FarmApi


class TestSheepProgram(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_sheep_")
        self.db = DB(Path(self.tmp.name) / "animals_farm.db")
        self.api = FarmApi(self.db, frontend="test")

    def tearDown(self) -> None:
        try:
            self.db.con.close()
        except Exception:
            pass
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def _ok(self, res: dict):
        self.assertTrue(res.get("ok"), msg=f"Expected ok=True, got: {res}")
        return res.get("data")

    # ------------------------------------------------------------ catalogue
    def test_catalog_has_nine_types_including_live_production(self):
        cat = self._ok(self.api.call("production_types_catalog"))
        self.assertEqual(len(cat), 9)
        by_key = {p["key"]: p for p in cat}
        self.assertIn("live_production", by_key)
        live = by_key["live_production"]
        self.assertEqual(live["name_fr"], "Animaux vivants (poids vif)")
        self.assertEqual(live["name_ar"], "حيوانات حية (الوزن الحي)")
        self.assertEqual(live["default_unit"], "kg")
        # distinct de meat : même unité mais libellés différents
        self.assertNotEqual(live["name_fr"], by_key["meat"]["name_fr"])

    def test_sheep_default_enabled_types_include_live_production(self):
        st = self._ok(self.api.call("get_species_settings", ["sheep"]))
        self.assertIn("live_production", st["production"]["enabled_types"])
        self.assertIn("meat", st["production"]["enabled_types"])
        # section additif du programme ovin présente par défaut
        self.assertIn("sheep_program", st)
        self.assertEqual(st["sheep_program"]["cycle_days"], 243)
        self.assertEqual(st["sheep_program"]["lots_count"], 3)
        self.assertEqual(st["sheep_program"]["stagger_days"], 81)

    # ------------------------------------------------------------ animaux
    def test_save_species_animal_persists_sheep_attributes(self):
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        row = self._ok(self.api.call("save_species_animal", [{
            "animal_type_code": "sheep", "tag_or_batch": "O-012", "count": 1,
            "sex": "M", "breed": "Rousseline", "birth_or_stock_date": "2026-03-15",
            "lot": "ram", "bw_kg": 4.3, "w30_kg": 12.1, "w90_kg": 31.5,
            "milk_yield": 2.5, "sire_ref": "O-001", "dam_ref": "O-100",
            "color": "brun", "avg_weight_kg": 31.5,
        }]))
        self.assertEqual(row["lot"], "ram")
        self.assertEqual(row["bw_kg"], 4.3)
        self.assertEqual(row["sire_ref"], "O-001")
        self.assertEqual(row["dam_ref"], "O-100")
        self.assertEqual(row["color"], "brun")
        # GMQ dans la vue programme
        summary = self._ok(self.api.call("sheep_program", ["sheep", ""]))
        a = [x for x in summary["animals"] if x["tag_or_batch"] == "O-012"][0]
        self.assertEqual(a["gmq_0_30"], 260.0)      # (12.1-4.3)/30*1000
        self.assertAlmostEqual(a["gmq_30_90"], 323.3, delta=0.1)  # (31.5-12.1)/60*1000

    def test_gmq_helpers(self):
        self.assertEqual(fe.gmq_0_30({"bw_kg": 4.3, "w30_kg": 12.1}), 260.0)
        self.assertAlmostEqual(fe.gmq_30_90({"w30_kg": 12.1, "w90_kg": 31.5}), 323.3333, places=3)
        self.assertIsNone(fe.gmq_0_30({"bw_kg": 4.3}))  # w30 manquant
        self.assertIsNone(fe.gmq_30_90({"w30_kg": 12.1}))

    # ------------------------------------------------------------ production vivante
    def test_live_production_log_with_head_count(self):
        self._ok(self.api.call("toggle_animal_type", ["sheep", True]))
        log = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "sheep", "log_date": "2026-06-01",
            "metric_type": "live_production", "quantity": 31.5, "unit": "kg",
            "head_count": 2, "revenue_amount": 6300.0, "notes": "Agn. O-012",
        }]))
        self.assertEqual(log["metric_type"], "live_production")
        self.assertEqual(log["head_count"], 2)
        self.assertEqual(log["quantity"], 31.5)
        # visible dans le récap programme (libellé FR)
        summary = self._ok(self.api.call("sheep_program", ["sheep", ""]))
        recent = summary["recent_production"]
        self.assertTrue(any(p["metric_type"] == "Animaux vivants (poids vif)" for p in recent))
        # le libellé FR est aussi accepté comme metric_type
        log2 = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "sheep", "log_date": "2026-06-02",
            "metric_type": "Animaux vivants (poids vif)", "quantity": 10.0,
        }]))
        self.assertEqual(log2["quantity"], 10.0)

    def test_invalid_production_type_rejected(self):
        res = self.api.call("save_species_production", [{
            "animal_type_code": "chicken", "log_date": "2026-06-01",
            "metric_type": "Lait", "quantity": 1.0,
        }])
        self.assertFalse(res["ok"])
        self.assertIn("non activé", res.get("error", ""))
        # et un type valide pour chicken reste accepté
        ok = self._ok(self.api.call("save_species_production", [{
            "animal_type_code": "chicken", "log_date": "2026-06-01",
            "metric_type": "eggs", "quantity": 50.0,
        }]))
        self.assertEqual(ok["quantity"], 50.0)

    # ------------------------------------------------------------ calendrier & KPI
    def test_mating_cycles(self):
        from datetime import timedelta
        base = date(2026, 1, 1)
        prog = {"mating_start": "2026-01-01", "lots_count": 3,
                "stagger_days": 81, "cycle_days": 243}
        cycles = fe.mating_cycles(prog, today=base)
        self.assertEqual(len(cycles), 9)
        by_key = {(c["lot"], c["cycle"]): c for c in cycles}
        # lot A cycle 1 : jalons relatifs à la lutte
        self.assertEqual(by_key[("A", 1)]["mating"], base.isoformat())
        self.assertEqual(by_key[("A", 1)]["flush"], (base - timedelta(days=21)).isoformat())
        self.assertEqual(by_key[("A", 1)]["lambing"], (base + timedelta(days=152)).isoformat())
        self.assertEqual(by_key[("A", 1)]["weaning"], (base + timedelta(days=212)).isoformat())
        self.assertEqual(by_key[("A", 1)]["next_mating"], (base + timedelta(days=243)).isoformat())
        # lots B / C décalés de 81 / 162 j, cycle 3 = +2 cycles
        self.assertEqual(by_key[("B", 1)]["mating"], (base + timedelta(days=81)).isoformat())
        self.assertEqual(by_key[("C", 1)]["mating"], (base + timedelta(days=162)).isoformat())
        self.assertEqual(by_key[("A", 3)]["mating"], (base + timedelta(days=486)).isoformat())
        # « 3 agnelages en 2 ans » : chaque lot agnelle 3 fois ; le lot A
        # (départ à la lutte) a ses 3 agnelages sous 2 ans
        lot_a_last = max(date.fromisoformat(c["lambing"]) for c in cycles if c["lot"] == "A")
        self.assertLess(lot_a_last, base + timedelta(days=730))
        for lot in ("A", "B", "C"):
            self.assertEqual(sum(1 for c in cycles if c["lot"] == lot), 3)

    def test_repro_kpis(self):
        k = fe.repro_kpis({"kpis": {"exp": 100, "lam": 88, "born": 132,
                                    "wean": 120, "interval_days": 250}})
        self.assertEqual(k["fertility_pct"], 88.0)
        self.assertEqual(k["prolificacy_pct"], 150.0)
        self.assertAlmostEqual(k["viability_pct"], 90.9, delta=0.05)
        # 88 * 150 * 90.909.. / 10000 * 365/250 = 120 * 1.46 = 175.2
        self.assertAlmostEqual(k["weaned_per_ewe_year"], 175.2, delta=0.1)
        self.assertEqual(k["interval_days"], 250)

    # ------------------------------------------------------------ tâches & réglages
    def test_toggle_sheep_task(self):
        self._ok(self.api.call("toggle_sheep_task", ["sheep", "A1-21", True]))
        st = self._ok(self.api.call("get_species_settings", ["sheep"]))
        self.assertTrue(st["sheep_program"]["done_tasks"]["A1-21"])
        self._ok(self.api.call("toggle_sheep_task", ["sheep", "A1-21", False]))
        st = self._ok(self.api.call("get_species_settings", ["sheep"]))
        self.assertFalse(st["sheep_program"]["done_tasks"]["A1-21"])
        # les autres sections du programme ne sont pas perdues
        self.assertEqual(st["sheep_program"]["cycle_days"], 243)

    def test_save_sheep_program_merges_without_losing_section(self):
        res = self._ok(self.api.call("save_sheep_program", ["sheep", {
            "mating_start": "2026-12-01", "ewe_count": 45,
            "kpis": {"exp": 40, "lam": 35},
        }]))
        spg = res["sheep_program"] if "sheep_program" in res else res
        self.assertEqual(spg["mating_start"], "2026-12-01")
        self.assertEqual(spg["ewe_count"], 45)
        self.assertEqual(spg["kpis"]["exp"], 40)
        # sections précédentes conservées (additif)
        st = self._ok(self.api.call("get_species_settings", ["sheep"]))
        self.assertEqual(st["sheep_program"]["stagger_days"], 81)
        self.assertEqual(st["sheep_program"]["refs"]["fertility_pct"], 90)

    # ------------------------------------------------------------ migration
    def test_migration_idempotent_and_additive(self):
        db = self.db
        # une ligne de réglages ovin « ancienne » sans live_production
        doc = json.loads(json.dumps({
            "general_breeding": {}, "alert_thresholds": {},
            "production": {"enabled_types": ["meat"], "custom_types": [
                {"key": "custom_lait", "label_fr": "Lait fermenté", "label_ar": "لبن", "unit": "L"}]},
            "feed_rations": {}, "health_rules": {}, "sheep_program": {"cycle_days": 243},
        }))
        db.con.execute(
            """INSERT INTO species_settings(animal_type_code, settings_json, updated_at)
               VALUES('sheep', ?, CURRENT_TIMESTAMP)
               ON CONFLICT(animal_type_code) DO UPDATE SET settings_json=excluded.settings_json""",
            (json.dumps(doc, ensure_ascii=False),),
        )
        db.con.commit()
        fe_migrations.apply_expansion_migration(db)
        first = json.loads(db.con.execute(
            "SELECT settings_json FROM species_settings WHERE animal_type_code='sheep'").fetchone()["settings_json"])
        self.assertIn("live_production", first["production"]["enabled_types"])
        self.assertIn("meat", first["production"]["enabled_types"])
        self.assertEqual(first["production"]["custom_types"][0]["label_fr"], "Lait fermenté")
        # idempotence : 2e passage n'ajoute pas en double, ni les colonnes
        fe_migrations.apply_expansion_migration(db)
        second = json.loads(db.con.execute(
            "SELECT settings_json FROM species_settings WHERE animal_type_code='sheep'").fetchone()["settings_json"])
        self.assertEqual(second["production"]["enabled_types"].count("live_production"), 1)
        cols = {r[1] for r in db.con.execute("PRAGMA table_info(species_animals)")}
        for c in ("lot", "bw_kg", "w30_kg", "w90_kg", "milk_yield", "sire_ref", "dam_ref", "color"):
            self.assertIn(c, cols)
        self.assertIn("head_count", {r[1] for r in db.con.execute("PRAGMA table_info(species_production_logs)")})

    # ------------------------------------------------------------ fiche & généalogie
    def test_animal_card_and_inbreeding(self):
        animals = [
            {"tag_or_batch": "R-1", "sex": "M", "sire_ref": "G-1", "dam_ref": "M-1"},
            {"tag_or_batch": "G-1", "sire_ref": None, "dam_ref": None},
            {"tag_or_batch": "M-1", "sex": "F", "sire_ref": None, "dam_ref": None},
            {"tag_or_batch": "L-1", "sex": "F", "sire_ref": "R-1", "dam_ref": "M-1",
             "birth_or_stock_date": "2026-05-01", "lot": "lamb"},
        ]
        card = fe.animal_card(animals, "L-1", today=date(2026, 12, 1))
        self.assertTrue(card["found"])
        # grands-parents = [père du père, mère du père, père de la mère, mère de la mère]
        self.assertEqual(card["grandparents"], ["G-1", "M-1", None, None])
        self.assertIn("M-1", card["inbreeding"])  # mère R-1 et mère L-1 en commun
        tasks = [t["key"] for t in fe.health_tasks(animals, {}, today=date(2026, 12, 1))]
        self.assertIn("L-10", tasks)  # jalon colostrum de L-1
        self.assertIn("L-130", tasks)  # jalon 30 j

    # ------------------------------------------------------------ langue arabe
    def test_lots_and_tasks_are_localized_in_arabic(self):
        """lang="ar" : lots, jalons sanitaires et « lot X (cycle Y) » en arabe."""
        fr_lots = fe.sheep_lots("fr")
        ar_lots = fe.sheep_lots("ar")
        self.assertEqual(fr_lots["lamb"], "Agneaux")
        self.assertEqual(ar_lots["lamb"], "حملان")
        self.assertNotEqual(fr_lots, ar_lots)

        animals = [{"tag_or_batch": "L-1", "sex": "F", "lot": "lamb",
                    "birth_or_stock_date": "2026-05-01"}]
        fr = fe.health_tasks(animals, {}, today=date(2026, 12, 1), lang="fr")
        ar = fe.health_tasks(animals, {}, today=date(2026, 12, 1), lang="ar")
        self.assertIn("Colostrum", fr[0]["label"])
        self.assertIn("الكولستروم", ar[0]["label"])
        # clés stables : la langue ne change pas l'identité des tâches
        self.assertEqual([t["key"] for t in fr], [t["key"] for t in ar])
        # « lot A (cycle 1) : … » devient « دفعة A (دورة 1) : … »
        self.assertTrue(any(t["label"].startswith("lot ") for t in fr))
        self.assertTrue(any(t["label"].startswith("دفعة ") for t in ar))

    def test_animal_card_lot_follows_lang(self):
        animals = [{"tag_or_batch": "L-1", "sex": "F", "lot": "lamb",
                    "birth_or_stock_date": "2026-05-01"}]
        fr = fe.animal_card(animals, "L-1", today=date(2026, 12, 1), lang="fr")
        ar = fe.animal_card(animals, "L-1", today=date(2026, 12, 1), lang="ar")
        self.assertEqual(fr["lot"], "Agneaux")
        self.assertEqual(ar["lot"], "حملان")

    def test_api_sheep_program_follows_language_setting(self):
        """L'API passe la langue des réglages à sheep_program_summary."""
        self.db.set_setting("language", "ar")
        out = self.api.sheep_program("sheep")
        self.assertEqual(out["lots"]["lamb"], "حملان")
        self.assertTrue(any(t["label"].startswith("دفعة ") for t in out["health_tasks"]))
        self.db.set_setting("language", "fr")
        self.assertEqual(self.api.sheep_program("sheep")["lots"]["lamb"], "Agneaux")


if __name__ == "__main__":
    unittest.main()
