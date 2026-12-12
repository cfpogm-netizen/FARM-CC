"""Tests for the offline Farm Assistant calculation tools (EN/FR/AR)."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from backend.core.db import DB
from asstant import FarmAssistant, farm_actions as actions, normalize_for_nlu, validate_knowledge
from backend.api import FarmApi


TODAY = date(2026, 6, 1)


class AssistantKnowledgeTests(unittest.TestCase):
    def test_knowledge_references_existing_actions(self) -> None:
        report = validate_knowledge()
        self.assertTrue(report["valid"], report["issues"])
        self.assertGreaterEqual(report["catalog_topics"], 10)
        for action_id in (
            "calc_best_feed_mix",
            "calc_group_needs",
            "calc_feed_stock",
            "calc_repro_kpis",
            "calc_growth_performance",
            "calc_cost_margin",
            "calc_herd_summary",
            "calc_milk_production",
            "get_app_developer",
        ):
            self.assertIn(action_id, report["actions"])

    def test_ambiguous_format_questions_get_clarification(self) -> None:
        bot = FarmAssistant()
        cases = [
            ("اعطيني المخطط", "ar"),
            ("مخطط", "ar"),
            ("تقرير", "ar"),
            ("مريض", "ar"),
            ("تنبيه", "ar"),
            ("chart", "en"),
            ("report", "en"),
            ("sick", "en"),
            ("alert", "en"),
            ("graphique", "fr"),
            ("rapport", "fr"),
            ("malade", "fr"),
            ("alerte", "fr"),
        ]
        for query, lang in cases:
            with self.subTest(query=query):
                res = bot.ask(query, context={"lang": lang})
                self.assertEqual(res["action"], "clarification", res)
                self.assertTrue(res["data"].get("quick_actions"), res)
                self.assertNotIn("الحماض", res["reply"], res)
                self.assertNotIn("SARA", res["reply"], res)
                self.assertTrue(all(a.get("kind") in {"ask", "report"} for a in res["data"]["quick_actions"]), res)

    def test_unrelated_medium_confidence_query_does_not_suggest_veterinary(self) -> None:
        bot = FarmAssistant()
        res = bot.ask("اعطيني المخطط", context={"lang": "ar"})
        self.assertNotEqual(res["action"], "did_you_mean", res)
        self.assertNotIn("الحماض", res["reply"], res)
        self.assertNotIn("SARA", res["reply"], res)
        self.assertFalse(res["data"].get("suggestions"), res)

        ood = bot.ask("how do I fix my bike", context={"lang": "en"})
        self.assertEqual(ood["action"], "fallback", ood)
        self.assertFalse(ood["data"].get("suggestions"), ood)

    def test_multilingual_intent_classification(self) -> None:
        bot = FarmAssistant()
        cases = [
            ("CALCULATE THE BEST FOOD MIX FOR THE GROUP G1", "best_feed_mix"),
            ("best mix for G1", "best_feed_mix"),
            ("calcule la meilleure ration pour le groupe G1", "best_feed_mix"),
            ("ration optimale du groupe 1", "best_feed_mix"),
            ("احسب أفضل خلطة علفية للمجموعة G1", "best_feed_mix"),
            ("احسب أفضل خلطة للمجموعة 1", "best_feed_mix"),
            ("calculate nutrient needs for group G1", "group_nutrition_needs"),
            ("calcule les besoins nutritionnels du groupe G1", "group_nutrition_needs"),
            ("احسب الاحتياجات الغذائية للمجموعة G1", "group_nutrition_needs"),
            ("calculate feed stock for the next 30 days", "feed_stock_forecast"),
            ("prévision du stock d'aliments sur 30 jours", "feed_stock_forecast"),
            ("توقع مخزون الأعلاف لمدة 30 يومًا", "feed_stock_forecast"),
            ("calculate the conception rate", "repro_kpis"),
            ("calcule le taux de conception", "repro_kpis"),
            ("احسب معدل الإخصاب", "repro_kpis"),
            ("calculate average daily gain", "growth_performance"),
            ("calcule le gain moyen quotidien", "growth_performance"),
            ("احسب متوسط الزيادة الوزنية اليومية", "growth_performance"),
            ("calculate the cost per litre of milk", "cost_margin"),
            ("calcule le coût par litre de lait", "cost_margin"),
            ("احسب تكلفة لتر الحليب", "cost_margin"),
            ("montre la composition du troupeau", "herd_summary"),
            ("اعرض تركيبة القطيع", "herd_summary"),
            ("calculate total milk production this month", "milk_production"),
            ("calcule la production totale de lait ce mois", "milk_production"),
            ("احسب إجمالي إنتاج الحليب هذا الشهر", "milk_production"),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                intent, confidence = bot.predict_intent(text)
                self.assertEqual(intent, expected)
                self.assertGreaterEqual(confidence, 0.4)

    def test_group_and_period_entities(self) -> None:
        bot = FarmAssistant()
        self.assertEqual(bot.extract_entities("best mix for group G1").get("group_id"), "G1")
        self.assertEqual(bot.extract_entities("ration du lot g2").get("group_id"), "g2")
        self.assertEqual(
            bot.extract_entities("احسب مخزون الأعلاف للثلاثين يومًا القادمة").get("days"), 30
        )
        self.assertEqual(bot.extract_entities("stock pour trente jours").get("days"), 30)
        self.assertEqual(bot.extract_entities("forecast for sixty days").get("days"), 60)

    def test_arabic_letter_variants_normalize_identically(self) -> None:
        self.assertEqual(
            normalize_for_nlu("أفضل خلطة علفية للمجموعة 1"),
            normalize_for_nlu("افضل خلطه علفيه للمجموعه 1"),
        )
        self.assertEqual(
            normalize_for_nlu("إنتاج الحليب الشهري"),
            normalize_for_nlu("انتاج الحليب الشهري"),
        )
        bot = FarmAssistant()
        intent, confidence = bot.predict_intent("افضل خلطه علفيه للمجموعه 1")
        self.assertEqual(intent, "best_feed_mix")
        self.assertGreaterEqual(confidence, 0.90)

    def test_typos_above_60_percent_answer_directly(self) -> None:
        bot = FarmAssistant()
        cases = [
            ("caluclate best fed mix for grop G1", "best_feed_mix"),
            ("avarage mlk yeld for cow 104", "milk_average"),
            ("calculr la meileure raton pour groupe G1", "best_feed_mix"),
            ("احسب متوسظ الحليب للبقرة 104", "milk_average"),
            ("تقرير اسبوعي للطباعه", "printable_report"),
        ]
        for query, expected_intent in cases:
            with self.subTest(query=query):
                intent, confidence = bot.predict_intent(query)
                self.assertEqual(intent, expected_intent)
                self.assertGreaterEqual(confidence, 0.60)

    def test_did_you_mean_deduplicates_same_group_and_caps_at_two(self) -> None:
        bot = FarmAssistant()
        # Partial/misspelled queries in the 25%–59% band must suggest <= 2 distinct groups.
        for query in ("milk", "حليب", "stck dalimentation", "conception"):
            with self.subTest(query=query):
                res = bot.ask(query, context={"lang": "en"})
                self.assertEqual(res["action"], "did_you_mean", res)
                self.assertGreaterEqual(res["confidence"], 0.25)
                self.assertLess(res["confidence"], 0.60)
                details = res["data"]["suggestion_details"]
                self.assertGreaterEqual(len(details), 1)
                self.assertLessEqual(len(details), 2)
                groups = [item["group"] for item in details]
                self.assertEqual(len(groups), len(set(groups)), "Duplicate group in suggestions")

    def test_same_group_keeps_highest_scoring_question(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            kb_path = Path(tmpdir) / "kb.json"
            kb_path.write_text(
                """{
                  "config": {
                    "confidence_threshold": 0.60,
                    "suggestion_min_threshold": 0.25,
                    "max_suggestions": 2
                  },
                  "intents": [
                    {
                      "intent": "milking_hours",
                      "group": "milking_schedule",
                      "action_id": "static_answer",
                      "examples": [
                        "when is the morning milking time at the farm",
                        "what time is morning milking",
                        "evening dairy parlor milking schedule hours"
                      ],
                      "templates": {
                        "ok": {"en": "Milking is at 05:30 and 17:30.", "fr": "Traite à 05h30 et 17h30.", "ar": "الحلب الساعة 05:30 و 17:30."}
                      }
                    },
                    {
                      "intent": "calving_care",
                      "group": "calving_care",
                      "action_id": "static_answer",
                      "examples": [
                        "how to prepare clean calving pen"
                      ],
                      "templates": {
                        "ok": {"en": "Prepare clean straw bedding.", "fr": "Préparez une litière propre.", "ar": "جهز فرشة نظيفة."}
                      }
                    }
                  ]
                }""",
                encoding="utf-8",
            )
            bot = FarmAssistant(knowledge_path=kb_path)
            res = bot.ask("mornig milkng", context={"lang": "en"})
            self.assertEqual(res["action"], "did_you_mean")
            details = res["data"]["suggestion_details"]
            # Even though multiple questions inside 'milking_schedule' match, the
            # dedup keeps at most one entry per distinct group (capped at 2).
            groups = [item["group"] for item in details]
            self.assertLessEqual(len(details), 2)
            self.assertEqual(len(groups), len(set(groups)), "Duplicate group in suggestions")
            self.assertLessEqual(groups.count("milking_schedule"), 1)

    def test_below_20_percent_returns_negative_answer(self) -> None:
        bot = FarmAssistant()
        for query in (
            "what is the capital of France",
            "asdfghjkl qwerty",
            "banana pizza rocket",
            "ما هي عاصمة الجزائر",
            "quel temps fait il demain a paris",
        ):
            with self.subTest(query=query):
                res = bot.ask(query)
                self.assertEqual(res["action"], "fallback", res)
                self.assertLess(res["confidence"], 0.20)
                self.assertTrue(res["data"].get("no_match"))

    def test_developer_card_multilingual_and_synonyms(self) -> None:
        bot = FarmAssistant()
        for query in (
            "who programmed this app",
            "who is the author of this software",
            "qui a programmé cette application",
            "من برمج هذا التطبيق",
        ):
            with self.subTest(query=query):
                res = bot.ask(query)
                self.assertEqual(res["action"], "get_app_developer", res)
                self.assertGreaterEqual(res["confidence"], 0.60)
                card = res["data"].get("card") or {}
                self.assertEqual(card.get("title"), "Imad SAADAOUI")
                self.assertTrue(card.get("fields"))

    def test_manual_catalog_guide_cards(self) -> None:
        bot = FarmAssistant()
        cases = [
            ("how does this app work", "manual_overview"),
            ("how does reproduction work", "manual_reproduction"),
            ("comment faire la ration optimale", "manual_ration_fodder"),
            ("كيف يعمل نظام التكاثر والتلقيح", "manual_reproduction"),
            ("كيف يعمل هذا التطبيق", "manual_overview"),
        ]
        for query, expected_topic in cases:
            with self.subTest(query=query):
                res = bot.ask(query)
                self.assertEqual(res["action"], "manual_guide", res)
                self.assertGreaterEqual(res["confidence"], 0.60)
                self.assertEqual(res["data"].get("topic_id"), expected_topic)
                card = res["data"].get("card") or {}
                self.assertTrue(card.get("title"))
                self.assertTrue(card.get("steps"))
                qas = res["data"].get("quick_actions") or []
                self.assertTrue(any(qa.get("kind") == "nav" for qa in qas))

    def test_cross_source_did_you_mean_deduplicates_groups(self) -> None:
        bot = FarmAssistant()
        # Single-word FR queries in the 25%–59% band must suggest <= 2
        # distinct groups, deduplicated across the intent + catalog sources.
        for query in ("lait", "ration"):
            with self.subTest(query=query):
                res = bot.ask(query, context={"lang": "fr"})
                self.assertEqual(res["action"], "did_you_mean", res)
                self.assertGreaterEqual(res["confidence"], 0.25)
                self.assertLess(res["confidence"], 0.60)
                details = res["data"]["suggestion_details"]
                self.assertGreaterEqual(len(details), 2)
                groups = [item["group"] for item in details]
                self.assertEqual(len(groups), len(set(groups)), "Duplicate group in suggestions")
                self.assertLessEqual(len(details), 2)


class AssistantHandlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="assistant-test-"))
        self.db = DB(self.folder / "herd.db")
        self.db.ensure_default_cow_groups()
        self.db.set_setting("language", "fr")
        self.group_name = str(self.db.rows("cow_groups", "name")[0]["name"])

        # Feed stock: two feeds available for the optimizer + a few at zero.
        for idx, units in ((0, 40), (1, 20), (2, 100), (3, 30), (4, 20), (7, 5)):
            self.db.con.execute("UPDATE fodder_feeds SET stock_units=? WHERE idx=?", (units, idx))
        self.db.con.commit()
        self.db.sync_fodder_feeds_to_ration()
        # Current applied ration, used by the "group needs" coverage report.
        feed_rows = self.db.rows("feeds", "id")[:3]
        for row, qty in zip(feed_rows, (12.0, 5.0, 2.0)):
            self.db.update("feeds", row["id"], {"qty": qty})

        self.db.insert("cows", {"number": "101", "last_calving": "2026-02-01"})
        self.db.insert("cows", {"number": "102", "last_calving": "2026-03-15", "iaf": "2026-05-01"})
        self.db.insert("cows", {"number": "103", "last_calving": "2025-11-01", "dry_date": "2026-05-20"})
        self.db.insert("heifers", {"number": "H1", "birth": "2025-04-01"})
        self.db.insert("heifers", {"number": "H2", "birth": "2025-01-15"})
        self.db.insert("calves", {"number": "C1", "sex": "F", "birth": "2026-04-01"})
        self.db.insert("calves", {"number": "C2", "sex": "M", "birth": "2026-03-01"})
        self.db.fodder_seed_from_herd()

        for offset in range(10):
            day = (TODAY - timedelta(days=offset)).isoformat()
            self.db.insert("milk", {"day": day, "lactating": 3, "delivered": 100,
                                    "calves_milk": 10, "self_milk": 5})
        for offset in range(5):
            day = (TODAY - timedelta(days=offset)).isoformat()
            self.db.insert("costs", {"date": day, "category": "feed", "amount": 1000})
            self.db.insert("transactions", {"day": day, "category": "feed", "amount": 500})
            self.db.insert("milk_center_payments", {"day": day, "liters": 100,
                                                    "price_per_liter": 60, "amount_paid": 6000})

        calf_id = self.db.con.execute("SELECT id FROM calves WHERE number='C1'").fetchone()[0]
        for offset, weight in ((60, 40), (30, 55), (0, 75)):
            day = (TODAY - timedelta(days=offset)).isoformat()
            self.db.insert("weights", {"animal_type": "calf", "animal_id": calf_id,
                                       "day": day, "weight": weight})

        for number, ai_day, check_day in (("A1", "2026-03-01", "2026-03-20"),
                                          ("A2", "2026-04-01", "2026-04-25")):
            self.db.insert("animals", {"number": number, "birth_date": "2022-01-01", "sex": "F"})
            animal_id = self.db.con.execute(
                "SELECT id FROM animals WHERE number=?", (number,)
            ).fetchone()[0]
            self.db.insert("repro_events", {"animal_id": animal_id, "event_type": "calving",
                                            "date": "2026-02-01"})
            self.db.insert("repro_events", {"animal_id": animal_id, "event_type": "ai",
                                            "date": ai_day})
            self.db.insert("repro_events", {"animal_id": animal_id, "event_type": "pregnancy_check",
                                            "date": check_day, "result": "positive"})

        self.bot = FarmAssistant()

    def tearDown(self) -> None:
        self.db.con.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def _ask(self, message: str, lang: str = "fr") -> dict:
        return self.bot.ask(message, context={"db": self.db, "today": TODAY, "lang": lang})

    def _call(self, func, entities=None, lang="en", message="") -> tuple[str, dict]:
        meta = {"templates": {}}  # templates come from the knowledge base below
        for intent in self.bot._knowledge["intents"]:
            if intent.get("action_id") == func.__name__:
                meta = intent
                break
        context = {"db": self.db, "today": TODAY, "lang": lang, "message": message}
        return func(entities or {}, meta, context)

    def test_best_feed_mix_english(self) -> None:
        result = self._ask(f"CALCULATE THE BEST FOOD MIX FOR THE GROUP {self.group_name}")
        self.assertEqual(result["action"], "calc_best_feed_mix")
        data = result["data"]
        # Le stock de test ne contient aucun fourrage « foin » : la règle de phase 1
        # (14–18 % foin) est non respectée → conflits structurés + mélange de base.
        self.assertEqual(data["status"], "infeasible")
        self.assertEqual(data["group_id"], 1)
        self.assertGreaterEqual(len(data["per_feed"]), 2)
        conflicts = data["phase_conflicts"]
        self.assertTrue(any(c["key"] == "hay_pct" for c in conflicts))
        for conflict in conflicts:
            self.assertIsNotNone(conflict["required"]["min"])
            self.assertTrue(conflict["reason"])
        proposal = data["phase_proposal"]
        self.assertEqual(proposal["hay_pct"], 0.0)
        self.assertIn("Phase rules not met", result["reply"])
        self.assertIn("print_doc", data)
        self.assertIn("chart", data)

    def test_best_feed_mix_french_and_arabic_labels(self) -> None:
        french, data_fr = self._call(
            actions.calc_best_feed_mix, {"group_id": self.group_name}, lang="fr",
            message=f"calcule la meilleure ration pour le groupe {self.group_name}",
        )
        self.assertEqual(data_fr["status"], "infeasible")
        self.assertIn("Règles de phase non respectées", french)
        self.assertIn("Impossible de calculer une ration optimale", french)

        arabic, data_ar = self._call(
            actions.calc_best_feed_mix, {"group_id": self.group_name}, lang="ar",
            message=f"احسب أفضل خلطة علفية للمجموعة {self.group_name}",
        )
        self.assertEqual(data_ar["status"], "infeasible")
        self.assertIn("لم تُحترم قواعد المرحلة", arabic)
        self.assertIn("تعذّر حساب خلطة مثلى", arabic)

    def test_unknown_group_is_reported(self) -> None:
        result = self._ask("calculate the best food mix for group G99")
        data = result["data"]
        self.assertEqual(data["status"], "group_not_found")
        self.assertIn("G99", result["reply"])
        self.assertIn("Haute production", result["reply"])

    def test_missing_code_does_not_fall_back_to_another_group(self) -> None:
        # A real group whose internal id is 4, plus a configured default group.
        self.db.con.execute(
            "INSERT INTO cow_groups(name,weight,milk_target,intake_min,intake_max) "
            "VALUES('G2',600,20,15,22)"
        )
        self.db.con.commit()
        group_id = self.db.con.execute(
            "SELECT id FROM cow_groups WHERE name='G2'"
        ).fetchone()[0]
        self.db.set_setting("ration_group", group_id)

        result = self._ask("أفضل خلطة علفية للمجموعة G4")
        self.assertEqual(result["action"], "calc_best_feed_mix")
        self.assertEqual(result["data"]["status"], "group_not_found")
        self.assertEqual(result["data"]["group_id"], "G4")
        self.assertIn("G4", result["reply"])
        self.assertNotIn("الخلطة المثلى", result["reply"])

    def test_missing_standalone_code_is_reported(self) -> None:
        result = self._ask("best mix for T1")
        self.assertEqual(result["data"]["status"], "group_not_found")
        self.assertEqual(result["data"]["group_id"], "T1")
        self.assertIn("T1", result["reply"])
        self.assertNotIn("Optimal feed mix", result["reply"])

    def test_existing_code_groups_are_resolved(self) -> None:
        self.db.con.execute(
            "INSERT INTO cow_groups(name,weight,milk_target,intake_min,intake_max) "
            "VALUES('T1',600,18,14,22)"
        )
        self.db.con.commit()

        for message, expected_name in (
            ("best mix for T1", "T1"),
            ("أفضل خلطة علفية للمجموعة T1", "T1"),
        ):
            with self.subTest(message=message):
                result = self._ask(message)
                self.assertEqual(result["action"], "calc_best_feed_mix")
                self.assertEqual(result["data"]["status"], "optimal")
                self.assertEqual(result["data"]["group"], expected_name)

    def test_suggestions_use_a_real_group_not_g1(self) -> None:
        api = FarmApi(self.db)
        suggestions = api.assistant_suggestions()["suggestions"]
        self.assertTrue(suggestions)
        self.assertTrue(all("G1" not in item for item in suggestions))
        self.assertTrue(any("Haute production" in item for item in suggestions))

        self.db.con.execute(
            "INSERT INTO cow_groups(name,weight,milk_target,intake_min,intake_max) "
            "VALUES('T1',600,18,14,22)"
        )
        self.db.con.commit()
        suggestions = api.assistant_suggestions()["suggestions"]
        self.assertTrue(any("T1" in item for item in suggestions))
        self.assertTrue(all("G1" not in item for item in suggestions))

    def test_suggestion_chips_classify_above_threshold(self) -> None:
        api = FarmApi(self.db)
        bot = FarmAssistant()
        # French and Arabic are the active NLU languages; English is dormant
        # (kept on disk, not compiled) so its chips are not asserted here.
        for lang in ("fr", "ar"):
            self.db.set_setting("language", lang)
            for text in api.assistant_suggestions()["suggestions"]:
                with self.subTest(lang=lang, text=text):
                    intent, confidence = bot.predict_intent(text)
                    self.assertGreaterEqual(
                        confidence, bot.confidence_threshold,
                        f"{text!r} -> {intent} ({confidence:.2f})",
                    )

    def test_group_needs(self) -> None:
        english, data = self._call(
            actions.calc_group_needs, {"group_id": self.group_name}, lang="en",
            message=f"calculate nutrient needs for group {self.group_name}",
        )
        self.assertEqual(data["status"], "ok")
        self.assertGreater(data["needs"]["ufl"], 0)
        self.assertGreater(sum(data["totals"].values()), 0)
        self.assertIn("Nutritional needs", english)
        self.assertIn("Current ration coverage", english)

        french, _ = self._call(
            actions.calc_group_needs, {"group_id": self.group_name}, lang="fr",
            message=f"calcule les besoins nutritionnels du groupe {self.group_name}",
        )
        self.assertIn("Besoins nutritionnels", french)

        arabic, _ = self._call(
            actions.calc_group_needs, {"group_id": self.group_name}, lang="ar",
            message=f"احسب الاحتياجات الغذائية للمجموعة {self.group_name}",
        )
        self.assertIn("الاحتياجات الغذائية", arabic)

    def test_group_needs_without_applied_ration(self) -> None:
        rows = self.db.rows("feeds", "id")
        original = {row["id"]: row.get("qty") for row in rows}
        try:
            for row in rows:
                self.db.update("feeds", row["id"], {"qty": 0})
            english, data = self._call(
                actions.calc_group_needs, {"group_id": self.group_name}, lang="en",
                message=f"calculate nutrient needs for group {self.group_name}",
            )
            self.assertEqual(data["status"], "ok")
            self.assertIn("No ration is currently applied", english)
            self.assertEqual(data["milk_limit"], 0.0)
        finally:
            for row_id, qty in original.items():
                self.db.update("feeds", row_id, {"qty": qty})

    def test_feed_stock_forecast(self) -> None:
        english, data = self._call(
            actions.calc_feed_stock, {"days": 30}, lang="en",
            message="calculate feed stock for the next 30 days",
        )
        self.assertIn(data["status"], ("ok", "all_ok"))
        self.assertEqual(data["horizon_days"], 30)
        self.assertIn("print_doc", data)
        self.assertIn("Feed stock forecast", english)

    def test_repro_kpis(self) -> None:
        english, data = self._call(
            actions.calc_repro_kpis, {}, lang="en",
            message="calculate the conception rate this year",
        )
        self.assertEqual(data["status"], "ok")
        self.assertGreater(data["calvings"], 0)
        self.assertGreater(data["overall_conception_rate"], 0)
        self.assertIn("Reproduction KPIs", english)
        self.assertIn("calving interval", english)

    def test_growth_performance(self) -> None:
        english, data = self._call(
            actions.calc_growth_performance, {}, lang="en",
            message="calculate average daily gain",
        )
        self.assertEqual(data["status"], "ok")
        self.assertTrue(data["series"])
        self.assertGreater(data["averages"][0]["gmq"], 0)
        self.assertIn("Growth performance", english)
        self.assertIn("print_doc", data)

    def test_cost_margin(self) -> None:
        english, data = self._call(
            actions.calc_cost_margin, {"days": 30}, lang="en",
            message="calculate the cost per litre of milk",
        )
        self.assertEqual(data["status"], "ok")
        self.assertGreater(data["kpis"]["total_cost"], 0)
        self.assertGreater(data["kpis"]["revenue"], 0)
        self.assertIn("Cost & margin", english)

    def test_herd_summary(self) -> None:
        english, data = self._call(
            actions.calc_herd_summary, {}, lang="en",
            message="how many cows heifers and calves do we have",
        )
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["cows"], 3)
        self.assertEqual(data["heifers"], 2)
        self.assertEqual(data["calves"], 2)
        self.assertIn("Herd summary", english)

    def test_milk_production(self) -> None:
        english, data = self._call(
            actions.calc_milk_production, {"days": 30}, lang="en",
            message="calculate total milk production this month",
        )
        self.assertEqual(data["status"], "ok")
        self.assertGreater(data["total"], 0)
        self.assertGreater(data["per_cow"], 0)
        self.assertIn("Milk production", english)
        self.assertEqual(data["chart"]["kind"], "line")

    def test_end_to_end_multilingual_queries(self) -> None:
        cases = [
            (f"CALCULATE THE BEST FOOD MIX FOR THE GROUP {self.group_name}", "calc_best_feed_mix", "Phase rules not met"),
            (f"calcule les besoins nutritionnels du groupe {self.group_name}", "calc_group_needs", "Besoins nutritionnels"),
            ("احسب مخزون الأعلاف للثلاثين يومًا القادمة", "calc_feed_stock", "توقع مخزون الأعلاف"),
            ("calculate the conception rate", "calc_repro_kpis", "Reproduction KPIs"),
            ("calcule le gain moyen quotidien", "calc_growth_performance", "Performances de croissance"),
            ("احسب تكلفة لتر الحليب", "calc_cost_margin", "التكاليف والهامش"),
            ("montre la composition du troupeau", "calc_herd_summary", "Résumé du troupeau"),
            ("calcule la production totale de lait ce mois", "calc_milk_production", "Production de lait"),
        ]
        for message, action_id, marker in cases:
            with self.subTest(message=message):
                result = self._ask(message)
                self.assertEqual(result["action"], action_id)
                self.assertIn(marker, result["reply"])

    def test_followup_context_memory_carries_cow_id(self) -> None:
        session = "test-session-followup"
        first = self.bot.ask(
            "montre la vache 101",
            context={"db": self.db, "today": TODAY, "lang": "fr", "session_id": session},
        )
        self.assertEqual(first["action"], "lookup_cow")
        self.assertEqual(first["data"]["entities"].get("cow_id"), "101")

        followup = self.bot.ask(
            "lait moyen de cette vache",
            context={"db": self.db, "today": TODAY, "lang": "fr", "session_id": session},
        )
        self.assertEqual(followup["action"], "calc_milk_average")
        self.assertEqual(followup["data"]["entities"].get("cow_id"), "101")

    def test_followup_uses_cached_health_report(self) -> None:
        session = "test-session-health-followup"
        for number in ("101", "102"):
            cid = self.db.con.execute(
                "SELECT id FROM cows WHERE number=?", (number,)
            ).fetchone()[0]
            self.db.add_health_event(
                "cow", cid, "disease", "2026-05-30",
                details="Mammites", withdrawal_until="2026-06-05",
            )

        first = self.bot.ask(
            "ماهي الابقار المريضة",
            context={"db": self.db, "today": TODAY, "lang": "ar", "session_id": session},
        )
        self.assertEqual(first["action"], "cow_health_report", first)
        self.assertEqual(
            {row["cow_id"] for row in first["data"]["sick_rows"]},
            {"101", "102"},
        )
        self.assertEqual(set(first["data"]["active_cows"]), {"101", "102"})
        self.assertTrue(first["data"]["tables"])
        initial_table = first["data"]["tables"][0]
        self.assertEqual(initial_table["columns"][0], "رقم البقرة")
        self.assertEqual({row[0] for row in initial_table["rows"]}, {"101", "102"})

        second = self.bot.ask(
            "ماهي ارقام البقرات",
            context={"db": self.db, "today": TODAY, "lang": "ar", "session_id": session},
        )
        self.assertEqual(second["action"], "followup_report", second)
        self.assertNotIn("هل تقصد", second["reply"])
        self.assertNotIn("ماهي", second["reply"])
        table = second["data"]["tables"][0]
        self.assertEqual({row[0] for row in table["rows"]}, {"101", "102"})

        for message in (
            "اسماء البقرات المريضة",
            "الحيوانات المعنية",
            "اعطيني تقرير الحالات الحرجة",
            "كم عددهم",
            "ما هو علاجها",
            "اعرضهم في جدول",
        ):
            extra = self.bot.ask(
                message,
                context={"db": self.db, "today": TODAY, "lang": "ar", "session_id": session},
            )
            self.assertEqual(extra["action"], "followup_report", extra)
            self.assertNotIn("هل تقصد", extra["reply"])
            if extra["data"]["tables"]:
                self.assertEqual(
                    {row[0] for row in extra["data"]["tables"][0]["rows"]},
                    {"101", "102"},
                )

        for message in ("donne-moi les numéros", "show them in a table", "how many are there"):
            extra = self.bot.ask(
                message,
                context={"db": self.db, "today": TODAY, "lang": "fr", "session_id": session},
            )
            self.assertEqual(extra["action"], "followup_report", extra)
            self.assertNotIn("هل تقصد", extra["reply"])

        other = self.bot.ask(
            "montre la composition du troupeau",
            context={"db": self.db, "today": TODAY, "lang": "fr", "session_id": session},
        )
        self.assertEqual(other["action"], "calc_herd_summary", other)

    def test_lookup_cow_preserves_alphanumeric_and_resolves_numeric(self) -> None:
        self.db.insert("cows", {"number": "V104", "last_calving": "2026-01-01"})
        meta = self.bot._intents_by_name["cow_lookup"]

        tagged = self.bot.extract_entities("affiche la vache V104")
        self.assertEqual(tagged.get("cow_id"), "V104")
        _, tagged_data = actions.lookup_cow(
            tagged, meta, {"db": self.db, "today": TODAY, "lang": "fr"}
        )
        self.assertTrue(tagged_data["found"])
        self.assertEqual(tagged_data["number"], "V104")

        numeric = self.bot.extract_entities("affiche la vache 104")
        self.assertEqual(numeric.get("cow_id"), "104")
        _, numeric_data = actions.lookup_cow(
            numeric, meta, {"db": self.db, "today": TODAY, "lang": "fr"}
        )
        self.assertTrue(numeric_data["found"])
        self.assertEqual(numeric_data["number"], "V104")

        suggested = self.bot.ask(
            "affiche la vache 104",
            context={"db": self.db, "today": TODAY, "lang": "fr"},
        )
        self.assertEqual(suggested["action"], "lookup_cow", suggested)
        self.assertTrue(suggested["data"]["found"])
        self.assertEqual(suggested["data"]["number"], "V104")

    def test_greeting_offers_farm_status(self) -> None:
        res = self._ask("كيف حالك", lang="ar")
        self.assertEqual(res["action"], "greeting", res)
        qa = res["data"].get("quick_actions") or []
        self.assertTrue(qa, res)
        self.assertEqual(qa[0].get("kind"), "ask")
        self.assertIn("المزرعة", qa[0].get("label", ""))
        farm_examples = ["عرض تقرير المزرعة", "ملخص الأبقار الحوامل والمرضى",
                         "تقرير حالة القطيع اليوم"]
        self.assertIn(qa[0]["target"], farm_examples)


class AssistantBundleRefitTests(unittest.TestCase):
    """JEVBIN01 bundle integrity, persisted auto-refit, and user-correction learning."""

    @classmethod
    def setUpClass(cls) -> None:
        from asstant.farm_bot import DEFAULT_BIN_PATH

        cls.bin_path = DEFAULT_BIN_PATH
        cls.bin_before = DEFAULT_BIN_PATH.read_bytes()

    def test_bundle_layout_and_tamper_detection(self) -> None:
        import json

        import numpy as np

        from asstant import binary_bundle

        data = self.bin_path.read_bytes()
        specs = binary_bundle.parse_bundle(data)
        # The release bundle carries the 5 required payloads plus the optional
        # encrypted dataset payload (assistant.bin embeds the compiled knowledge).
        self.assertTrue(set(binary_bundle.REQUIRED_PAYLOADS) <= set(specs))
        extras = set(specs) - set(binary_bundle.REQUIRED_PAYLOADS)
        self.assertTrue(extras <= set(binary_bundle.OPTIONAL_PAYLOADS), extras)
        for name, spec in specs.items():
            self.assertEqual(spec["offset"] % 64, 0, f"{name} must be 64-byte aligned")

        meta = json.loads(binary_bundle.extract_payload(data, specs, "router_meta.json"))
        emb = binary_bundle.mmap_array(self.bin_path, specs, "embeddings.npy", np.int8)
        scales = binary_bundle.mmap_array(self.bin_path, specs, "emb_scales.npy", np.float32)
        dim = int(meta["embedding_dim"])
        self.assertEqual(emb.size % dim, 0)
        self.assertEqual(emb.size // dim, scales.size)

        # A flipped payload byte breaks the SHA-256 and is rejected.
        tampered = bytearray(data)
        tampered[-1] ^= 0xFF
        with self.assertRaises(ValueError):
            binary_bundle.parse_bundle(bytes(tampered))
        # A broken magic is rejected as well.
        bad_magic = bytearray(data)
        bad_magic[0:1] = b"X"
        with self.assertRaises(ValueError):
            binary_bundle.parse_bundle(bytes(bad_magic))

    def test_persisted_auto_refit_on_knowledge_edit(self) -> None:
        import json

        with tempfile.TemporaryDirectory() as td:
            tmp_bin = Path(td) / "assistant.bin"
            shutil.copyfile(self.bin_path, tmp_bin)
            kb_path = Path(td) / "kb.json"
            kb_path.write_text(
                json.dumps(
                    {
                        "config": {
                            "confidence_threshold": 0.60,
                            "suggestion_min_threshold": 0.25,
                            "max_suggestions": 2,
                        },
                        "intents": [
                            {
                                "intent": "milking_hours",
                                "group": "milking_schedule",
                                "action_id": "static_answer",
                                "examples": [
                                    "when is the morning milking time at the farm",
                                    "what time is morning milking",
                                ],
                                "templates": {
                                    "ok": {"en": "Milking is at 05:30 and 17:30."}
                                },
                            },
                            {
                                "intent": "calving_care",
                                "group": "calving_care",
                                "action_id": "static_answer",
                                "examples": ["how to prepare a clean calving pen"],
                                "templates": {
                                    "ok": {"en": "Prepare clean straw bedding."}
                                },
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )

            bot = FarmAssistant(knowledge_path=kb_path, bin_path=tmp_bin, persist_refit=True)
            self.assertTrue(bot._jev_router is not None)
            # The drift refit must have persisted a fresh head into the temp bundle.
            from asstant import binary_bundle

            specs = binary_bundle.read_manifest(tmp_bin)
            meta = json.loads(binary_bundle.extract_payload(tmp_bin.read_bytes(), specs, "router_meta.json"))
            self.assertEqual(meta["corpus_sha256"], bot._corpus_fingerprint())
            self.assertIn("milking_hours", meta["classes"])

            # A second bot on the same temp bundle is in sync (no drift) and finds
            # the new intent without any further refit.
            bot2 = FarmAssistant(knowledge_path=kb_path, bin_path=tmp_bin)
            self.assertFalse(bot2._router_drifted(bot2._jev_router))
            intent, conf = bot2.predict_intent("what time is morning milking")
            self.assertEqual(intent, "milking_hours")
            self.assertGreaterEqual(conf, 0.40)

            # Release the memmap views so Windows can delete the temp files.
            self._release_router_handles(bot, bot2)

        # The repository bundle was never touched.
        self.assertEqual(self.bin_path.read_bytes(), self.bin_before)

    def test_record_correction_refits_in_memory_only(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp_bin = Path(td) / "assistant.bin"
            shutil.copyfile(self.bin_path, tmp_bin)
            bot = FarmAssistant(bin_path=tmp_bin)
            self.assertFalse(bot._persist_refit)  # non-default bundle -> in-memory learning only

            result = bot.record_correction("avarage mlk yeld for cow 104", "milk_average")
            self.assertEqual(result["intent"], "milk_average")
            self.assertGreaterEqual(result["probability"], 0.60)

            intent, conf = bot.predict_intent("avarage mlk yeld for cow 104")
            self.assertEqual(intent, "milk_average")
            self.assertGreaterEqual(conf, 0.60)

            # Neither the repo bundle nor the temp copy was rewritten.
            self.assertEqual(tmp_bin.read_bytes(), self.bin_before)
            self.assertEqual(self.bin_path.read_bytes(), self.bin_before)
            self._release_router_handles(bot)

    @staticmethod
    def _release_router_handles(*bots: FarmAssistant) -> None:
        """Drop the zero-copy memmap views so the bundle files can be deleted (Windows)."""
        for bot in bots:
            router = getattr(bot, "_jev_router", None)
            if router is not None:
                for attr in ("_q_emb", "_scales"):
                    if getattr(router, attr, None) is not None:
                        delattr(router, attr)
                        setattr(router, attr, None)
            bot._jev_router = None


class AssistantDatasetPayloadTests(unittest.TestCase):
    """Phase 5 — encrypted dataset payload, zero-JSON boot, disabled-English routing,
    calculate_profit timeframe math, and conditional multi-block reports."""

    @classmethod
    def setUpClass(cls) -> None:
        from asstant import binary_bundle, bundle_crypto, farm_bot

        cls.bin_path = farm_bot.DEFAULT_BIN_PATH
        cls.binary_bundle = binary_bundle
        cls.bundle_crypto = bundle_crypto

    def _blob_and_meta(self):
        data = self.bin_path.read_bytes()
        specs = self.binary_bundle.parse_bundle(data)
        blob = self.binary_bundle.extract_payload(
            data, specs, self.binary_bundle.DATASET_PAYLOAD
        )
        import json

        meta = json.loads(
            self.binary_bundle.extract_payload(data, specs, "router_meta.json")
        )
        return blob, meta

    def test_dataset_payload_decrypts_and_shares_corpus_hash(self) -> None:
        import hashlib

        blob, meta = self._blob_and_meta()
        # The payload is a Fernet (ADSV1) stream, not a raw JSON.
        self.assertTrue(self.bundle_crypto.is_encrypted(blob))
        doc = self.bundle_crypto.decrypt_dataset(blob)
        self.assertIsInstance(doc, dict)
        self.assertEqual(doc["format"], "assistant_dataset_v1")
        # French + Arabic are the active languages; English is dormant (kept
        # ready on disk, never compiled into the bundle).
        self.assertEqual(doc["active_languages"], ["french", "arabic"])
        self.assertEqual(doc["disabled_languages"], ["english"])
        # The router head was trained against this exact encrypted corpus:
        # meta's fingerprint is the first 16 hex chars of the blob's SHA-256.
        self.assertEqual(meta["corpus_sha256"], hashlib.sha256(blob).hexdigest()[:16])

    def test_tampered_dataset_payload_is_rejected(self) -> None:
        data = bytearray(self.bin_path.read_bytes())
        specs = self.binary_bundle.parse_bundle(bytes(data))
        spec = specs[self.binary_bundle.DATASET_PAYLOAD]
        data[spec["offset"] + 8] ^= 0x01  # flip a byte inside dataset.enc
        with self.assertRaises(ValueError):
            self.binary_bundle.parse_bundle(bytes(data))

    def test_zero_external_json_boot_from_bundle(self) -> None:
        import tempfile

        from asstant import FarmAssistant

        missing = Path(tempfile.mkdtemp(prefix="nojson-")) / "does_not_exist.json"
        bot = FarmAssistant(knowledge_path=missing, catalog_path=None)
        self.assertTrue(bot._dataset_mode)
        self.assertGreaterEqual(len(bot._intents_by_name), 23)
        self.assertGreaterEqual(len(bot._topics_by_id), 10)
        # FR/AR still classify from the bundle with no JSON on disk.
        self.assertEqual(bot.predict_intent("montre la composition du troupeau")[0], "herd_summary")
        self.assertEqual(bot.predict_intent("اعرض تركيبة القطيع")[0], "herd_summary")
        self.assertEqual(bot.predict_intent("calcule le profit de la ferme")[0], "calculate_profit")

    def test_english_is_dormant(self) -> None:
        blob, _meta = self._blob_and_meta()
        doc = self.bundle_crypto.decrypt_dataset(blob)
        # English is a dormant language: kept on disk for future activation
        # but excluded from the active corpus (no compiled examples).
        self.assertIn("english", doc["disabled_languages"])
        self.assertNotIn("english", doc["active_languages"])

    def test_calculate_profit_timeframe_math(self) -> None:
        folder = Path(tempfile.mkdtemp(prefix="profit-"))
        try:
            db = DB(folder / "herd.db")
            db.ensure_default_cow_groups()
            db.set_setting("language", "fr")
            # TODAY is 2026-06-01 (a Monday and the 1st of the month).
            db.insert("milk_center_payments", {"day": "2026-05-31", "liters": 80, "price_per_liter": 60, "amount_paid": 5000})
            db.insert("milk_center_payments", {"day": "2026-06-01", "liters": 100, "price_per_liter": 60, "amount_paid": 6000})
            db.insert("costs", {"date": "2026-05-31", "category": "feed", "amount": 3000})
            db.insert("costs", {"date": "2026-06-01", "category": "feed", "amount": 4000})

            bot = FarmAssistant()
            meta = bot._intents_by_name["calculate_profit"]
            ctx = {"db": db, "today": TODAY, "lang": "fr"}

            def run(tf):
                _, data = actions.calculate_profit({"timeframe": tf}, meta, ctx)
                return data

            today = run("today")
            self.assertEqual((today["start_date"], today["end_date"]), ("2026-06-01", "2026-06-01"))
            self.assertEqual(today["revenue"], 6000)
            self.assertEqual(today["total_cost"], 4000)
            self.assertEqual(today["profit"], 2000)
            self.assertAlmostEqual(today["margin_pct"], 33.3, delta=0.1)

            yesterday = run("yesterday")
            self.assertEqual((yesterday["start_date"], yesterday["end_date"]), ("2026-05-31", "2026-05-31"))
            self.assertEqual(yesterday["revenue"], 5000)
            self.assertEqual(yesterday["total_cost"], 3000)
            self.assertEqual(yesterday["profit"], 2000)
            self.assertAlmostEqual(yesterday["margin_pct"], 40.0, delta=0.1)

            # Monday + 1st-of-month: the week and month windows both open today.
            week = run("this_week")
            self.assertEqual(week["start_date"], "2026-06-01")
            month = run("this_month")
            self.assertEqual(month["start_date"], "2026-06-01")
            self.assertEqual(month["end_date"], "2026-06-01")
        finally:
            db.con.close()
            shutil.rmtree(folder, ignore_errors=True)

    def test_cow_health_report_conditional_blocks(self) -> None:
        from asstant import FarmAssistant

        folders: list[Path] = []

        def build_db(cows, sick_cow, campaign_due):
            folder = Path(tempfile.mkdtemp(prefix="health-"))
            folders.append(folder)
            db = DB(folder / "herd.db")
            db.ensure_default_cow_groups()
            db.set_setting("language", "fr")
            for i in range(cows):
                db.insert("cows", {"number": str(100 + i), "last_calving": "2026-01-01"})
            if sick_cow:
                cid = db.con.execute("SELECT id FROM cows WHERE number=?", (str(sick_cow),)).fetchone()[0]
                db.add_health_event("cow", cid, "disease", "2026-05-30", details="Mammites",
                                    withdrawal_until="2026-06-05")
            if campaign_due:
                db.add_health_campaign("Vaccination", "vaccination", "2026-06-04")
            return db

        bot = FarmAssistant()
        meta = bot._intents_by_name["cow_health_report"]
        report_md = bot._dataset["reports"]["fr"]["cow_health_report"]

        # 0 sick -> good, no sick rows, no vaccine alert.
        db0 = build_db(5, None, False)
        _, d0 = actions.cow_health_report({}, meta, {"db": db0, "today": TODAY, "lang": "fr", "report_md": report_md})
        self.assertEqual(d0["report_status"], "good")
        self.assertEqual(d0["sick_count"], 0)
        self.assertIn("satisfaisant", d0["report"])
        self.assertNotIn("- Vache", d0["report"])
        self.assertNotIn("Vaccination", d0["report"])

        # 1 sick of 10 (10%) -> warning, one sick row, no vaccine alert.
        db1 = build_db(10, 101, False)
        _, d1 = actions.cow_health_report({}, meta, {"db": db1, "today": TODAY, "lang": "fr", "report_md": report_md})
        self.assertEqual(d1["report_status"], "warning")
        self.assertEqual(d1["sick_count"], 1)
        self.assertIn("À surveiller", d1["report"])
        self.assertIn("- Vache 101", d1["report"])
        self.assertNotIn("Vaccination à planifier", d1["report"])

        # Vaccine due within the window -> alert block appended.
        db2 = build_db(10, 101, True)
        _, d2 = actions.cow_health_report({}, meta, {"db": db2, "today": TODAY, "lang": "fr", "report_md": report_md})
        self.assertEqual(d2["report_status"], "warning")
        self.assertIn("Vaccination à planifier", d2["report"])
        self.assertEqual(d2["vaccine_due"], 1)
        for dbx in (db0, db1, db2):
            dbx.con.close()
        for fld in folders:
            shutil.rmtree(fld, ignore_errors=True)

    def test_cow_health_report_critical_when_ratio_high(self) -> None:
        from asstant import FarmAssistant

        folder = Path(tempfile.mkdtemp(prefix="healthcrit-"))
        db = DB(folder / "herd.db")
        db.ensure_default_cow_groups()
        db.set_setting("language", "fr")
        for i in range(3):
            db.insert("cows", {"number": str(100 + i), "last_calving": "2026-01-01"})
        cid = db.con.execute("SELECT id FROM cows WHERE number='100'").fetchone()[0]
        db.add_health_event("cow", cid, "disease", "2026-05-30", details="Fièvre",
                             withdrawal_until="2026-06-05")
        bot = FarmAssistant()
        meta = bot._intents_by_name["cow_health_report"]
        report_md = bot._dataset["reports"]["fr"]["cow_health_report"]
        _, data = actions.cow_health_report({}, meta, {"db": db, "today": TODAY, "lang": "fr", "report_md": report_md})
        # 1 sick of 3 = 33% > 10% -> critical.
        self.assertEqual(data["report_status"], "critical")
        self.assertIn("critique", data["report"])
        db.con.close()
        shutil.rmtree(folder, ignore_errors=True)


class Phase2HeartbeatTests(unittest.TestCase):
    """Phase 2: Always-alive Heartbeat monitor, cooldown/worsening bypass, FR/AR, and UI interventions."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="hb-"))
        self.db = DB(self.folder / "herd.db")
        self.db.ensure_default_cow_groups()
        self.db.set_setting("language", "fr")
        self.api = FarmApi(self.db)

    def tearDown(self) -> None:
        self.api.heartbeat.stop()
        self.db.con.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_milk_drop_cooldown_and_worsening_bypass(self) -> None:
        from datetime import date, timedelta
        from asstant.heartbeat import HeartbeatMonitor

        today = date(2026, 6, 10)
        for offset in range(10, 3, -1):
            d = (today - timedelta(days=offset)).isoformat()
            self.api.save_herd_milk(d, 10, 200.0, 0, 0.0, 0.0)
        # Recent 3 days drop to 150 L (-25%)
        for offset in (2, 1, 0):
            d = (today - timedelta(days=offset)).isoformat()
            self.api.save_herd_milk(d, 10, 150.0, 0, 0.0, 0.0)

        mon = HeartbeatMonitor(self.db, today_fn=lambda: today)
        alerts_1 = mon.pulse(force=True)
        drop_alerts = [a for a in alerts_1 if a["rule_id"] == "hb_milk_drop_15"]
        self.assertEqual(len(drop_alerts), 1)
        self.assertEqual(drop_alerts[0]["severity"], "critical")
        self.assertTrue(drop_alerts[0]["ask_query"])

        # Same drop within 24h cooldown -> deduped
        alerts_2 = mon.pulse(force=True)
        self.assertFalse([a for a in alerts_2 if a["rule_id"] == "hb_milk_drop_15"])

        # Significant worsening (drop jumps from 25% to 50%) bypasses cooldown
        for offset in (2, 1, 0):
            d = (today - timedelta(days=offset)).isoformat()
            self.api.save_herd_milk(d, 10, 100.0, 0, 0.0, 0.0)
        alerts_3 = mon.pulse(force=True)
        self.assertTrue([a for a in alerts_3 if a["rule_id"] == "hb_milk_drop_15"])

    def test_scc_finance_open_days_and_arabic_localization(self) -> None:
        from datetime import date
        from asstant.heartbeat import HeartbeatMonitor

        today = date(2026, 6, 10)
        self.db.set_setting("language", "ar")
        cid = self.db.insert("cows", {"number": "204", "last_calving": "2026-01-15"})
        self.db.add_health_event("cow", cid, "somatic_cell_count", "2026-06-08", somatic_cell_count=320000)
        self.db.insert("transactions", {"day": "2026-06-05", "category": "feed", "description": "Aliments", "amount": 90000})
        self.db.insert("milk_center_payments", {"day": "2026-06-05", "liters": 800, "price_per_liter": 60, "amount_paid": 48000})

        mon = HeartbeatMonitor(self.db, today_fn=lambda: today)
        alerts = mon.pulse(force=True)
        rule_ids = {a["rule_id"] for a in alerts}
        self.assertIn("hb_scc_mastitis_warning", rule_ids)
        self.assertIn("hb_iofc_negative", rule_ids)
        self.assertIn("hb_feed_cost_share_60", rule_ids)
        self.assertIn("hb_open_days_100", rule_ids)

        scc_alert = next(a for a in alerts if a["rule_id"] == "hb_scc_mastitis_warning")
        self.assertEqual(scc_alert["lang"], "ar")
        self.assertEqual(scc_alert["cow_id"], cid)
        self.assertRegex(scc_alert["title"], r"[\u0600-\u06FF]")

    def test_api_heartbeat_and_interventions(self) -> None:
        res = self.api.evaluate_interventions("ration_edit", {"concentrate_milk_ratio": 0.65, "dry_vl14_missing": 1})
        ids = {x["id"] for x in res}
        self.assertIn("ration_sara_risk", ids)
        self.assertIn("ration_dry_vl14_check", ids)

        poll = self.api.heartbeat_poll(True)
        self.assertIn("recent", poll)
        al_list = self.api.alerts()
        self.assertIn("heartbeat_alerts", al_list)
        self.api.mark_heartbeat_read(None)
        self.assertEqual(self.db.unread_alert_history_count(), 0)


