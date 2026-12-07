"""Per-class prototype probe for hard queries. Run: .venv/Scripts/python.exe scripts/_probe_proto.py"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from asstant.farm_bot import (  # noqa: E402
    DEFAULT_BIN_PATH,
    JevDecisionRouter,
)

HARD = [
    "avarage mlk yeld for cow 104",
    "calving",
    "best mix for T1",
    "أفضل خلطة علفية للمجموعة Haute production",
    "الاحتياجات الغذائية للمجموعة Haute production",
    "توقع مخزون الأعلاف لمدة 30 يومًا",
    "مؤشرات التكاثر هذه السنة",
    "أداء النمو",
    "التكاليف والهامش هذا الشهر",
    "مخطط الحليب آخر 14 يومًا",
    "تقرير اسبوعي للطباعه",
    "أفضل خلطة علفية للمجموعة G4",
    "milk",
    "conception",
    "show cow 101",
    "average milk for this cow",
]

WANT = {
    "avarage mlk yeld for cow 104": "milk_average",
    "أفضل خلطة علفية للمجموعة Haute production": "best_feed_mix",
    "الاحتياجات الغذائية للمجموعة Haute production": "group_nutrition_needs",
    "توقع مخزون الأعلاف لمدة 30 يومًا": "feed_stock_forecast",
    "مؤشرات التكاثر هذه السنة": "repro_kpis",
    "أداء النمو": "growth_performance",
    "التكاليف والهامش هذا الشهر": "cost_margin",
    "مخطط الحليب آخر 14 يومًا": "milk_chart",
    "تقرير اسبوعي للطباعه": "printable_report",
    "أفضل خلطة علفية للمجموعة G4": "best_feed_mix",
    "show cow 101": "cow_lookup",
    "average milk for this cow": "milk_average",
}


def main() -> None:
    router = JevDecisionRouter(DEFAULT_BIN_PATH)
    for q in HARD:
        sig = router.classify(q)
        probs = sig["class_probs"]
        protos = sig["proto_sims"]
        items = sorted([(k, probs[k], protos.get(k, 0.0)) for k in probs], key=lambda t: -t[1])[:5]
        line = "  ".join(f"{k}(p={p:.3f} proto={s:.3f})" for k, p, s in items)
        tag = ""
        if q in WANT:
            blended = {k: max(p, 0.5 * p + 0.5 * protos.get(k, 0.0)) for k, p in probs.items()}
            top_cls = max(blended, key=lambda k: blended[k])
            ok = "OK " if top_cls == WANT[q] else "WRONG"
            gated = sig["p_ood"] >= router.ood_prob_threshold and sig["max_proto_cos"] < router.proto_cos_gate
            tag = f"  [{ok} want {WANT[q]} gated={gated}]"
        print(f"{q!r:55s} p_ood={sig['p_ood']:.3f} proto={sig['max_proto_cos']:.3f} canon={sig['max_canon_cos']:.3f}")
        print(f"    {line}{tag}")
        # blended score candidate: max(p, 0.5p+0.5proto)
        blend = [(k, max(p, 0.5 * p + 0.5 * s)) for k, p, s in items]
        blend.sort(key=lambda t: -t[1])
        bl = "  ".join(f"{k}={v:.3f}" for k, v in blend[:3])
        print(f"    blend: {bl}")
        print()


if __name__ == "__main__":
    main()
