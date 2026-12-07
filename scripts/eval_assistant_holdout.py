#!/usr/bin/env python3
"""Read-only holdout evaluation for the offline Farm Assistant pipeline.

Unlike ``eval_assistant_baseline.py`` (which includes exact training phrases),
every query here is a *paraphrase the model has not memorised*.  It measures
true generalisation across Arabic / French / English, short fragments,
zero-result reasoning, follow-ups and OOD rejection.

Does NOT modify assistant.bin or dataset files.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

from asstant import FarmAssistant  # noqa: E402
from eval_assistant_baseline import TODAY, seed_26_head_db  # noqa: E402


@dataclass
class HoldoutCase:
    category: str
    query: str
    lang: str
    expected_desc: str
    session_id: str = "stateless"
    check_fn: Any = None


def _is_fallback(r: dict[str, Any]) -> bool:
    return str(r.get("action") or "") == "fallback"


def _neg_bulls(r: dict[str, Any]) -> bool:
    reply = str(r.get("reply") or "")
    return (
        r.get("action") not in {"fallback", "science_advisory", "evaluate_farm_operations"}
        and any(k in reply for k in ("لا يوجد", "لا توجد", "0 ثور", "صفر"))
        and "15" not in reply
    )


def _neg_bulls_fr(r: dict[str, Any]) -> bool:
    reply = str(r.get("reply") or "").lower()
    return (
        r.get("action") not in {"fallback", "science_advisory", "evaluate_farm_operations"}
        and any(k in reply for k in ("aucun", "0 taureau", "non,"))
        and "15" not in reply
    )


def _neg_bulls_en(r: dict[str, Any]) -> bool:
    reply = str(r.get("reply") or "").lower()
    return (
        r.get("action") not in {"fallback", "science_advisory", "evaluate_farm_operations"}
        and any(k in reply for k in ("no bull", "0 bull", "none", "there are no"))
        and "15" not in reply
    )


def _neg_sheep(r: dict[str, Any]) -> bool:
    reply = str(r.get("reply") or "")
    return (
        r.get("action") not in {"fallback", "science_advisory", "evaluate_farm_operations"}
        and any(k in reply for k in ("لا يوجد", "لا توجد", "0 "))
        and "15" not in reply
    )


def _positive_heifers(r: dict[str, Any]) -> bool:
    return (
        r.get("action") in {"calc_herd_summary", "query_herd_count", "query_herd_summary"}
        and "6" in str(r.get("reply") or "")
    )


def build_cases() -> list[HoldoutCase]:
    health = {"cow_health_report", "query_health_list", "query_health_count"}
    milk_prod = {"calc_milk_production", "query_milk_summary"}
    milk_avg = {"calc_milk_average", "query_milk_detail"}
    feed_cost = {"calc_feed_cost", "query_finance_summary", "query_ration_summary"}
    feed_stock = {"calc_feed_stock", "query_fodder_summary", "query_fodder_count"}
    herd_tbl = {"list_herd_table", "query_herd_table"}
    return [
        # --- unseen Arabic paraphrases / inflections
        HoldoutCase("h_ar", "ماهي الأبقار التي تعاني من المرض", "ar", "sick cows", check_fn=lambda r: r["action"] in health),
        HoldoutCase("h_ar", "كم عدد الحيوانات المريضة لدينا", "ar", "sick count", check_fn=lambda r: r["action"] in health),
        HoldoutCase("h_ar", "احسب مجموع الحليب المنتج هذا الشهر", "ar", "milk production", check_fn=lambda r: r["action"] in milk_prod),
        HoldoutCase("h_ar", "ما هو معدل حليب البقرة رقم 104", "ar", "milk average 104", check_fn=lambda r: r["action"] in milk_avg and "104" in str(r["reply"])),
        HoldoutCase("h_ar", "أوجد أفضل خطة علفية للمجموعة G1", "ar", "best feed mix", check_fn=lambda r: r["action"] == "calc_best_feed_mix"),
        HoldoutCase("h_ar", "ما هي تكلفة التغذية اليومية", "ar", "feed cost", check_fn=lambda r: r["action"] in feed_cost),
        HoldoutCase("h_ar", "كم يومًا يكفي مخزون الأعلاف", "ar", "feed stock", check_fn=lambda r: r["action"] in feed_stock),
        HoldoutCase("h_ar", "اعرض قائمة الأبقار في جدول", "ar", "herd table", check_fn=lambda r: r["action"] in herd_tbl),
        HoldoutCase("h_ar", "ما هي الأحداث الأخيرة في المزرعة", "ar", "events", check_fn=lambda r: r["action"] == "list_events"),
        HoldoutCase("h_ar", "أنشئ تقريرًا أسبوعيًا للطباعة", "ar", "printable report", check_fn=lambda r: r["action"] == "generate_printable_report"),

        # --- unseen French paraphrases / inflections
        HoldoutCase("h_fr", "quelles sont les bêtes malades du troupeau", "fr", "sick cows", check_fn=lambda r: r["action"] in health),
        HoldoutCase("h_fr", "combien d'animaux sont malades", "fr", "sick count", check_fn=lambda r: r["action"] in health),
        HoldoutCase("h_fr", "calcule le volume de lait produit ce mois", "fr", "milk production", check_fn=lambda r: r["action"] in milk_prod),
        HoldoutCase("h_fr", "quelle est la production moyenne de la vache 104", "fr", "milk average 104", check_fn=lambda r: r["action"] in milk_avg and "104" in str(r["reply"])),
        HoldoutCase("h_fr", "trouve la meilleure formule alimentaire du groupe G1", "fr", "best feed mix", check_fn=lambda r: r["action"] == "calc_best_feed_mix"),
        HoldoutCase("h_fr", "quel est le prix de la nourriture par jour", "fr", "feed cost", check_fn=lambda r: r["action"] in feed_cost),
        HoldoutCase("h_fr", "combien de jours de stock de fourrage restent-ils", "fr", "feed stock", check_fn=lambda r: r["action"] in feed_stock),
        HoldoutCase("h_fr", "affiche la liste des vaches sous forme de tableau", "fr", "herd table", check_fn=lambda r: r["action"] in herd_tbl),
        HoldoutCase("h_fr", "quels sont les derniers événements du troupeau", "fr", "events", check_fn=lambda r: r["action"] == "list_events"),
        HoldoutCase("h_fr", "génère un rapport hebdomadaire à imprimer", "fr", "printable report", check_fn=lambda r: r["action"] == "generate_printable_report"),

        # --- unseen English paraphrases
        HoldoutCase("h_en", "which animals are suffering from illness", "en", "sick cows", check_fn=lambda r: r["action"] in health),
        HoldoutCase("h_en", "how many animals are sick right now", "en", "sick count", check_fn=lambda r: r["action"] in health),
        HoldoutCase("h_en", "compute the amount of milk produced this month", "en", "milk production", check_fn=lambda r: r["action"] in milk_prod),
        HoldoutCase("h_en", "what is the mean milk yield of cow 104", "en", "milk average 104", check_fn=lambda r: r["action"] in milk_avg and "104" in str(r["reply"])),
        HoldoutCase("h_en", "find the best feed formula for group G1", "en", "best feed mix", check_fn=lambda r: r["action"] == "calc_best_feed_mix"),
        HoldoutCase("h_en", "what does feeding cost per day", "en", "feed cost", check_fn=lambda r: r["action"] in feed_cost),
        HoldoutCase("h_en", "how many days of forage stock remain", "en", "feed stock", check_fn=lambda r: r["action"] in feed_stock),
        HoldoutCase("h_en", "display the cow list as a table", "en", "herd table", check_fn=lambda r: r["action"] in herd_tbl),
        HoldoutCase("h_en", "what are the latest herd events", "en", "events", check_fn=lambda r: r["action"] == "list_events"),
        HoldoutCase("h_en", "create a weekly report for printing", "en", "printable report", check_fn=lambda r: r["action"] == "generate_printable_report"),

        # --- short / ambiguous fragments
        HoldoutCase("h_short", "علف", "ar", "did_you_mean feed", check_fn=lambda r: r["action"] == "did_you_mean"),
        HoldoutCase("h_short", "حليب", "ar", "did_you_mean milk", check_fn=lambda r: r["action"] == "did_you_mean"),
        HoldoutCase("h_short", "lait", "fr", "did_you_mean milk", check_fn=lambda r: r["action"] == "did_you_mean"),
        HoldoutCase("h_short", "milk", "en", "did_you_mean milk", check_fn=lambda r: r["action"] == "did_you_mean"),
        HoldoutCase("h_short", "prod laitiere 104", "fr", "104 preserved", check_fn=lambda r: r["action"] != "fallback" and (r["data"].get("entities", {}).get("cow_id") == "104" or "104" in str(r["data"].get("quick_actions", [])))),
        HoldoutCase("h_short", "تقرير", "ar", "clarification", check_fn=lambda r: r["action"] == "clarification"),

        # --- zero-result / missing entity reasoning
        HoldoutCase("h_neg", "كم ثورا عندي", "ar", "0 bulls", check_fn=_neg_bulls),
        HoldoutCase("h_neg", "هل توجد ثيران في المزرعة", "ar", "0 bulls", check_fn=_neg_bulls),
        HoldoutCase("h_neg", "combien de taureaux avons-nous", "fr", "0 bulls", check_fn=_neg_bulls_fr),
        HoldoutCase("h_neg", "how many bulls do we have", "en", "0 bulls", check_fn=_neg_bulls_en),
        HoldoutCase("h_neg", "كم غنمة في المزرعة", "ar", "0 sheep", check_fn=_neg_sheep),
        HoldoutCase("h_neg", "هل يوجد عجلات في المزرعة", "ar", "6 heifers", check_fn=_positive_heifers),

        # --- multi-turn follow-ups
        HoldoutCase("h_follow", "vache 104", "fr", "cow 104", session_id="h-cow", check_fn=lambda r: "104" in str(r["reply"])),
        HoldoutCase("h_follow", "et la moyenne ?", "fr", "inherit 104", session_id="h-cow", check_fn=lambda r: r["action"] != "fallback" and "104" in str(r["reply"])),
        HoldoutCase("h_follow", "كيف حال الحليب اليوم؟", "ar", "milk summary", session_id="h-milk", check_fn=lambda r: r["action"].startswith("query_milk")),
        HoldoutCase("h_follow", "اعطيني المخطط", "ar", "milk chart", session_id="h-milk", check_fn=lambda r: r["action"] == "query_milk_trend"),
        HoldoutCase("h_follow", "calculate total milk production this month", "en", "milk production", session_id="h-en", check_fn=lambda r: r["action"] in milk_prod),
        HoldoutCase("h_follow", "and the cost?", "en", "finance", session_id="h-en", check_fn=lambda r: r["action"] in {"calc_cost_margin", "calc_feed_cost", "query_finance_summary"}),
        HoldoutCase("h_follow", "احسب إجمالي إنتاج الحليب هذا الشهر", "ar", "milk production", session_id="h-ar", check_fn=lambda r: r["action"] in milk_prod),
        HoldoutCase("h_follow", "و النمو؟", "ar", "growth", session_id="h-ar", check_fn=lambda r: r["action"] in {"calc_growth_performance", "query_herd_summary", "query_herd_trend"}),

        # --- OOD / farm-adjacent negatives
        HoldoutCase("h_ood", "what is the capital of France", "en", "fallback", check_fn=lambda r: _is_fallback(r) and r["confidence"] < 0.25),
        HoldoutCase("h_ood", "asdfghjkl qwerty", "en", "fallback", check_fn=lambda r: _is_fallback(r) and r["confidence"] < 0.25),
        HoldoutCase("h_ood", "ما هي عاصمة الجزائر", "ar", "fallback", check_fn=lambda r: _is_fallback(r) and r["confidence"] < 0.25),
        HoldoutCase("h_ood", "quel temps fait il demain a paris", "fr", "fallback", check_fn=lambda r: _is_fallback(r) and r["confidence"] < 0.25),
        HoldoutCase("h_ood", "comment cuisiner une pizza au fromage", "fr", "fallback", check_fn=lambda r: _is_fallback(r) and r["confidence"] < 0.25),
        HoldoutCase("h_ood", "احجز تذكرة طيران الى باريس", "ar", "fallback", check_fn=lambda r: _is_fallback(r) and r["confidence"] < 0.25),
        HoldoutCase("h_ood", "كم سعر الشعير في السوق", "ar", "farm-adjacent fallback", check_fn=lambda r: _is_fallback(r)),
        HoldoutCase("h_ood", "what is the market price of barley", "en", "farm-adjacent fallback", check_fn=lambda r: _is_fallback(r)),
    ]


def _band_of(res: dict[str, Any]) -> str:
    act = str(res.get("action") or "")
    if act == "fallback":
        return "Band 3"
    if act in {"did_you_mean", "clarification"}:
        return "Band 2"
    return "Band 1"


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="eval-holdout-"))
    try:
        db = seed_26_head_db(tmp_dir / "troupeau.db")
        bot = FarmAssistant(persist_refit=False)
        print(f"JevDecisionRouter active: {bot._jev_router is not None} | Dataset mode: {bot._dataset_mode}")
        print()
        cases = build_cases()
        header = (
            f"{'#':>2} | {'Cat':<8} | {'Query':<42} | {'PredCls':<22} | {'raw_p':>5} | "
            f"{'proto':>5} | {'canon':>5} | {'p_ood':>5} | {'conf':>5} | {'Band':<6} | {'Outcome':<24} | {'ms':>5} | {'OK'}"
        )
        print(header)
        print("-" * len(header))

        passed = 0
        by_cat: dict[str, list[bool]] = {}
        bands = {"Band 1": 0, "Band 2": 0, "Band 3": 0}
        latencies: list[float] = []
        fallbacks = 0

        for idx, c in enumerate(cases, 1):
            with bot._lock:
                sig = bot._classify_locked(c.query)
            probs = sig.get("class_probs") or {}
            scores = sig.get("scores") or {}
            pred_cls = max(scores, key=scores.get) if scores else "none"
            raw_p = float(probs.get(pred_cls, 0.0))
            t0 = time.perf_counter()
            sid = c.session_id if c.session_id != "stateless" else f"holdout-{idx}"
            res = bot.ask(c.query, context={"db": db, "today": TODAY, "lang": c.lang, "session_id": sid})
            dt_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(dt_ms)

            conf = float(res.get("confidence", 0.0))
            band = _band_of(res)
            outcome = str(res.get("action") or "")
            ok = bool(c.check_fn(res)) if c.check_fn else True
            passed += int(ok)
            by_cat.setdefault(c.category, []).append(ok)
            bands[band] += 1
            fallbacks += int(outcome == "fallback")

            q_disp = c.query if len(c.query) <= 40 else c.query[:37] + "..."
            print(
                f"{idx:>2} | {c.category:<8} | {q_disp:<42} | {pred_cls[:22]:<22} | "
                f"{raw_p:5.3f} | {float(sig.get('max_proto_cos', 0.0)):5.3f} | "
                f"{float(sig.get('max_canon_cos', 0.0)):5.3f} | {float(sig.get('p_ood', 0.0)):5.3f} | "
                f"{conf:5.3f} | {band:<6} | {outcome[:24]:<24} | {dt_ms:5.1f} | {'PASS' if ok else 'FAIL'}"
            )
            if not ok:
                print(f"   --> FAIL detail | expected: {c.expected_desc} | reply: {str(res.get('reply') or '')[:110]!r}")

        total = len(cases)
        avg_ms = sum(latencies) / max(1, len(latencies))
        p95_ms = sorted(latencies)[min(len(latencies) - 1, int(0.95 * len(latencies)))]
        print()
        print(f"SUMMARY: {passed}/{total} passed ({passed / total * 100:.1f}%)")
        for cat, vals in by_cat.items():
            print(f"  - {cat:<10}: {sum(vals)}/{len(vals)} ({sum(vals)/len(vals)*100:.1f}%)")
        print(
            f"Bands: Band 1={bands['Band 1']} ({bands['Band 1']/total*100:.1f}%), "
            f"Band 2={bands['Band 2']} ({bands['Band 2']/total*100:.1f}%), "
            f"Band 3={bands['Band 3']} ({bands['Band 3']/total*100:.1f}%) | "
            f"fallback={fallbacks}/{total} ({fallbacks/total*100:.1f}%)"
        )
        print(f"Latency: avg={avg_ms:.2f} ms | p95={p95_ms:.2f} ms")
        db.con.close()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()