class Phase4DeveloperStudioTests(unittest.TestCase):
    """Phase 4: Developer Studio PIN guard, CRUD, sandbox, simulation, validation, encrypted rebuild."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="devstudio-"))
        self.db = DB(self.folder / "herd.db")
        self.db.ensure_default_cow_groups()
        self.db.set_setting("language", "fr")
        self.api = FarmApi(self.db)

    def tearDown(self) -> None:
        self.api.heartbeat.stop()
        self.db.con.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_pin_guard_and_unlock_lock(self) -> None:
        self.assertFalse(self.api.dev_status()["unlocked"])
        with self.assertRaises(ValueError):
            self.api.dev_studio_state()
        with self.assertRaises(ValueError):
            self.api.dev_unlock("9999", persist=False)
        status = self.api.dev_unlock("2026", persist=True)
        self.assertTrue(status["unlocked"])
        self.assertTrue(self.api.meta()["dev_unlocked"])
        state = self.api.dev_studio_state()
        self.assertGreaterEqual(len(state["knowledge_cards"]), 15)
        self.assertTrue(state["validation"]["valid"])
        locked = self.api.dev_lock()
        self.assertFalse(locked["unlocked"])

    def test_sandbox_query_suggest_and_simulator(self) -> None:
        self.api.dev_unlock("2026", persist=False)
        sug = self.api.dev_suggest_phrases("Cétose subclinique", "الكيتوزية", ["cétose", "الكيتوزية"], "knowledge_card")
        self.assertTrue(any("cétose" in x.lower() for x in sug["fr"]))
        self.assertTrue(any("الكيتوزية" in x for x in sug["ar"]))

        qres = self.api.dev_test_query("comment éviter l'acidose ruminale SARA", lang="fr")
        self.assertEqual(qres["response"]["action"], "science_advisory")
        self.assertTrue(qres["top_matches"])

        sim = self.api.dev_simulate_trigger(
            metrics={"milk_drop_pct_vs_7d": 22, "concentrate_milk_ratio": 0.65, "scc_max": 350000, "scc_value": 350000},
            lang="ar",
            trigger_point="ration_edit",
        )
        hb_ids = {a["rule_id"] for a in sim["heartbeat_alerts"]}
        self.assertIn("hb_milk_drop_15", hb_ids)
        self.assertIn("hb_sara_concentrate_high", hb_ids)
        self.assertIn("ration_sara_risk", {i["id"] for i in sim["interventions"]})
        self.assertTrue(sim["preview_report_markdown"])

    def test_crud_and_encrypted_build_reload_roundtrip(self) -> None:
        from asstant import farm_bot

        ds_dir = self.api._dataset_root()
        bin_path = farm_bot.DEFAULT_BIN_PATH
        backup_dir = Path(tempfile.mkdtemp(prefix="ds-bak-"))
        ds_snap = backup_dir / "dataset"
        bin_snap = backup_dir / "assistant.bin"
        shutil.copytree(ds_dir, ds_snap)
        shutil.copy2(bin_path, bin_snap)
        try:
            self.api.dev_unlock("2026", persist=False)
            save_card = self.api.dev_save_knowledge_entry({
                "entry_type": "knowledge_card",
                "card_id": "test_studio_ketosis",
                "category": "cattle_management",
                "topic_id": "test_studio_ketosis",
                "locales": {
                    "french": {
                        "title": "Test Studio Cétose",
                        "keywords": ["cétose test", "bilan énergétique"],
                        "scientific_principle": "Déficit énergétique en début de lactation.",
                        "practical_advice": "Surveiller l'état corporel et le TB/TP.",
                        "algeria_context": "Adapter la complémentation post-vêlage.",
                    },
                    "arabic": {
                        "title": "اختبار الكيتوزية",
                        "keywords": ["كيتوزية اختبار"],
                        "scientific_principle": "عجز الطاقة في بداية الحلب.",
                        "practical_advice": "مراقبة حالة الجسم ونسبة الدهن.",
                        "algeria_context": "تعديل المركز بعد الولادة.",
                    },
                },
            })
            self.assertTrue(save_card["saved"])
            self.assertTrue(save_card["validation"]["valid"])

            save_rule = self.api.dev_save_intervention_rule({
                "id": "test_temp_intv",
                "trigger_point": "milk_save",
                "mode": "inline_banner",
                "severity": "info",
                "condition": {"metric": "milk_drop_pct_vs_7d", "op": ">", "value": 90},
                "prompt_fr": "Test {val}%",
                "prompt_ar": "اختبار {val}%",
            })
            self.assertTrue(save_rule["saved"])

            build_res = self.api.dev_build_and_reload()
            self.assertTrue(build_res["ok"])
            self.assertFalse(build_res["plaintext_leak"])

            self.api.dev_delete_intervention_rule("test_temp_intv")
            self.api.dev_delete_knowledge_entry("knowledge_card", "test_studio_ketosis", "cattle_management")
        finally:
            shutil.rmtree(ds_dir, ignore_errors=True)
            shutil.copytree(ds_snap, ds_dir)
            # Windows refuses to overwrite a file backed by an open memory-mapped
            # section; release the router mappings before restoring the bundle.
            try:
                router = farm_bot.get_default_assistant()._jev_router
                if router is not None:
                    router._detach_mmaps()
            except Exception:
                pass
            shutil.copy2(bin_snap, bin_path)
            farm_bot.reload_knowledge()
            shutil.rmtree(backup_dir, ignore_errors=True)


class CompositionalAndMultiTurnTests(unittest.TestCase):
    """Compositional parser, live SQLite clinical queries, cross-turn memory, and guardrails."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="comp-asst-"))
        self.db = DB(self.folder / "herd.db")
        self.db.ensure_default_cow_groups()
        self.today = date(2026, 11, 26)
        self.bot = FarmAssistant()

        # Seed 15 cows (3 pregnant, 2 dry, 10 open/lactating)
        self.cow_ids: list[int] = []
        for idx in range(1, 16):
            num = f"{100 + idx}"
            fields: dict[str, object] = {
                "number": num,
                "race": "Montbeliarde" if idx % 2 else "Holstein",
                "lactation_no": 2,
                "last_calving": (self.today - timedelta(days=90)).isoformat(),
            }
            if idx <= 3:
                # iaf > 30 days ago counts as pregnant cow in L.cow_status
                fields["iaf"] = (self.today - timedelta(days=90)).isoformat()
            elif idx <= 5:
                fields["iaf"] = (self.today - timedelta(days=230)).isoformat()
                fields["dry_date"] = (self.today - timedelta(days=15)).isoformat()
            cid = self.db.insert("cows", fields)
            self.cow_ids.append(cid)
            # Milk entries for the last 7 days
            self.db.insert(
                "cow_milk",
                {
                    "cow_number": num,
                    "day": (self.today - timedelta(days=1)).isoformat(),
                    "liters": 18.0 + (idx % 4),
                    "somatic_cell_count": 120000,
                },
            )

        # Seed 2 events inside the 7-day printable report window (2026-11-20 .. 2026-11-26)
        self.db.insert(
            "events",
            {
                "animal_type": "cow",
                "animal_id": self.cow_ids[0],
                "event_type": "insemination",
                "event_date": "2026-11-24",
                "details": "IA Semence Montbeliarde",
            },
        )
        self.db.insert(
            "events",
            {
                "animal_type": "cow",
                "animal_id": self.cow_ids[1],
                "event_type": "hoof_trimming",
                "event_date": "2026-11-25",
                "details": "Parage preventif",
            },
        )
        # Seed one upcoming care task
        self.db.insert(
            "care_tasks",
            {
                "animal_type": "cow",
                "animal_id": self.cow_ids[0],
                "title": "Rappel vaccin FMD",
                "due_date": (self.today + timedelta(days=2)).isoformat(),
                "completed": 0,
                "details": "Vaccination rappel",
            },
        )

    def tearDown(self) -> None:
        self.db.con.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def _ask(self, msg: str, lang: str = "ar", session_id: str = "transcript-1") -> dict:
        return self.bot.ask(
            msg,
            context={"db": self.db, "today": self.today, "lang": lang, "session_id": session_id},
        )

    def test_exact_arabic_transcript_healthy_and_multiturn_linking(self) -> None:
        session = "ar-transcript"

        # 1. Greeting
        g = self._ask("اهلا", lang="ar", session_id=session)
        self.assertEqual(g["action"], "greeting", g)

        # 2 & 3. Existence queries on 0-sick herd must NOT fallback
        for q in ("هل يوجد بقر مريض اليوم؟", "هل يوجد بقر مريض"):
            res = self._ask(q, lang="ar", session_id=session)
            self.assertEqual(res["action"], "cow_health_report", res)
            self.assertEqual(res["data"].get("sick_count"), 0, res)
            self.assertIn("لا", res["reply"])
            self.assertGreaterEqual(res["confidence"], 0.90)

        # 4. Count query on sick cows must NOT misroute to calc_cost_margin
        cnt = self._ask("كم بقرة مريضة اليوم", lang="ar", session_id=session)
        self.assertEqual(cnt["action"], "cow_health_report", cnt)
        self.assertEqual(cnt["data"].get("sick_count"), 0, cnt)

        # 5. Printable report ("تقرير البقر") records 15 cows, 2 events, start_date..end_date
        rep = self._ask("تقرير البقر", lang="ar", session_id=session)
        self.assertEqual(rep["action"], "generate_printable_report", rep)
        self.assertEqual(rep["data"].get("events_count"), 2, rep)
        self.assertEqual(rep["data"].get("cows"), 15, rep)

        # 6. Cross-turn link: "ماهي الاحداث ؟" resolves the 2 events from the prior report window
        ev = self._ask("ماهي الاحداث ؟", lang="ar", session_id=session)
        self.assertEqual(ev["action"], "list_events", ev)
        self.assertEqual(ev["data"].get("events_count"), 2, ev)
        self.assertTrue(ev["data"].get("tables"), ev)
        ev_rows = ev["data"]["tables"][0]["rows"]
        self.assertEqual(len(ev_rows), 2)
        tags_text = " ".join(str(r) for r in ev_rows)
        self.assertIn("101", tags_text)
        self.assertIn("102", tags_text)

        # 7. Cross-turn link + table: "جدول ل 15 بقرة" renders 15-row cow table (NOT calc_feed_cost)
        tbl = self._ask("جدول ل 15 بقرة", lang="ar", session_id=session)
        self.assertEqual(tbl["action"], "list_herd_table", tbl)
        self.assertNotEqual(tbl["action"], "calc_feed_cost")
        self.assertEqual(tbl["data"].get("cows_count"), 15, tbl)
        self.assertTrue(tbl["data"].get("tables"), tbl)
        self.assertEqual(len(tbl["data"]["tables"][0]["rows"]), 15)
        self.assertIsNotNone(tbl["data"].get("print_doc"))

    def test_clinical_sick_cows_without_active_withdrawal(self) -> None:
        # Cow 103 has mastitis event with NO active withdrawal window
        self.db.add_health_event(
            "cow",
            self.cow_ids[2],
            "mastitis",
            (self.today - timedelta(days=2)).isoformat(),
            details="Mastite subclinique quartier arriere",
            withdrawal_until=None,
        )
        session = "sick-clinical"
        res = self._ask("هل يوجد بقر مريض اليوم؟", lang="ar", session_id=session)
        self.assertEqual(res["action"], "cow_health_report", res)
        self.assertEqual(res["data"].get("sick_count"), 1, res)
        self.assertIn("نعم", res["reply"])
        self.assertTrue(res["data"].get("tables"), res)
        self.assertIn("103", str(res["data"]["tables"][0]["rows"]))

        # Count follow-up agrees
        cnt = self._ask("how many sick cows?", lang="en", session_id="en-sick")
        self.assertEqual(cnt["action"], "cow_health_report", cnt)
        self.assertEqual(cnt["data"].get("sick_count"), 1)

    def test_multilingual_existence_count_and_tables(self) -> None:
        cases = [
            ("do we have sick cows today?", "en", "cow_health_report"),
            ("do we have upcoming vaccinations?", "en", "cow_health_report"),
            ("how many pregnant cows do we have?", "en", "list_herd_table"),
            ("table for 15 cows", "en", "list_herd_table"),
            ("what are the events?", "en", "list_events"),
            ("y a-t-il des vaches malades aujourd'hui ?", "fr", "cow_health_report"),
            ("combien de vaches gestantes ?", "fr", "list_herd_table"),
            ("tableau de 15 vaches", "fr", "list_herd_table"),
            ("quels sont les événements ?", "fr", "list_events"),
            ("كم بقرة حامل؟", "ar", "list_herd_table"),
            ("هل يوجد تطعيمات قريبة؟", "ar", "cow_health_report"),
        ]
        for idx, (query, lang, expected_action) in enumerate(cases):
            with self.subTest(query=query):
                res = self._ask(query, lang=lang, session_id=f"ml-{idx}")
                self.assertEqual(res["action"], expected_action, res)

    def test_semantic_guardrails_and_custom_training_arabic_precedence(self) -> None:
        # Guardrail checks
        for q, bad_intent in (
            ("كم بقرة مريضة اليوم", "cost_margin"),
            ("جدول ل 15 بقرة", "feed_cost"),
            ("ماهي الاحداث", "cost_margin"),
        ):
            intent, _ = self.bot.predict_intent(q)
            self.assertNotEqual(intent, bad_intent)

        # Custom Arabic Developer Studio rule stays strictly in Arabic and wins on trigger match
        self.db.save_assistant_training(
            {
                "lang": "ar",
                "entry_type": "fact",
                "title": "قاعدة الحلب الصباحي",
                "triggers": ["متى يبدأ الحلب الصباحي"],
                "content": "يبدأ الحلب الصباحي في المزرعة على الساعة 05:30.",
            }
        )
        res = self._ask("متى يبدأ الحلب الصباحي", lang="ar", session_id="dev-ar")
        self.assertEqual(res["action"], "custom_training_fact", res)
        self.assertEqual(res["data"].get("lang"), "ar")
        self.assertIn("05:30", res["reply"])


    def test_contextual_memory_buffer_supplied_arabic_transcript(self) -> None:
        # One clinical case so the singular follow-ups have a concrete target.
        self.db.add_health_event(
            "cow",
            self.cow_ids[2],
            "mastitis",
            (self.today - timedelta(days=2)).isoformat(),
            details="Mastite subclinique",
            withdrawal_until=None,
        )
        session = "memory-ar-transcript"

        greeting = self._ask("اهلا", lang="ar", session_id=session)
        self.assertEqual(greeting["action"], "greeting", greeting)

        total = self._ask("كم بقرة في المزرعة", lang="ar", session_id=session)
        self.assertEqual(total["action"], "calc_herd_summary", total)
        self.assertEqual(total["data"].get("cows"), 15, total)

        sick = self._ask("كم بقرة مريضة اليوم", lang="ar", session_id=session)
        self.assertEqual(sick["action"], "cow_health_report", sick)
        self.assertEqual(sick["data"].get("sick_count"), 1, sick)

        number = self._ask("ما رقمها", lang="ar", session_id=session)
        self.assertEqual(number["action"], "followup_report", number)
        self.assertIn("103", number["reply"], number)

        self.assertEqual(self._ask("نعم", lang="ar", session_id=session)["action"], "affirmative")
        self.assertEqual(self._ask("لا", lang="ar", session_id=session)["action"], "negative")

        report = self._ask("ما هو تقرير آخر واحدة", lang="ar", session_id=session)
        self.assertEqual(report["action"], "lookup_cow", report)
        self.assertEqual(report["data"].get("number"), "103", report)

        table = self._ask("اعرضها في جدول", lang="ar", session_id=session)
        self.assertEqual(table["action"], "followup_report", table)
        self.assertIn("103", str(table["data"].get("tables")), table)

    def test_contextual_memory_buffer_multilingual_followups(self) -> None:
        self.db.add_health_event(
            "cow",
            self.cow_ids[2],
            "mastitis",
            (self.today - timedelta(days=2)).isoformat(),
            details="Mastite subclinique",
            withdrawal_until=None,
        )

        en = "memory-en"
        self.assertEqual(
            self._ask("do we have sick cows today?", lang="en", session_id=en)["action"],
            "cow_health_report",
        )
        en_number = self._ask("what is its number?", lang="en", session_id=en)
        self.assertEqual(en_number["action"], "followup_report", en_number)
        self.assertIn("103", en_number["reply"], en_number)
        self.assertEqual(self._ask("yes", lang="en", session_id=en)["action"], "affirmative")
        self.assertEqual(self._ask("no", lang="en", session_id=en)["action"], "negative")
        en_report = self._ask("show me the last one's report", lang="en", session_id=en)
        self.assertEqual(en_report["action"], "lookup_cow", en_report)
        self.assertEqual(en_report["data"].get("number"), "103", en_report)

        fr = "memory-fr"
        self.assertEqual(
            self._ask("y a-t-il des vaches malades aujourd'hui ?", lang="fr", session_id=fr)["action"],
            "cow_health_report",
        )
        fr_number = self._ask("quel est son numéro ?", lang="fr", session_id=fr)
        self.assertEqual(fr_number["action"], "followup_report", fr_number)
        self.assertIn("103", fr_number["reply"], fr_number)
        fr_report = self._ask("montre le rapport de la dernière", lang="fr", session_id=fr)
        self.assertEqual(fr_report["action"], "lookup_cow", fr_report)
        self.assertEqual(fr_report["data"].get("number"), "103", fr_report)

        fr_total = self._ask("combien de vaches au total ?", lang="fr", session_id="memory-fr-total")
        self.assertEqual(fr_total["action"], "calc_herd_summary", fr_total)
        en_total = self._ask("how many cows are in the farm?", lang="en", session_id="memory-en-total")
        self.assertEqual(en_total["action"], "calc_herd_summary", en_total)

    def test_followup_count_sick_from_herd_table(self) -> None:
        self.db.add_health_event(
            "cow",
            self.cow_ids[2],
            "mastitis",
            (self.today - timedelta(days=2)).isoformat(),
            details="Mastite subclinique",
            withdrawal_until=None,
        )
        session = "memory-count-sick"
        table = self._ask("جدول الأبقار", lang="ar", session_id=session)
        self.assertEqual(table["action"], "list_herd_table", table)
        followup = self._ask("كم منهم مريض", lang="ar", session_id=session)
        self.assertEqual(followup["action"], "followup_report", followup)
        self.assertIn("1", followup["reply"], followup)
        self.assertNotIn("هل تقصد", followup["reply"], followup)

    def test_memory_window_keeps_only_last_five_turns(self) -> None:
        session = "memory-window"
        for idx in range(7):
            self.bot._remember_turn(
                session,
                f"question-{idx}",
                {"reply": f"answer-{idx}", "action": "greeting", "data": {}},
            )
        mem = self.bot._session_memory[session]
        self.assertLessEqual(len(mem["turns"]), 10)
        user_texts = [t["text"] for t in mem["turns"] if t.get("role") == "user"]
        self.assertNotIn("question-0", user_texts)
        self.assertIn("question-6", user_texts)


