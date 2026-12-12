#!/usr/bin/env python3
"""Read-only baseline evaluation harness for the offline Farm Assistant pipeline.

Measures exact phrases, morphological/paraphrase variants, short 1-2 token queries,
existence/negative-count queries against a realistic 26-head DB (15 cows, 6 heifers,
5 calves, 0 bulls), multi-turn follow-ups, and OOD queries.

Does NOT modify assistant.bin or dataset files.
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from asstant import FarmAssistant  # noqa: E402
from backend.core.db import DB  # noqa: E402


TODAY = date(2026, 6, 15)


@dataclass
class EvalCase:
    category: str
    query: str
    lang: str
    expected_desc: str
    session_id: str = "stateless"
    check_fn: Any = None  # callable(res) -> bool


def seed_26_head_db(db_path: Path) -> DB:
    """Create a realistic 26-head herd (15 cows, 6 heifers, 5 calves, 0 bulls)."""
    db = DB(db_path)
    db.ensure_default_cow_groups()
    groups = db.rows("cow_groups", "id")
    g1_id = groups[0]["id"] if groups else 1

    # 15 cows (V101..V115), including 104 with milk records, 102 sick, 108/109 pregnant, 112 dry
    cow_ids: dict[str, int] = {}
    for i in range(1, 16):
        num = str(100 + i)
        cid = db.insert(
            "cows",
            {
                "number": num,
                "race": "Holstein" if i % 2 else "Montbeliarde",
                "lactation_no": (i % 4) + 1,
                "last_calving": (TODAY - timedelta(days=40 + i * 15)).isoformat(),
                "iaf": (TODAY - timedelta(days=60)).isoformat() if i in (8, 9, 10) else None,
                "dry_date": (TODAY - timedelta(days=10)).isoformat() if i == 12 else None,
                "group_id": g1_id,
            },
        )
        cow_ids[num] = cid
        for off in range(14):
            d = (TODAY - timedelta(days=off)).isoformat()
            db.insert("cow_milk", {"cow_number": num, "day": d, "liters": round(18.0 + (i % 6) * 2.1, 1)})

    # 6 heifers
    for i in range(1, 7):
        db.insert(
            "heifers",
            {
                "number": f"G{i:02d}",
                "birth": (TODAY - timedelta(days=380 + i * 20)).isoformat(),
            },
        )

    # 5 calves
    for i in range(1, 6):
        db.insert(
            "calves",
            {
                "number": f"C{i:02d}",
                "birth": (TODAY - timedelta(days=45 + i * 10)).isoformat(),
                "sex": "Femelle" if i % 2 else "Mâle",
            },
        )

    # Herd daily milk across current & previous month
    for off in range(15):
        d = (TODAY - timedelta(days=off)).isoformat()
        db.insert("milk", {"day": d, "lactating": 14, "delivered": 285.0 + off, "calves_milk": 18.0, "self_milk": 7.0})
    for day_num in range(1, 16):
        d = f"2026-05-{day_num:02d}"
        db.insert("milk", {"day": d, "lactating": 14, "delivered": 255.0, "calves_milk": 18.0, "self_milk": 7.0})

    # 1 sick cow (102)
    db.add_health_event(
        "cow",
        cow_ids["102"],
        "mastitis",
        (TODAY - timedelta(days=1)).isoformat(),
        details="Mammites aigues",
        withdrawal_until=(TODAY + timedelta(days=3)).isoformat(),
    )

    # Feeds & fodder stock
    db.insert("feeds", {"name": "Ensilage maïs", "ms": 34.0, "uel": 0.9, "ufl": 0.9, "pdin": 50, "pdie": 65, "p": 2.2, "ca": 2.5, "price": 18.0, "qty": 12000.0})
    db.insert("feeds", {"name": "Foin vesce-avoine", "ms": 85.0, "uel": 1.1, "ufl": 0.65, "pdin": 55, "pdie": 65, "p": 2.5, "ca": 6.0, "price": 32.0, "qty": 4500.0})
    db.insert("feeds", {"name": "Concentré VL", "ms": 88.0, "uel": 0.0, "ufl": 1.05, "pdin": 125, "pdie": 130, "p": 6.0, "ca": 9.0, "price": 62.0, "qty": 2000.0})
    db.con.execute("UPDATE fodder_feeds SET stock_units=50, kg_per_unit=10 WHERE idx=0")
    db.con.execute("UPDATE fodder_feeds SET stock_units=200, kg_per_unit=10 WHERE idx=1")
    db.con.execute("INSERT OR REPLACE INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day) VALUES(0, 0, 5.0)")
    db.con.execute("INSERT OR REPLACE INTO fodder_rations(phase_idx, feed_idx, kg_per_head_day) VALUES(0, 1, 4.0)")

    # Finance
    db.insert("milk_center_payments", {"day": "2026-06-10", "liters": 3200, "price_per_liter": 65, "amount_paid": 208000})
    db.insert("milk_center_payments", {"day": "2026-05-15", "liters": 2900, "price_per_liter": 65, "amount_paid": 188500})
    db.insert("costs", {"date": "2026-06-12", "category": "feed", "amount": 55000, "notes": "Concentré"})
    db.insert("transactions", {"day": "2026-06-13", "category": "vet", "amount": 8000, "description": "Soins"})
    db.con.commit()
    return db


def _band_of(res: dict[str, Any]) -> str:
    act = str(res.get("action") or "")
    if act == "fallback":
        return "Band 3 (Fallback)"
    if act in {"did_you_mean", "clarification"}:
        return f"Band 2 ({act})"
    return "Band 1 (Exec)"


def _outcome_of(res: dict[str, Any]) -> str:
    act = str(res.get("action") or "")
    if act in {"did_you_mean", "clarification", "fallback"}:
        return act
    return f"action:{act}"


def build_cases() -> list[EvalCase]:
    return [
        # 1. Exact training phrases (AR / FR)
        EvalCase("exact_ar", "هل يوجد بقر مريض اليوم", "ar", "cow_health_report / query_health",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_list", "query_health_count"}),
        EvalCase("exact_ar", "احسب إجمالي إنتاج الحليب هذا الشهر", "ar", "calc_milk_production",
                 check_fn=lambda r: r["action"] in {"calc_milk_production", "query_milk_summary"}),
        EvalCase("exact_ar", "متوسط حليب البقرة 104", "ar", "calc_milk_average",
                 check_fn=lambda r: r["action"] in {"calc_milk_average", "query_milk_detail"}),
        EvalCase("exact_ar", "احسب أفضل خلطة علفية للمجموعة G1", "ar", "calc_best_feed_mix",
                 check_fn=lambda r: r["action"] == "calc_best_feed_mix"),
        EvalCase("exact_ar", "التكاليف والهامش هذا الشهر", "ar", "calc_cost_margin",
                 check_fn=lambda r: r["action"] in {"calc_cost_margin", "query_finance_summary"}),
        EvalCase("exact_fr", "y a-t-il des vaches malades aujourd'hui", "fr", "cow_health_report / query_health",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_list", "query_health_count"}),
        EvalCase("exact_fr", "calcule la production totale de lait ce mois", "fr", "calc_milk_production",
                 check_fn=lambda r: r["action"] in {"calc_milk_production", "query_milk_summary"}),
        EvalCase("exact_fr", "moyenne lait vache 12", "fr", "calc_milk_average",
                 check_fn=lambda r: r["action"] in {"calc_milk_average", "query_milk_detail"}),
        EvalCase("exact_fr", "calcule la meilleure ration pour le groupe G1", "fr", "calc_best_feed_mix",
                 check_fn=lambda r: r["action"] == "calc_best_feed_mix"),
        EvalCase("exact_fr", "coûts et marge ce mois", "fr", "calc_cost_margin",
                 check_fn=lambda r: r["action"] in {"calc_cost_margin", "query_finance_summary"}),

        # 2. Morphological & paraphrase variants (AR / FR / EN)
        EvalCase("morph_ar", "ماهي الابقار المريضة", "ar", "sick cows list/report",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_list"}),
        EvalCase("morph_ar", "البقرات المرضى", "ar", "sick cows list/report",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_list"}),
        EvalCase("morph_ar", "هل توجد بقرة مريضة", "ar", "sick cows existence",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_count"}),
        EvalCase("morph_ar", "انتاج الالبان هذا الشهر", "ar", "milk production/summary",
                 check_fn=lambda r: r["action"] in {"calc_milk_production", "query_milk_summary"}),
        EvalCase("morph_ar", "مخزون العلف كم يدوم", "ar", "fodder stock remaining days",
                 check_fn=lambda r: r["action"] in {"calc_feed_stock", "query_fodder_summary", "query_fodder_count"}),
        EvalCase("morph_fr", "combien de vache malade", "fr", "sick cows count",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_count"}),
        EvalCase("morph_fr", "quelles vaches sont souffrantes", "fr", "sick cows list",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_list"}),
        EvalCase("morph_fr", "combien coute la ration par jour", "fr", "feed cost",
                 check_fn=lambda r: r["action"] in {"calc_feed_cost", "query_finance_summary", "query_ration_summary"}),
        EvalCase("morph_fr", "autonomie du stock fourrage", "fr", "fodder stock autonomy",
                 check_fn=lambda r: r["action"] in {"calc_feed_stock", "query_fodder_summary"}),
        EvalCase("morph_en", "how many sick cows do we have", "en", "sick cows count (EN)",
                 check_fn=lambda r: r["action"] in {"cow_health_report", "query_health_count"}),
        EvalCase("morph_en", "calculate total milk production this month", "en", "milk production (EN)",
                 check_fn=lambda r: r["action"] in {"calc_milk_production", "query_milk_summary"}),
        EvalCase("morph_en", "best feed mix for group G1", "en", "calc_best_feed_mix (EN)",
                 check_fn=lambda r: r["action"] == "calc_best_feed_mix"),

        # 3. Short 1-2 token queries
        EvalCase("short", "علف", "ar", "Band 2 did_you_mean (feed/fodder)",
                 check_fn=lambda r: r["action"] == "did_you_mean"),
        EvalCase("short", "حليب", "ar", "Band 2 did_you_mean (milk)",
                 check_fn=lambda r: r["action"] == "did_you_mean"),
        EvalCase("short", "lait", "fr", "Band 2 did_you_mean (milk)",
                 check_fn=lambda r: r["action"] == "did_you_mean"),
        EvalCase("short", "milk", "en", "Band 2 did_you_mean (milk)",
                 check_fn=lambda r: r["action"] == "did_you_mean"),
        EvalCase("short", "prod laitiere 104", "fr", "milk_104 action or DYM preserving 104",
                 check_fn=lambda r: r["action"] != "fallback" and (r["data"].get("entities", {}).get("cow_id") == "104" or "104" in str(r["data"].get("quick_actions", [])))),
        EvalCase("short", "vache 104", "fr", "lookup cow 104",
                 check_fn=lambda r: r["action"] in {"lookup_cow", "query_herd_detail"} and "104" in str(r["reply"])),
        EvalCase("short", "تقرير", "ar", "clarification with quick_actions",
                 check_fn=lambda r: r["action"] == "clarification"),

        # 4. Existence / Negative-count queries for missing categories/items (26 head: 15 cows, 6 heifers, 5 calves, 0 bulls)
        EvalCase("neg_count", "كم ثورا عندي", "ar", "Direct negative answer: 0 bulls",
                 check_fn=lambda r: r["action"] not in {"fallback", "science_advisory", "evaluate_farm_operations"} and any(k in r["reply"] for k in ("لا يوجد", "لا توجد", "0 ثور", "صفر")) and "15" not in r["reply"]),
        EvalCase("neg_count", "هل يوجد ثيران في المزرعة", "ar", "Direct negative answer: 0 bulls",
                 check_fn=lambda r: r["action"] not in {"fallback", "science_advisory", "evaluate_farm_operations"} and any(k in r["reply"] for k in ("لا،", "لا يوجد", "لا توجد", "0 ثور")) and "15" not in r["reply"]),
        EvalCase("neg_count", "combien de taureaux avons-nous", "fr", "Direct negative answer: 0 bulls (FR)",
                 check_fn=lambda r: r["action"] not in {"fallback", "science_advisory", "evaluate_farm_operations"} and any(k in r["reply"].lower() for k in ("aucun", "0 taureau", "non,")) and "15" not in r["reply"]),
        EvalCase("neg_count", "how many bulls do we have", "en", "Direct negative answer: 0 bulls (EN)",
                 check_fn=lambda r: r["action"] not in {"fallback", "science_advisory", "evaluate_farm_operations"} and any(k in r["reply"].lower() for k in ("no bull", "0 bull", "none", "there are no")) and "15" not in r["reply"]),
        EvalCase("neg_count", "كم غنمة في المزرعة", "ar", "Direct negative answer: 0 sheep",
                 check_fn=lambda r: r["action"] not in {"fallback", "science_advisory", "evaluate_farm_operations"} and any(k in r["reply"] for k in ("لا يوجد", "لا توجد", "0 ")) and "15" not in r["reply"]),
        EvalCase("neg_count", "هل يوجد عجلات في المزرعة", "ar", "Positive count: 6 heifers",
                 check_fn=lambda r: r["action"] in {"calc_herd_summary", "query_herd_count", "query_herd_summary"} and "6" in r["reply"]),
        EvalCase("neg_count", "معلومات البقرة 999", "ar", "Not found cow 999",
                 check_fn=lambda r: "999" in r["reply"] and r["action"] not in {"fallback", "science_advisory"}),
        EvalCase("neg_count", "أفضل خلطة للمجموعة G99", "ar", "Group G99 not found",
                 check_fn=lambda r: r["data"].get("status") == "group_not_found" or ("G99" in r["reply"] and r["action"] == "calc_best_feed_mix")),

        # 5. Multi-turn follow-up chains
        EvalCase("followup_s1", "vache 104", "fr", "lookup cow 104", session_id="s-cow104",
                 check_fn=lambda r: "104" in str(r["reply"])),
        EvalCase("followup_s1", "et la moyenne ?", "fr", "milk average for cow 104 (inherit 104)", session_id="s-cow104",
                 check_fn=lambda r: r["action"] != "fallback" and "104" in str(r["reply"])),
        EvalCase("followup_s2", "كيف حال الحليب اليوم؟", "ar", "milk summary today", session_id="s-milk",
                 check_fn=lambda r: r["action"].startswith("query_milk")),
        EvalCase("followup_s2", "اعطيني المخطط", "ar", "milk chart (inherit milk)", session_id="s-milk",
                 check_fn=lambda r: r["action"] == "query_milk_trend"),
        EvalCase("followup_s2", "و النمو؟", "ar", "switch domain to growth_performance", session_id="s-milk",
                 check_fn=lambda r: r["action"] in {"calc_growth_performance", "query_herd_summary", "query_herd_trend"}),
        EvalCase("followup_s3", "calculate total milk production this month", "en", "milk production", session_id="s-en",
                 check_fn=lambda r: r["action"] in {"calc_milk_production", "query_milk_summary"}),
        EvalCase("followup_s3", "and the cost?", "en", "switch domain to cost/finance", session_id="s-en",
                 check_fn=lambda r: r["action"] in {"calc_cost_margin", "calc_feed_cost", "query_finance_summary"}),

        # 6. OOD queries
        EvalCase("ood", "what is the capital of France", "en", "fallback (<0.20)",
                 check_fn=lambda r: r["action"] == "fallback" and r["confidence"] < 0.25),
        EvalCase("ood", "asdfghjkl qwerty", "en", "fallback (<0.20)",
                 check_fn=lambda r: r["action"] == "fallback" and r["confidence"] < 0.25),
        EvalCase("ood", "ما هي عاصمة الجزائر", "ar", "fallback (<0.20)",
                 check_fn=lambda r: r["action"] == "fallback" and r["confidence"] < 0.25),
        EvalCase("ood", "quel temps fait il demain a paris", "fr", "fallback (<0.20)",
                 check_fn=lambda r: r["action"] == "fallback" and r["confidence"] < 0.25),
        EvalCase("ood", "comment cuisiner une pizza au fromage", "fr", "fallback (<0.20)",
                 check_fn=lambda r: r["action"] == "fallback" and r["confidence"] < 0.25),
        EvalCase("ood", "احجز تذكرة طيران الى باريس", "ar", "fallback (<0.20)",
                 check_fn=lambda r: r["action"] == "fallback" and r["confidence"] < 0.25),
    ]


def main() -> None:
    tmp_dir = Path(tempfile.mkdtemp(prefix="eval-baseline-"))
    try:
        db = seed_26_head_db(tmp_dir / "troupeau.db")
        bot = FarmAssistant(persist_refit=False)
        router_active = bot._jev_router is not None
        print(f"JevDecisionRouter active: {router_active} | Dataset mode: {bot._dataset_mode}")
        if router_active:
            print(
                f"Classes: {len(bot._jev_router.classes)} | "
                f"execute_min={bot.confidence_threshold} suggest_min={bot.suggestion_min_threshold} "
                f"dym_min={bot.did_you_mean_min} ood_prob={bot._jev_router.ood_prob_threshold} "
                f"proto_cos_gate={bot._jev_router.proto_cos_gate}"
            )
        print()

        cases = build_cases()
        header = (
            f"{'#':>2} | {'Cat':<10} | {'Query':<42} | {'PredCls':<24} | {'raw_p':>5} | "
            f"{'proto':>5} | {'canon':>5} | {'p_ood':>5} | {'conf':>5} | {'Band':<22} | {'Outcome':<26} | {'ms':>5} | {'OK'}"
        )
        print(header)
        print("-" * len(header))

        passed = 0
        by_cat: dict[str, list[bool]] = {}
        band_counts = {"Band 1": 0, "Band 2": 0, "Band 3": 0}
        latencies: list[float] = []

        for idx, c in enumerate(cases, 1):
            with bot._lock:
                sig = bot._classify_locked(c.query)
            probs = sig.get("class_probs") or {}
            scores = sig.get("scores") or {}
            pred_cls = max(scores, key=scores.get) if scores else "none"
            raw_p = float(probs.get(pred_cls, 0.0))
            max_proto = float(sig.get("max_proto_cos", 0.0))
            max_canon = float(sig.get("max_canon_cos", 0.0))
            p_ood = float(sig.get("p_ood", 0.0))

            t0 = time.perf_counter()
            sid = c.session_id if c.session_id != "stateless" else f"stateless-{idx}"
            res = bot.ask(c.query, context={"db": db, "today": TODAY, "lang": c.lang, "session_id": sid})
            dt_ms = (time.perf_counter() - t0) * 1000.0
            latencies.append(dt_ms)

            conf = float(res.get("confidence", 0.0))
            band = _band_of(res)
            outcome = _outcome_of(res)
            ok = bool(c.check_fn(res)) if c.check_fn else True
            passed += int(ok)
            by_cat.setdefault(c.category, []).append(ok)
            if band.startswith("Band 1"):
                band_counts["Band 1"] += 1
            elif band.startswith("Band 2"):
                band_counts["Band 2"] += 1
            else:
                band_counts["Band 3"] += 1

            q_disp = c.query if len(c.query) <= 40 else c.query[:37] + "..."
            print(
                f"{idx:>2} | {c.category:<10} | {q_disp:<42} | {pred_cls[:24]:<24} | "
                f"{raw_p:5.3f} | {max_proto:5.3f} | {max_canon:5.3f} | {p_ood:5.3f} | "
                f"{conf:5.3f} | {band:<22} | {outcome[:26]:<26} | {dt_ms:5.1f} | {'PASS' if ok else 'FAIL'}"
            )
            if not ok:
                rep_prev = str(res.get("reply") or "").replace("\n", " ")[:95]
                print(f"   --> FAIL detail | expected: {c.expected_desc} | reply: {rep_prev!r}")

        print()
        total = len(cases)
        avg_ms = sum(latencies) / max(1, len(latencies))
        p95_ms = sorted(latencies)[min(len(latencies) - 1, int(0.95 * len(latencies)))]
        print(f"SUMMARY: {passed}/{total} passed ({passed / total * 100:.1f}%)")
        for cat, vals in by_cat.items():
            print(f"  - {cat:<12}: {sum(vals)}/{len(vals)} ({sum(vals)/len(vals)*100:.1f}%)")
        print(
            f"Bands: Band 1={band_counts['Band 1']} ({band_counts['Band 1']/total*100:.1f}%), "
            f"Band 2={band_counts['Band 2']} ({band_counts['Band 2']/total*100:.1f}%), "
            f"Band 3={band_counts['Band 3']} ({band_counts['Band 3']/total*100:.1f}%)"
        )
        print(f"Latency: avg={avg_ms:.2f} ms | p95={p95_ms:.2f} ms")
        db.con.close()
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
