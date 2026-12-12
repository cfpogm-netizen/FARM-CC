"""Migration des stocks d'alimentation legacy (feeds / fodder_feeds) vers l'entrepôt central.

Couvre le plan de « Add in Warehouse first, Import into Animal storage » :
- migration idempotente au premier ouverture de la base (batch markers) ;
- mouvements de migration + liens species_feed_links ;
- zéro du stock legacy après migration ;
- nettoyage des placeholders qui ne supprime jamais les lignes migrées ;
- interdiction d'écrire le stock legacy (fodder_save_feed, save_record feeds).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SERVER_DIR = Path(__file__).resolve().parent.parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from backend.core.db import DB
from services import farm_expansion as fe
from backend.api import FarmApi


class TestFeedWarehouseMigration(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_feed_wh_")
        self.db_path = Path(self.tmp.name) / "animals_farm.db"
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")  # frontend="test" : pas de thread heartbeat (libère le DB)

    def tearDown(self) -> None:
        try:
            self.db.con.close()
        except Exception:
            pass
        try:
            self.tmp.cleanup()
        except Exception:
            pass  # best-effort : un thread résiduel peut retenir le fichier sur Windows

    def _reopen(self) -> None:
        """Fermer puis rouvrir la base : le constructeur relance la migration idempotente."""
        self.db.con.close()
        self.db = DB(self.db_path)
        self.api = FarmApi(self.db, frontend="test")

    def _warehouse(self, batch_id: str):
        return self.db.con.execute(
            "SELECT * FROM warehouse_items WHERE batch_id=?", (batch_id,)
        ).fetchone()

    def test_migrates_fodder_stock_to_warehouse(self):
        # Paille (idx=2) : 10 unités × 20 kg = 200 kg
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=10 WHERE idx=2")
        self.db.con.commit()
        self._reopen()

        item = self._warehouse("fodder-migration-2")
        self.assertIsNotNone(item, "Le stock fodder doit être migré vers l'entrepôt central")
        self.assertEqual(float(item["quantity"]), 200.0)
        self.assertEqual(item["category"], "feed")
        self.assertEqual(item["animal_type_code"], "cows")
        self.assertEqual(item["unit"], "kg")
        self.assertEqual(float(item["unit_cost"]), 25.0)

        mv = self.db.con.execute(
            "SELECT * FROM warehouse_movements WHERE ref_type='migration' AND ref_id=2"
        ).fetchone()
        self.assertIsNotNone(mv, "Un mouvement de migration doit être enregistré")
        self.assertEqual(mv["movement_type"], "in")
        self.assertEqual(float(mv["quantity_delta"]), 200.0)
        self.assertEqual(float(mv["balance_after"]), 200.0)

        link = self.db.con.execute(
            "SELECT * FROM species_feed_links WHERE warehouse_item_id=? AND animal_type_code='cows'",
            (item["id"],),
        ).fetchone()
        self.assertIsNotNone(link, "L'aliment migré doit rester lié aux vaches")
        self.assertEqual(int(link["is_active"]), 1)

        remaining = self.db.con.execute("SELECT stock_units FROM fodder_feeds WHERE idx=2").fetchone()
        self.assertEqual(float(remaining["stock_units"]), 0.0, "Le stock legacy doit être zéroé après migration")

    def test_migrates_standalone_feeds_stock(self):
        fid = self.db.insert("feeds", {"name": "Orge", "name_fr": "Orge", "qty": 250, "price": 12.5, "price_per_kg": 12.5})
        self._reopen()
        item = self._warehouse(f"feed-migration-{fid}")
        self.assertIsNotNone(item, "Le stock feeds autonome doit être migré vers l'entrepôt")
        self.assertEqual(float(item["quantity"]), 250.0)
        self.assertEqual(float(item["unit_cost"]), 12.5)
        left = self.db.con.execute("SELECT qty FROM feeds WHERE id=?", (fid,)).fetchone()
        self.assertEqual(float(left["qty"]), 0.0)

    def test_fodder_linked_feeds_rows_are_zeroed_not_duplicated(self):
        # Une ligne feeds liée à fodder_feeds (fodder_idx) duplique le stock : seule la ligne fodder migre.
        fid = self.db.insert("feeds", {"name": "Son de blé", "fodder_idx": 11, "qty": 99})
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=4 WHERE idx=11")  # 4 × 100 kg
        self.db.con.commit()
        self._reopen()

        self.assertIsNone(self._warehouse(f"feed-migration-{fid}"), "Pas de second article d'entrepôt pour une ligne liée")
        item = self._warehouse("fodder-migration-11")
        self.assertIsNotNone(item)
        self.assertEqual(float(item["quantity"]), 400.0)
        left = self.db.con.execute("SELECT qty FROM feeds WHERE id=?", (fid,)).fetchone()
        self.assertEqual(float(left["qty"]), 0.0, "Le stock dupliqué de la ligne liée doit être zéroé")

    def test_migration_is_idempotent_on_reopen(self):
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=5 WHERE idx=0")
        self.db.con.commit()
        self._reopen()
        expected = 5 * 897.0  # سيلاج الخرطال : 897 kg/balle
        self.assertEqual(float(self._warehouse("fodder-migration-0")["quantity"]), expected)

        before = self.db.con.execute("SELECT COUNT(*) FROM warehouse_items").fetchone()[0]
        self._reopen()
        after = self.db.con.execute("SELECT COUNT(*) FROM warehouse_items").fetchone()[0]
        self.assertEqual(before, after, "Re-ouvrir la base ne doit pas dupliquer les articles")
        self.assertEqual(float(self._warehouse("fodder-migration-0")["quantity"]), expected)

    def test_restocked_legacy_rows_top_up_existing_item(self):
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=5 WHERE idx=0")
        self.db.con.commit()
        self._reopen()
        # Le stock legacy est réapprovisionné ensuite : il ne doit pas être dupliqué mais ajouté.
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=2 WHERE idx=0")
        self.db.con.commit()
        self._reopen()
        self.assertEqual(float(self._warehouse("fodder-migration-0")["quantity"]), 7 * 897.0)
        self.assertEqual(float(self.db.con.execute("SELECT stock_units FROM fodder_feeds WHERE idx=0").fetchone()[0]), 0.0)

    def test_clean_warehouse_placeholders_keeps_migrated_items(self):
        # Nom qui ressemble à un placeholder, mais l'article est migré (marker de batch) : protégé.
        fid = self.db.insert("feeds", {"name": "test", "qty": 50})
        self._reopen()
        self.assertIsNotNone(self._warehouse(f"feed-migration-{fid}"))
        res = fe.clean_warehouse_placeholders(self.db)
        self.assertEqual(res["removed_count"], 0)
        self.assertIsNotNone(self._warehouse(f"feed-migration-{fid}"), "Le nettoyage ne doit jamais supprimer un article migré")
        # Son mouvement et son lien subsistent
        self.assertIsNotNone(self.db.con.execute(
            "SELECT 1 FROM warehouse_movements m JOIN warehouse_items w ON w.id=m.item_id "
            "WHERE w.batch_id=?", (f"feed-migration-{fid}",)
        ).fetchone())
        self.assertIsNotNone(self.db.con.execute(
            "SELECT 1 FROM species_feed_links l JOIN warehouse_items w ON w.id=l.warehouse_item_id "
            "WHERE w.batch_id=?", (f"feed-migration-{fid}",)
        ).fetchone())

    def test_fodder_save_feed_no_longer_writes_stock(self):
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=0 WHERE idx=0")
        self.db.con.commit()
        res = self.api.call("fodder_save_feed", [{
            "idx": 0, "unit": "بولة", "kg_per_unit": 897, "price_per_kg": 18,
            "stock_units": 99, "dry_matter_pct": 35, "actual_consumed_units": 0,
        }])
        self.assertTrue(res.get("ok"), msg=f"Expected ok=True, got: {res.get('error')}")
        row = self.db.con.execute("SELECT stock_units FROM fodder_feeds WHERE idx=0").fetchone()
        self.assertEqual(float(row["stock_units"]), 0.0, "fodder_save_feed ne doit plus écrire le stock legacy")

    def test_save_record_rejects_feeds_with_stock(self):
        res = self.api.call("save_record", ["feeds", {"name": "Aliment direct", "qty": 10}])
        self.assertFalse(res.get("ok"), "La création d'aliment avec stock doit être refusée")
        self.assertIn("Entrepôt", res.get("error") or "")
        # Une entrée de catalogue sans stock reste possible (profil nutritionnel pour le planificateur).
        res0 = self.api.call("save_record", ["feeds", {"name": "Aliment zéro", "qty": 0}])
        self.assertTrue(res0.get("ok"), msg=f"Expected ok=True, got: {res0.get('error')}")

    def test_available_warehouse_feeds_filtered_positive_stock(self):
        i0 = fe.save_warehouse_item(self.db, {"name": "Foin A", "category": "feed", "quantity": 0, "unit": "kg"})
        i1 = fe.save_warehouse_item(self.db, {"name": "Foin B", "category": "feed", "quantity": 100, "unit": "kg"})
        avail_ids = [f["id"] for f in fe.list_species_feeds(self.db, "cows")["available_warehouse_feeds"]]
        self.assertIn(i1["id"], avail_ids)
        self.assertNotIn(i0["id"], avail_ids, "Seuls les articles au stock > 0 sont proposés au lien")
        overview = fe.species_overview(self.db, "cows")
        self.assertNotIn(i0["id"], [f["id"] for f in overview["warehouse_feeds"]])

    def test_delete_warehouse_item_cascades_feed_links(self):
        item = fe.save_warehouse_item(self.db, {"name": "Foin C", "category": "feed", "quantity": 50, "unit": "kg"})
        fe.link_species_feed(self.db, "cows", item["id"])
        res = self.api.call("delete_warehouse_item", [item["id"]])
        self.assertTrue(res.get("ok"), msg=f"Expected ok=True, got: {res.get('error')}")
        self.assertIsNone(self.db.con.execute(
            "SELECT 1 FROM species_feed_links WHERE warehouse_item_id=?", (item["id"],)
        ).fetchone(), "La suppression d'un article doit cascader sur ses liens d'aliment")


if __name__ == "__main__":
    unittest.main()