class ConversationalMemoryAndQueryEngineTests(unittest.TestCase):
    """Multi-turn session memory, slot extraction, universal DB query engine, and guards."""

    def setUp(self) -> None:
        self.folder = Path(tempfile.mkdtemp(prefix="conv-asst-"))
        self.db = DB(self.folder / "herd.db")
        self.db.ensure_default_cow_groups()
        self.today = date(2026, 6, 15)
        self.bot = FarmAssistant()

        # Seed 6 cows with individual cow_milk records + herd milk records across this & last month
        self.cow_ids: dict[str, int] = {}
        for idx, num in enumerate(("101", "102", "103", "104", "105", "106"), start=1):
            cid = self.db.insert(
                "cows",
                {
                    "number": num,
                    "race": "Holstein" if idx % 2 else "Montbeliarde",
                    "lactation_no": 2,
                    "last_calving": "2026-02-01",
                    "iaf": "2026-04-15" if idx <= 2 else None,
                },
            )
            self.cow_ids[num] = cid
            for offset in range(14):
                d = (self.today - timedelta(days=offset)).isoformat()
                self.db.insert(
                    "cow_milk",
                    {"cow_number": num, "day": d, "liters": 12.0 + idx * 3.5},
                )

        # Herd milk across current month and previous month
        for offset in range(15):
            d = (self.today - timedelta(days=offset)).isoformat()
            self.db.insert(
                "milk",
                {"day": d, "lactating": 6, "delivered": 140.0 + offset, "calves_milk": 10.0, "self_milk": 5.0},
            )
        for day_num in range(1, 16):
            d = f"2026-05-{day_num:02d}"
            self.db.insert(
                "milk",
                {"day": d, "lactating": 6, "delivered": 115.0, "calves_milk": 10.0, "self_milk": 5.0},
            )

        # Sick cow event
        self.db.add_health_event(
            "cow",
            self.cow_ids["102"],
            "mastitis",
            (self.today - timedelta(days=1)).isoformat(),
            details="Mammites aigues",
            withdrawal_until=(self.today + timedelta(days=3)).isoformat(),
        )

        # Fodder stock & daily rations (remaining days calculation)
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=50, kg_per_unit=10 WHERE idx=0")
        self.db.con.execute("UPDATE fodder_feeds SET stock_units=200, kg_per_unit=10 WHERE idx=1")
        self.db.con.execute(
            "INSERT OR REPLACE INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day) VALUES(0, 0, 5.0)"
        )
        self.db.con.execute(
            "INSERT OR REPLACE INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day) VALUES(0, 1, 4.0)"
        )
        self.db.con.commit()

        # Finance: revenue & costs this month vs last month
        self.db.insert(
            "milk_center_payments",
            {"day": "2026-06-10", "liters": 1500, "price_per_liter": 60, "amount_paid": 90000},
        )
        self.db.insert(
            "milk_center_payments",
            {"day": "2026-05-15", "liters": 1300, "price_per_liter": 60, "amount_paid": 78000},
        )
        self.db.insert("costs", {"date": "2026-06-12", "category": "feed", "amount": 35000, "notes": "Concentré"})
        self.db.insert("transactions", {"day": "2026-06-13", "category": "vet", "amount": 5000, "description": "Soins"})
        self.db.insert("costs", {"date": "2026-05-20", "category": "feed", "amount": 30000, "notes": "Mai"})

    def tearDown(self) -> None:
        self.db.con.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def _ask(self, msg: str, lang: str = "ar", session_id: str = "conv-1") -> dict:
        return self.bot.ask(
            msg,
            context={"db": self.db, "today": self.today, "lang": lang, "session_id": session_id},
        )

    def test_multiturn_milk_trend_compare_period_detail_and_cow_switch(self) -> None:
        session = "mt-milk-flow"

        # Turn 1: initial milk status today
        r1 = self._ask("كيف حال الحليب اليوم؟", lang="ar", session_id=session)
        self.assertTrue(r1["action"].startswith("query_milk"), r1)
        self.assertTrue(r1["data"].get("card"), r1)
        self.assertEqual(self.bot._session_entities[session].get("last_domain"), "milk")

        # Turn 2: follow-up chart without repeating "milk"
        r2 = self._ask("اعطيني المخطط", lang="ar", session_id=session)
        self.assertEqual(r2["action"], "query_milk_trend", r2)
        self.assertIsNotNone(r2["data"].get("chart"), r2)
        self.assertEqual(r2["data"]["chart"]["kind"], "line")
        self.assertGreaterEqual(len(r2["data"]["chart"]["points"]), 2)
        self.assertTrue(r2["data"].get("quick_actions"))

        # Turn 3: follow-up comparison vs last month
        r3 = self._ask("قارن مع الشهر الماضي", lang="ar", session_id=session)
        self.assertEqual(r3["action"], "query_milk_compare", r3)
        self.assertIsNotNone(r3["data"].get("chart"))
        self.assertTrue(r3["data"].get("tables"))

        # Turn 4: follow-up period switch ("و هذا الشهر؟")
        r4 = self._ask("و هذا الشهر؟", lang="ar", session_id=session)
        self.assertTrue(r4["action"].startswith("query_milk"), r4)
        self.assertEqual(r4["data"].get("period"), "this_month")

        # Turn 5: follow-up details ("اعطيني التفاصيل")
        r5 = self._ask("اعطيني التفاصيل", lang="ar", session_id=session)
        self.assertEqual(r5["action"], "query_milk_detail", r5)
        self.assertTrue(r5["data"].get("tables"), r5)

        # Turn 6: cross-language entity follow-up ("et pour la vache 101 ?")
        r6 = self._ask("et pour la vache 101 ?", lang="fr", session_id=session)
        self.assertTrue(r6["action"].startswith("query_milk"), r6)
        self.assertEqual(r6["data"].get("cow_number"), "101", r6)
        self.assertEqual(self.bot._session_entities[session].get("last_cow_number"), "101")
        self.assertIsNotNone(r6["data"].get("chart"))

    def test_cross_domain_dynamic_queries_ar_fr_en(self) -> None:
        # Top / Bottom milk cows
        top_ar = self._ask("أعلى 3 أبقار إنتاجًا للحليب", lang="ar", session_id="top-ar")
        self.assertEqual(top_ar["action"], "query_milk_top", top_ar)
        self.assertEqual(top_ar["data"]["tables"][0]["rows"][0][1], "106")
        self.assertIsNotNone(top_ar["data"].get("chart"))

        top_en = self._ask("top 3 milk cows", lang="en", session_id="top-en")
        self.assertEqual(top_en["action"], "query_milk_top", top_en)
        self.assertEqual(top_en["data"]["tables"][0]["rows"][0][1], "106")

        bot_fr = self._ask("quelles vaches produisent le moins de lait ?", lang="fr", session_id="bot-fr")
        self.assertEqual(bot_fr["action"], "query_milk_bottom", bot_fr)
        self.assertEqual(bot_fr["data"]["tables"][0]["rows"][0][1], "101")

        # Sick cows list across AR / FR / EN
        for q, lg in (
            ("قائمة الأبقار المريضة", "ar"),
            ("liste des vaches malades", "fr"),
            ("list sick cows", "en"),
        ):
            res = self._ask(q, lang=lg, session_id=f"sick-{lg}")
            self.assertIn(res["action"], ("cow_health_report", "query_health_list"), res)
            self.assertTrue(res["data"].get("tables"), res)
            self.assertIn("102", str(res["data"]["tables"][0]["rows"]))

        # Fodder remaining days across AR / FR / EN
        for q, lg in (
            ("كم يوم يكفي مخزون العلف؟", "ar"),
            ("combien de jours reste-t-il pour le stock de fourrage ?", "fr"),
            ("how many days left for fodder stock?", "en"),
        ):
            res = self._ask(q, lang=lg, session_id=f"fod-{lg}")
            self.assertIn(res["action"], ("query_fodder_summary", "query_fodder_count"), res)
            self.assertTrue(res["data"].get("card"), res)
            self.assertTrue(res["data"].get("tables"), res)
            self.assertIsNotNone(res["data"].get("chart"), res)

        # Monthly profit & costs across AR / FR / EN
        for q, lg in (
            ("ما هي أرباح وتكاليف هذا الشهر؟", "ar"),
            ("bénéfice et coûts ce mois", "fr"),
            ("what is the monthly profit and costs?", "en"),
        ):
            res = self._ask(q, lang=lg, session_id=f"fin-{lg}")
            self.assertEqual(res["action"], "query_finance_summary", res)
            self.assertTrue(res["data"].get("card"), res)
            self.assertIn("90 000", str(res["data"]["card"]["fields"]), res)
            self.assertIn("40 000", str(res["data"]["card"]["fields"]), res)

    def test_ambiguous_first_turn_and_did_you_mean_lexical_guard(self) -> None:
        for q, lg in (
            ("اعطيني المخطط", "ar"),
            ("اعطيني التفاصيل", "ar"),
            ("قارن مع الشهر الماضي", "ar"),
            ("details", "en"),
            ("compare", "en"),
        ):
            res = self._ask(q, lang=lg, session_id=f"ambig-{q}")
            self.assertEqual(res["action"], "clarification", res)
            self.assertTrue(res["data"].get("quick_actions"), res)
            self.assertNotIn("SARA", res["reply"])
            self.assertNotIn("الحماض", res["reply"])

        # Lexical overlap guard prevents unrelated suggestions when bot.ask runs on unrelated queries
        unrelated = self.bot.ask("comment cuisiner une pizza au fromage", context={"lang": "fr"})
        self.assertEqual(unrelated["action"], "fallback", unrelated)
        self.assertFalse(unrelated["data"].get("suggestions"), unrelated)

    def test_assistant_bundle_under_50mb_budget(self) -> None:
        from asstant.farm_bot import DEFAULT_BIN_PATH

        size_mb = DEFAULT_BIN_PATH.stat().st_size / (1024 * 1024)
        self.assertLessEqual(size_mb, 50.0, f"assistant.bin is {size_mb:.2f} MB (> 50 MB)")

    def test_negative_zero_result_for_missing_categories_and_species(self) -> None:
        # Herd has cows/heifers/calves and 0 bulls / 0 sheep -> must give direct negative answers without dumping herd totals
        for q, lg, neg_markers in (
            ("كم ثورا عندي", "ar", ("لا يوجد", "0 ثور", "صفر")),
            ("هل يوجد ثيران في المزرعة", "ar", ("لا،", "لا يوجد")),
            ("combien de taureaux avons-nous", "fr", ("aucun", "0 taureau", "non,")),
            ("how many bulls do we have", "en", ("no bull", "0 bull", "there are no")),
            ("كم غنمة في المزرعة", "ar", ("لا يوجد", "لا توجد", "0 ")),
        ):
            res = self._ask(q, lang=lg, session_id=f"neg-{lg}-{q}")
            self.assertEqual(res["action"], "query_herd_count", res)
            self.assertTrue(any(m in res["reply"].lower() for m in neg_markers), res)
            self.assertNotIn("15", res["reply"], res)

        # Positive single-category count/existence ("هل يوجد عجلات في المزرعة")
        heifers_res = self._ask("هل يوجد عجلات في المزرعة", lang="ar", session_id="pos-heifers")
        self.assertEqual(heifers_res["action"], "query_herd_count", heifers_res)

    def test_short_entity_preservation_and_lexical_dym_rescue(self) -> None:
        # "علف" and "stck dalimentation" stay in Band 2 did_you_mean with valid suggestions
        for q, lg in (("علف", "ar"), ("stck dalimentation", "fr")):
            res = self.bot.ask(q, context={"lang": lg, "session_id": f"dym-{lg}"})
            self.assertEqual(res["action"], "did_you_mean", res)
            self.assertGreaterEqual(res["confidence"], 0.25)
            self.assertLess(res["confidence"], 0.60)
            self.assertTrue(res["data"].get("suggestions"), res)

        # "prod laitiere 104" preserves cow 104 across query engine or DYM targets
        r104 = self._ask("prod laitiere 104", lang="fr", session_id="cow104-short")
        self.assertNotEqual(r104["action"], "fallback", r104)
        self.assertEqual(r104["data"].get("entities", {}).get("cow_id"), "104", r104)

    def test_domain_switch_and_metric_followups_with_ood_exemplar_gate(self) -> None:
        # 1. "vache 104" executes lookup_cow directly and feeds "et la moyenne ?"
        s1 = "step2-cow104"
        t1 = self._ask("vache 104", lang="fr", session_id=s1)
        self.assertEqual(t1["action"], "lookup_cow", t1)
        self.assertIn("104", t1["reply"])
        t2 = self._ask("et la moyenne ?", lang="fr", session_id=s1)
        self.assertEqual(t2["action"], "query_milk_detail", t2)
        self.assertIn("104", t2["reply"])

        # 2. Milk -> chart -> growth domain switch
        s2 = "step2-growth"
        self._ask("كيف حال الحليب اليوم؟", lang="ar", session_id=s2)
        g_res = self._ask("و النمو؟", lang="ar", session_id=s2)
        self.assertEqual(g_res["action"], "query_herd_summary", g_res)

        # 3. Milk -> finance domain switch (EN)
        s3 = "step2-en-cost"
        self._ask("calculate total milk production this month", lang="en", session_id=s3)
        c_res = self._ask("and the cost?", lang="en", session_id=s3)
        self.assertIn(c_res["action"], ("query_finance_summary", "calc_cost_margin", "calc_feed_cost"), c_res)

        # 4. ood_exemplar_threshold wired & OOD blocked cleanly
        if self.bot._jev_router is not None:
            self.assertGreater(self.bot._jev_router.ood_exemplar_threshold, 0.0)
        ood = self.bot.ask("ما هي عاصمة الجزائر", context={"lang": "ar"})
        self.assertEqual(ood["action"], "fallback", ood)
        self.assertLess(ood["confidence"], 0.20)


if __name__ == "__main__":
    unittest.main()


