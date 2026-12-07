"""Probe the bin-backed JevDecisionRouter against all test-suite queries.

Prints, for each query: top classes (prob / proto / blend), p_ood, and the OOD
gate decision.  Run: .venv/Scripts/python.exe scripts/_probe_router.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from asstant.farm_bot import (  # noqa: E402
    DEFAULT_BIN_PATH,
    JevDecisionRouter,
)

QUERIES: dict[str, list[str]] = {
    "multilingual (expect >= 0.40)": [
        "CALCULATE THE BEST FOOD MIX FOR THE GROUP G1",
        "best mix for G1",
        "calcule la meilleure ration pour le groupe G1",
        "ration optimale du groupe 1",
        "احسب أفضل خلطة علفية للمجموعة G1",
        "احسب أفضل خلطة للمجموعة 1",
        "calculate nutrient needs for group G1",
        "calcule les besoins nutritionnels du groupe G1",
        "احسب الاحتياجات الغذائية للمجموعة G1",
        "calculate feed stock for the next 30 days",
        "prévision du stock d'aliments sur 30 jours",
        "توقع مخزون الأعلاف لمدة 30 يومًا",
        "calculate the conception rate",
        "calcule le taux de conception",
        "احسب معدل الإخصاب",
        "calculate average daily gain",
        "calcule le gain moyen quotidien",
        "احسب متوسط الزيادة الوزنية اليومية",
        "calculate the cost per litre of milk",
        "calcule le coût par litre de lait",
        "احسب تكلفة لتر الحليب",
        "how many cows heifers and calves do we have",
        "montre la composition du troupeau",
        "اعرض تركيبة القطيع",
        "calculate total milk production this month",
        "calcule la production totale de lait ce mois",
        "احسب إجمالي إنتاج الحليب هذا الشهر",
    ],
    "typos (expect >= 0.60)": [
        "caluclate best fed mix for grop G1",
        "avarage mlk yeld for cow 104",
        "calculr la meileure raton pour groupe G1",
        "احسب متوسظ الحليب للبقرة 104",
        "تقرير اسبوعي للطباعه",
    ],
    "arabic variants (expect >= 0.90)": [
        "افضل خلطه علفيه للمجموعه 1",
    ],
    "did_you_mean (expect 0.25-0.59)": [
        "milk", "حليب", "foddr stck", "تقرير", "conception", "calving",
    ],
    "ood (expect fallback, conf < 0.20)": [
        "what is the capital of France",
        "asdfghjkl qwerty",
        "banana pizza rocket",
        "ما هي عاصمة الجزائر",
        "quel temps fait il demain a paris",
    ],
    "developer (expect >= 0.60)": [
        "who programmed this app",
        "who is the author of this software",
        "qui a programmé cette application",
        "من برمج هذا التطبيق",
    ],
    "manual guides (expect >= 0.60 catalog win)": [
        "how does this app work",
        "how does reproduction work",
        "comment faire la ration optimale",
        "كيف يعمل نظام التكاثر والتلقيح",
        "كيف يعمل هذا التطبيق",
    ],
    "chips fr (expect >= 0.60)": [
        "Meilleure ration pour le groupe Haute production",
        "Besoins nutritionnels du groupe Haute production",
        "Prévision du stock d’aliments sur 30 jours",
        "Indicateurs de reproduction cette année",
        "Performances de croissance",
        "Coûts et marge ce mois",
        "Graphique du lait sur 14 jours",
        "Rapport hebdomadaire à imprimer",
    ],
    "chips en (expect >= 0.60)": [
        "Best feed mix for group Haute production",
        "Nutrient needs for group Haute production",
        "Feed stock forecast 30 days",
        "Reproduction KPIs this year",
        "Growth performance",
        "Cost and margin this month",
        "Milk graph last 14 days",
        "Printable weekly report",
    ],
    "followup / handlers": [
        "show cow 101",
        "average milk for this cow",
        "أفضل خلطة علفية للمجموعة G4",
        "best mix for T1",
        "أفضل خلطة علفية للمجموعة T1",
    ],
    "temp-kb did_you_mean (router absent, refit needed)": [
        "mornig milkng",
    ],
}


def main() -> None:
    router = JevDecisionRouter(DEFAULT_BIN_PATH)
    print(f"classes ({len(router.classes)}):")
    for i, c in enumerate(router.classes):
        print(f"  [{i:2d}] {c:<28s} src={router.class_sources.get(c)}")
    print(f"proto_cos_gate={router.proto_cos_gate} ood_prob={router.ood_prob_threshold} "
          f"short_max={router.short_max_tokens} short_cap={router.short_conf_cap} "
          f"ood_fallback_cap={router.ood_fallback_conf_cap}")
    print()
    for section, queries in QUERIES.items():
        print(f"=== {section} ===")
        for q in queries:
            sig = router.classify(q)
            probs = sig["class_probs"]
            protos = sig["proto_sims"]
            blended = {k: max(p, 0.5 * p + 0.5 * protos.get(k, 0.0)) for k, p in probs.items()}
            top = sorted(blended.items(), key=lambda kv: -kv[1])[:4]
            top_s = "  ".join(f"{k}={v:.3f}" for k, v in top)
            gated = sig["p_ood"] >= router.ood_prob_threshold and sig["max_proto_cos"] < router.proto_cos_gate
            print(
                f"  p_ood={sig['p_ood']:.3f} proto={sig['max_proto_cos']:.3f} "
                f"canon={sig['max_canon_cos']:.3f} gated={gated} | {q!r:60s} -> {top_s}"
            )
        print()


if __name__ == "__main__":
    main()
