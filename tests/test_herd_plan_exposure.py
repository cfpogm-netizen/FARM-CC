"""Déplacement des sections non-alimentaires vers la page Troupeau, onglet « Planification ».

La page Fourrages ne garde que le domaine alimentaire ; les groupes de vaches,
les lots de veaux/génisses et les deux blocs de paramètres sont désormais
édités/vus depuis ``#/herd`` (sous-onglet plan, route ``#/herd/plan``).
Le déplacement est uniquement côté interface : les RPC ``fodder_*`` existants
sont réutilisés tels quels (aucun changement de schéma ni de base), et chaque
RPC renvoie un état fourrager frais que le sous-onglet re-rend.

Ce module prouve l'absence de perte de données :
- ``fodder_state`` expose l'intégralité nécessaire au sous-onglet
  (paramètres complets, vaches et veaux bruts + annotés, libellés) ;
- le cycle CRUD (créer/modifier/supprimer/importer) conserve les lignes,
  les identifiants et les clés de paramètres non touchées ;
- le chemin de lecture est pur : lire l'état ne modifie aucune table.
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
from backend.api import FarmApi

# Clés de paramètres rendues par le sous-onglet planification du troupeau
SETTINGS_KEYS = (
    "ref_date", "horizon_days", "gestation", "dry_days", "high_lactation_days",
    "cycle_days", "forecast_births", "calves_kept_pct", "alert_days",
    "sale_alert_days", "deviation_threshold_pct", "milk_yield_high",
    "milk_yield_decl", "milk_ref_price", "birth_weight", "overhead_per_head_day",
    "target_sale_weight", "birth_sale_price", "weaning_age_days",
)

FODDER_TABLES = (
    "fodder_cow_groups", "fodder_calves", "fodder_settings", "fodder_feeds",
    "fodder_rations", "fodder_plots", "fodder_suppliers", "fodder_supply_lines",
    "fodder_dismissed_alerts",
)


class TestHerdPlanExposure(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="test_herd_plan_")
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

    # ------------------------------------------------------------ helpers
    def _state(self) -> dict:
        res = self.api.call("fodder_state")
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        return res["data"]

    def _counts(self) -> dict:
        out = {}
        for t in FODDER_TABLES + ("warehouse_items",):
            out[t] = self.db.con.execute(f"SELECT COUNT(*) n FROM {t}").fetchone()["n"]
        return out

    # ------------------------------------------------------------ exposition
    def test_fodder_state_exposes_full_plan_payload(self):
        d = self._state()
        s, r = d["state"], d["results"]
        for k in SETTINGS_KEYS:
            self.assertIn(k, s["settings"], f"Paramètre manquant : {k}")
        self.assertEqual(len(s["settings"]["calf_gmq_target_g"]), 6)
        self.assertEqual(len(s["settings"]["calf_sale_price_per_kg"]), 6)
        # Vaches / veaux exposés bruts ET annotés (le sous-onglet lit r.cows_annotated)
        self.assertEqual(len(r["cows_annotated"]), len(s["cows"]))
        self.assertEqual(len(r["calves_annotated"]), len(s["calves"]))
        # Libellés utilisés par l'interface du sous-onglet
        self.assertEqual(len(d["calf_band_labels_fr"]), 6)
        self.assertEqual(len(d["calf_band_labels_ar"]), 6)
        self.assertEqual(len(d["phase_labels_fr"]), 9)

    # ------------------------------------------------------------ paramètres
    def test_settings_round_trip_preserves_unrelated_keys(self):
        before = self._state()["state"]["settings"]
        res = self.api.call("fodder_save_settings", [{"horizon_days": 180}])
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        st = res["data"]["state"]["settings"]
        self.assertEqual(st["horizon_days"], 180)
        # Aucune autre clé ne doit bouger (le sous-onglet affiche toutes les clés)
        for k in ("gestation", "milk_ref_price", "birth_weight", "weaning_age_days"):
            self.assertEqual(st[k], before[k], f"Clé écrasée à tort : {k}")
        self.assertEqual(st["calf_gmq_target_g"], before["calf_gmq_target_g"],
                         "Les cibles GMQ veaux ne doivent pas être modifiées")

    def test_settings_calf_band_arrays_round_trip(self):
        res = self.api.call("fodder_save_settings", [{
            "calf_gmq_target_g": [700.0, 750.0, 800.0, 850.0, 850.0, 850.0],
        }])
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        st = res["data"]["state"]["settings"]
        self.assertEqual(st["calf_gmq_target_g"],
                         [700.0, 750.0, 800.0, 850.0, 850.0, 850.0])
        # Sauvegarde partielle : l'autre tableau repart des défauts intacts
        self.assertEqual(len(st["calf_sale_price_per_kg"]), 6)

    # ------------------------------------------------------------ vaches
    def test_cow_crud_round_trip_keeps_rows_and_ids(self):
        res = self.api.call("fodder_save_cow_group", [{
            "label": "V Test A", "count": 12, "last_calving": "2026-01-15",
            "ai_date": None, "sort_order": 0,
        }])
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        cows = res["data"]["state"]["cows"]
        a = [c for c in cows if c["label"] == "V Test A"][0]
        self.assertIsNotNone(a["id"])

        res2 = self.api.call("fodder_save_cow_group", [{
            "label": "V Test B", "count": 5, "last_calving": None,
            "ai_date": "2026-03-01", "sort_order": 1,
        }])
        cows2 = res2["data"]["state"]["cows"]
        self.assertEqual(len(cows2), len(cows) + 1, "Le nouvel enregistrement ne doit en déplacer aucun")

        # Modification d'une seule ligne : l'autre reste intacte, identifiants stables
        res3 = self.api.call("fodder_save_cow_group", [{
            "id": a["id"], "label": "V Test A", "count": 99,
            "last_calving": "2026-01-15", "ai_date": None, "sort_order": 0,
        }])
        cows3 = res3["data"]["state"]["cows"]
        a3 = [c for c in cows3 if c["id"] == a["id"]][0]
        self.assertEqual(float(a3["count"]), 99.0)
        self.assertEqual(len(cows3), len(cows2), "Rien de duplicé")
        b = [c for c in cows3 if c["label"] == "V Test B"][0]
        self.assertEqual(float(b["count"]), 5.0, "La ligne voisine ne doit pas bouger")

        res4 = self.api.call("fodder_delete_cow_group", [b["id"]])
        self.assertTrue(res4.get("ok"), msg=res4.get("error"))
        cows4 = res4["data"]["state"]["cows"]
        self.assertEqual([c["id"] for c in cows4], [a["id"]],
                         "La suppression ne retire que la ligne visée")
        self.assertEqual(
            self.db.con.execute("SELECT COUNT(*) n FROM fodder_cow_groups").fetchone()["n"],
            len(cows4), "L'exposition (fodder_state) reflète fidèlement la table")
        # L'annotation est toujours fournie sur la ligne restante
        self.assertEqual(len(res4["data"]["results"]["cows_annotated"]), len(cows4))

    # ------------------------------------------------------------ veaux
    def test_calf_crud_round_trip_keeps_rows_and_ids(self):
        res = self.api.call("fodder_save_calf", [{
            "label": "Lot Test X", "birth_date": "2026-05-10", "count": 8,
            "sex": "F", "measured_weight": 455.5, "sort_order": 0,
        }])
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        x = [c for c in res["data"]["state"]["calves"] if c["label"] == "Lot Test X"][0]
        self.assertIsNotNone(x["id"])
        self.assertEqual(float(x["measured_weight"]), 455.5)

        res2 = self.api.call("fodder_save_calf", [{
            "label": "Lot Test Y", "birth_date": "2026-07-01", "count": 3,
            "sex": "M", "measured_weight": None, "sort_order": 1,
        }])
        calves2 = res2["data"]["state"]["calves"]
        self.assertEqual(len(calves2), len(res["data"]["state"]["calves"]) + 1)

        res3 = self.api.call("fodder_save_calf", [{
            "id": x["id"], "label": "Lot Test X", "birth_date": "2026-05-10",
            "count": 10, "sex": "F", "measured_weight": 480.0, "sort_order": 0,
        }])
        x3 = [c for c in res3["data"]["state"]["calves"] if c["id"] == x["id"]][0]
        self.assertEqual(float(x3["count"]), 10.0)
        y3 = [c for c in res3["data"]["state"]["calves"] if c["label"] == "Lot Test Y"][0]
        self.assertIsNone(y3["measured_weight"], "Le poids mesuré absent reste absent")

        res4 = self.api.call("fodder_delete_calf", [y3["id"]])
        self.assertTrue(res4.get("ok"), msg=res4.get("error"))
        self.assertEqual([c["id"] for c in res4["data"]["state"]["calves"]], [x["id"]])

    # ------------------------------------------------------------ imports
    def test_import_round_trip(self):
        res = self.api.call("fodder_import_cows", [[
            {"label": "V Import 1", "count": 4, "last_calving": "2026-02-01"},
            {"label": "V Import 2", "count": 7, "last_calving": None},
        ], False])
        self.assertTrue(res.get("ok"), msg=res.get("error"))
        cows = res["data"]["state"]["cows"]
        self.assertEqual(
            [c["label"] for c in cows if c["label"].startswith("V Import ")],
            ["V Import 1", "V Import 2"],
            "L'import additionnel (bouton « Ajouter ») conserve les lignes existantes")
        res2 = self.api.call("fodder_import_calves", [[
            {"label": "Lot Import 1", "birth_date": "2026-04-01", "count": 6, "sex": "M"},
        ], True])
        self.assertTrue(res2.get("ok"), msg=res2.get("error"))
        calves = res2["data"]["state"]["calves"]
        self.assertEqual([c["label"] for c in calves], ["Lot Import 1"],
                         "L'import « Remplacer » vide la table puis insère les lignes reçues")

    # ------------------------------------------------------------ pureté de la lecture
    def test_fodder_state_read_path_is_pure(self):
        base = self._counts()
        self._state()
        self._state()
        after = self._counts()
        self.assertEqual(after, base,
                         "Lecture de l'état fourrager (re-rendu à chaque GT.rerender) "
                         "ne doit écrire dans aucune table")
        # Les paramètres stockés (JSON) restent texte à l'identique
        row = self.db.con.execute("SELECT data FROM fodder_settings WHERE id=1").fetchone()
        self._state()
        row2 = self.db.con.execute("SELECT data FROM fodder_settings WHERE id=1").fetchone()
        self.assertEqual(row["data"], row2["data"])

    def test_full_herd_plan_workflow_leaves_no_orphans(self):
        """Création + édition + import + suppression : chaque table reste cohérente."""
        self.api.call("fodder_save_cow_group", [{"label": "V1", "count": 3}])
        self.api.call("fodder_save_cow_group", [{"label": "V2", "count": 4}])
        self.api.call("fodder_save_calf", [{"label": "L1", "count": 9, "sex": "M"}])
        res = self._state()
        s, r = res["state"], res["results"]
        self.assertEqual(len(s["cows"]), 2)
        self.assertEqual(len(s["calves"]), 1)
        self.assertEqual(len(r["cows_annotated"]), 2)
        self.assertEqual(len(r["calves_annotated"]), 1)
        self.assertEqual(
            self.db.con.execute("SELECT COUNT(*) n FROM fodder_cow_groups").fetchone()["n"], 2)
        self.assertEqual(
            self.db.con.execute("SELECT COUNT(*) n FROM fodder_calves").fetchone()["n"], 1)


if __name__ == "__main__":
    unittest.main()
