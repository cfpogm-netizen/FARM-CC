"""Consolidation 3.0 — parcelles fourragères, fournisseurs et stock réel dans l'entrepôt central.

Couvre :
- le stock du planificateur fourrages réinjecté depuis l'entrepôt
  (``warehouse_items`` « fodder-migration-<idx> ») dans ``fodder_get_state`` ;
- l'export idempotent d'une récolte de parcelle vers ``warehouse_items``
  (marque « fodder-plot-<id> », mouvement ``ref_type='plot_harvest'``,
  lien ``species_feed_links``) ;
- l'enregistrement d'une livraison fournisseur dans l'entrepôt
  (mouvement ``ref_type='supplier_delivery'``, mise à jour de la ligne) ;
- la vue ``warehouse_forage_overview`` (statut d'export, échéances de paiement) ;
- la propagation du prix catalogue vers le coût unitaire de l'article lié.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from backend.core.db import DB
from services import fodder_engine as fe_engine
from backend.api import FarmApi


class TestWarehouseFodderIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_wh_fodder_")
        self.db_path = Path(self.tmp.name) / "animals_farm.db"
        self.db = DB(self.db_path)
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

    # ------------------------------------------------------------ stock overlay
    def test_engine_plans_on_warehouse_stock(self):
        """Le stock legacy zéroé après migration : le moteur lit l'entrepôt."""
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=5 WHERE idx=2")
        self.db.con.commit()
        self.db.con.close()
        self.db = DB(self.db_path)  # relance la migration idempotente
        self.api = FarmApi(self.db, frontend="test")

        feed = [f for f in self.db.fodder_get_state()["feeds"] if f["idx"] == 2][0]
        # 5 unités × 20 kg = 100 kg dans l'entrepôt → 5 unités réinjectées
        self.assertEqual(float(feed["stock_units"]), 5.0)
        self.assertEqual(float(feed["warehouse_stock_kg"]), 100.0)
        # Le legacy est zéro mais le moteur voit bien le stock
        legacy = self.db.con.execute("SELECT stock_units FROM fodder_feeds WHERE idx=2").fetchone()
        self.assertEqual(float(legacy["stock_units"]), 0.0)

    def test_warehouse_unit_cost_feeds_planning_price(self):
        """Le coût unitaire de l'entrepôt (s'il est connu) sert au calcul des coûts."""
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=5 WHERE idx=2")
        self.db.con.commit()
        self.db.con.close()
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")
        item = self.db.con.execute(
            "SELECT id FROM warehouse_items WHERE batch_id='fodder-migration-2'"
        ).fetchone()
        self.assertIsNotNone(item)
        self.db.con.execute("UPDATE warehouse_items SET unit_cost=99.0 WHERE id=?", (item["id"],))
        self.db.con.commit()
        feed = [f for f in self.db.fodder_get_state()["feeds"] if f["idx"] == 2][0]
        self.assertEqual(float(feed["price_per_kg"]), 99.0)
        out = fe_engine.compute_all(self.db.fodder_get_state())
        self.assertIn("kpis", out)

    # ------------------------------------------------------------ plot export
    def _new_plot(self, **over) -> int:
        payload = {
            "label": "Parcelle Test", "crop_feed_idx": 3, "area_ha": 6.0,
            "sowing_date": "2026-09-01", "harvest_date": "2026-11-15",
            "yield_fresh_t_ha": 40.0, "yield_dm_t_ha": 8.0, "storage_loss_pct": 10,
        }
        payload.update(over)
        return self.db.fodder_save_plot(payload)

    def test_export_plot_harvest_creates_item_and_movement(self):
        pid = self._new_plot()
        res = self.api.call("fodder_export_plot_harvest", [pid])
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        # net = 6 ha × 40 t/ha × 1000 × (1 − 10 %) = 216 000 kg
        self.assertEqual(res["data"]["exported_kg"], 216000.0)
        item = res["data"]["item"]
        self.assertEqual(item["batch_id"], f"fodder-plot-{pid}")
        self.assertEqual(item["category"], "feed")
        self.assertEqual(float(item["quantity"]), 216000.0)
        mv = self.db.con.execute(
            "SELECT * FROM warehouse_movements WHERE ref_type='plot_harvest' AND ref_id=?", (pid,)
        ).fetchone()
        self.assertIsNotNone(mv)
        self.assertEqual(mv["movement_type"], "in")
        link = self.db.con.execute(
            "SELECT 1 FROM species_feed_links WHERE warehouse_item_id=? AND animal_type_code='cows'",
            (item["id"],),
        ).fetchone()
        self.assertIsNotNone(link)
        row = self.db.con.execute("SELECT * FROM fodder_plots WHERE id=?", (pid,)).fetchone()
        self.assertEqual(int(row["exported_to_warehouse"]), 1)
        self.assertEqual(int(row["warehouse_item_id"]), item["id"])

    def test_export_is_idempotent(self):
        pid = self._new_plot()
        self.assertTrue(self.api.call("fodder_export_plot_harvest", [pid])["ok"])
        # Second appel sans quantité explicite : no-op, pas de duplication
        res = self.api.call("fodder_export_plot_harvest", [pid])
        self.assertTrue(res["ok"])
        self.assertTrue(res["data"]["already_exported"])
        self.assertEqual(
            self.db.con.execute(
                "SELECT COUNT(*) n FROM warehouse_movements WHERE ref_type='plot_harvest' AND ref_id=?", (pid,)
            ).fetchone()["n"], 1,
            "Ré-exporter sans quantité ne doit pas dupliquer le mouvement")
        # Quantité explicite = récolte supplémentaire (top-up de l'article existant)
        res2 = self.api.call("fodder_export_plot_harvest", [pid, 100000])
        self.assertTrue(res2["ok"], msg=res2.get("error"))
        self.assertEqual(res2["data"]["item"]["quantity"], 316000.0)
        self.assertEqual(
            self.db.con.execute(
                "SELECT COUNT(*) n FROM warehouse_items WHERE batch_id=?", (f"fodder-plot-{pid}",)
            ).fetchone()["n"], 1,
            "Le top-up doit réutiliser l'article existant (pas de second article)")

    def test_export_refused_without_yield(self):
        pid = self._new_plot(area_ha=0.0, yield_fresh_t_ha=0.0)
        res = self.api.call("fodder_export_plot_harvest", [pid])
        self.assertFalse(res["ok"], "Aucune récolte calculable : refus attendu")

    # ------------------------------------------------------------ supplier delivery
    def test_record_supplier_delivery_tops_up_warehouse(self):
        sid = self.db.fodder_save_supplier({"name": "TestCoop", "payment_term_days": 30})
        lid = self.db.fodder_save_supply_line({
            "supplier_id": sid, "feed_idx": 4, "share_pct": 50,
            "agreed_price_per_kg": 30, "delivered_units": 0,
            "delivery_date": "2026-11-01", "paid_amount": 0,
        })
        res = self.api.call("record_supplier_delivery", [lid, 100, "2026-11-01"])
        self.assertTrue(res["ok"], msg=res.get("error"))
        feed4 = [f for f in self.db.fodder_get_state()["feeds"] if f["idx"] == 4][0]
        expected_kg = round(100 * float(feed4["kg_per_unit"]), 1)
        item = self.db.con.execute(
            "SELECT quantity, unit_cost FROM warehouse_items WHERE batch_id='fodder-migration-4'"
        ).fetchone()
        self.assertIsNotNone(item, "L'article de l'aliment doit être créé/réapprovisionné")
        self.assertEqual(float(item["quantity"]), expected_kg)
        self.assertEqual(float(item["unit_cost"]), 30.0, "Le prix convenu alimente le coût unitaire")
        line = self.db.con.execute("SELECT delivered_units FROM fodder_supply_lines WHERE id=?", (lid,)).fetchone()
        self.assertEqual(float(line["delivered_units"]), 100.0)
        # Deuxième livraison : le même article est réapprovisionné, pas dupliqué
        res2 = self.api.call("record_supplier_delivery", [lid, 50])
        self.assertTrue(res2["ok"], msg=res2.get("error"))
        self.assertEqual(
            self.db.con.execute(
                "SELECT COUNT(*) n FROM warehouse_items WHERE batch_id='fodder-migration-4'"
            ).fetchone()["n"], 1)

    # ------------------------------------------------------------ forage overview
    def test_warehouse_forage_overview_annotates(self):
        pid = self._new_plot()
        sid = self.db.fodder_save_supplier({"name": "Coop Échéance", "payment_term_days": 30})
        lid = self.db.fodder_save_supply_line({
            "supplier_id": sid, "feed_idx": 4, "share_pct": 50,
            "agreed_price_per_kg": 10, "delivered_units": 100,
            "delivery_date": date.today().isoformat(), "paid_amount": 0,
        })
        self.api.call("fodder_export_plot_harvest", [pid])
        ov = self.api.call("warehouse_forage_overview")
        self.assertTrue(ov["ok"], msg=ov.get("error"))
        plot = [p for p in ov["data"]["plots"] if p["id"] == pid][0]
        self.assertTrue(plot["exported"])
        self.assertIsNotNone(plot["warehouse_item_id"], "La parcelle doit pointer son article d'entrepôt")
        self.assertGreater(plot["net_fresh_kg"], 0)
        line = [l for l in ov["data"]["supply_lines"] if l["id"] == lid][0]
        expected_due = (date.today() + timedelta(days=30)).isoformat()
        self.assertEqual(line["due_date"], expected_due, "Échéance = livraison + délai fournisseur")
        self.assertEqual(line["due_state"], "due", "Échéance future non réglée")
        self.assertEqual(line["sup_name"], "Coop Échéance")

    # ------------------------------------------------------------ price propagation
    def test_fodder_save_feed_propagates_price_to_warehouse(self):
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=5 WHERE idx=2")
        self.db.con.commit()
        self.db.con.close()
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")
        # Coût d'entrepôt inconnu (0) : le prix catalogue le remplit.
        self.db.con.execute("UPDATE warehouse_items SET unit_cost=0 WHERE batch_id='fodder-migration-2'")
        self.db.con.commit()
        res = self.api.call("fodder_save_feed", [{
            "idx": 2, "unit": "بالة", "kg_per_unit": 20, "price_per_kg": 42,
            "dry_matter_pct": 88, "actual_consumed_units": 0,
        }])
        self.assertTrue(res["ok"], msg=res.get("error"))
        item = self.db.con.execute(
            "SELECT unit_cost FROM warehouse_items WHERE batch_id='fodder-migration-2'"
        ).fetchone()
        self.assertIsNotNone(item)
        self.assertEqual(float(item["unit_cost"]), 42.0, "Le prix catalogue propage le coût inconnu de l'entrepôt")
        # Un prix d'entrepôt explicite (non nul) doit faire foi : non écrasé
        self.db.con.execute(
            "UPDATE warehouse_items SET unit_cost=99.0 WHERE batch_id='fodder-migration-2'")
        self.db.con.commit()
        res2 = self.api.call("fodder_save_feed", [{
            "idx": 2, "unit": "بالة", "kg_per_unit": 20, "price_per_kg": 42,
            "dry_matter_pct": 88, "actual_consumed_units": 0,
        }])
        self.assertTrue(res2["ok"])
        item2 = self.db.con.execute(
            "SELECT unit_cost FROM warehouse_items WHERE batch_id='fodder-migration-2'"
        ).fetchone()
        self.assertEqual(float(item2["unit_cost"]), 99.0, "Le prix d'entrepôt explicite ne doit pas être écrasé")


if __name__ == "__main__":
    unittest.main()
