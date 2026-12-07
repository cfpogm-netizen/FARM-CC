"""Pure Python calculation engine for dairy-farm feed stock & age-group planning.

Faithfully ports all calculation rules, formulas, alerts, recommendations, and
report sections from the 3.0_plan prototype without any I/O or UI coupling.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

EPOCH = date(1970, 1, 1)

PHASE_LABELS_AR = [
    "أبقار: ذروة الإدرار (0–140 ي)",
    "أبقار: إدرار متناقص (141–305 ي)",
    "أبقار: جافة (60 ي قبل الولادة)",
    "عجول 0–3 أشهر",
    "عجول 3–6 أشهر",
    "عجلات 6–9 أشهر",
    "عجلات 9–14 شهرا",
    "عجلات 14–17 شهرا",
    "عجلات 17–20 شهرا",
]

PHASE_LABELS_FR = [
    "Vaches : pic de lactation (0–140 j)",
    "Vaches : lactation décroissante (141–305 j)",
    "Vaches : taries (60 j avant vêlage)",
    "Veaux 0–3 mois",
    "Veaux 3–6 mois",
    "Génisses 6–9 mois",
    "Génisses 9–14 mois",
    "Génisses 14–17 mois",
    "Génisses 17–20 mois",
]

CALF_BAND_LABELS_AR = ["0–3 أشهر", "3–6", "6–9", "9–14", "14–17", "17–20"]
CALF_BAND_LABELS_FR = ["0–3 mois", "3–6 mois", "6–9 mois", "9–14 mois", "14–17 mois", "17–20 mois"]
CALF_BAND_START_DAYS = [0, 90, 180, 270, 420, 510]
CROP_FEED_INDICES = [0, 1, 2, 3, 5, 6, 7, 10, 11, 15]
MILK_FEED_IDX = 16

UNIT_AR_TO_FR = {
    "بولة": "Botte",
    "حزمة": "Ballot",
    "قنطار": "Quintal",
    "لتر": "L",
    "كغ": "kg",
}
UNIT_FR_TO_AR = {v.lower(): k for k, v in UNIT_AR_TO_FR.items()}


def feed_name(f: dict[str, Any], lang: str = "ar") -> str:
    if lang == "fr":
        return str(f.get("name_fr") or f.get("name") or "")
    return str(f.get("name_ar") or f.get("name") or "")


def feed_unit(f_or_unit: Any, lang: str = "ar") -> str:
    raw = f_or_unit.get("unit") if isinstance(f_or_unit, dict) else f_or_unit
    u = str(raw or "").strip()
    if lang == "fr":
        return UNIT_AR_TO_FR.get(u, u)
    return UNIT_FR_TO_AR.get(u.lower(), u)

DEFAULT_FEEDS: list[dict[str, Any]] = [
    {"idx": 0, "name": "سيلاج الخرطال Ensilage Méteil", "name_ar": "سيلاج الخرطال", "name_fr": "Ensilage Méteil", "unit": "بولة", "kg_per_unit": 897.0, "price_per_kg": 18.0, "dry_matter_pct": 35.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 1, "name": "فصة مغلفة Luzerne enrubannée", "name_ar": "فصة مغلفة", "name_fr": "Luzerne enrubannée", "unit": "بولة", "kg_per_unit": 603.0, "price_per_kg": 45.0, "dry_matter_pct": 45.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 2, "name": "تبن Paille", "name_ar": "تبن", "name_fr": "Paille", "unit": "حزمة", "kg_per_unit": 20.0, "price_per_kg": 25.0, "dry_matter_pct": 90.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 3, "name": "سيلاج الذرة Ensilage maïs", "name_ar": "سيلاج الذرة", "name_fr": "Ensilage maïs", "unit": "بولة", "kg_per_unit": 898.0, "price_per_kg": 16.0, "dry_matter_pct": 32.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 4, "name": "علف VL 22%", "name_ar": "علف VL 22%", "name_fr": "Aliment VL 22%", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 54.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 5, "name": "ثفل البيرة Drêche", "name_ar": "ثفل البيرة", "name_fr": "Drêche", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 14.0, "dry_matter_pct": 25.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 6, "name": "ذرة مفلطحة Maïs floconné", "name_ar": "ذرة مفلطحة", "name_fr": "Maïs floconné", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 18.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 7, "name": "صويا Soja", "name_ar": "صويا", "name_fr": "Soja", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 96.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 8, "name": "دبس Mélasse", "name_ar": "دبس", "name_fr": "Mélasse", "unit": "لتر", "kg_per_unit": 1.42, "price_per_kg": 16.0, "dry_matter_pct": 75.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 9, "name": "إضافات Additifs", "name_ar": "إضافات", "name_fr": "Additifs", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 0.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 10, "name": "فصة جافة Luzerne foin", "name_ar": "فصة جافة", "name_fr": "Luzerne foin", "unit": "حزمة", "kg_per_unit": 20.0, "price_per_kg": 45.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 11, "name": "نخالة Son de blé", "name_ar": "نخالة", "name_fr": "Son de blé", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 23.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 12, "name": "علف VL 18%", "name_ar": "علف VL 18%", "name_fr": "Aliment VL 18%", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 60.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 13, "name": "علف VL 16%", "name_ar": "علف VL 16%", "name_fr": "Aliment VL 16%", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 60.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 14, "name": "علف VL 14%", "name_ar": "علف VL 14%", "name_fr": "Aliment VL 14%", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 60.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 15, "name": "أخرى Autres", "name_ar": "أخرى", "name_fr": "Autres", "unit": "قنطار", "kg_per_unit": 100.0, "price_per_kg": 0.0, "dry_matter_pct": 88.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 16, "name": "حليب Lait", "name_ar": "حليب", "name_fr": "Lait", "unit": "لتر", "kg_per_unit": 1.0, "price_per_kg": 65.0, "dry_matter_pct": 12.5, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 17, "name": "CMV أبقار", "name_ar": "CMV أبقار", "name_fr": "CMV Vaches", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 220.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 18, "name": "بيكربونات الصوديوم", "name_ar": "بيكربونات الصوديوم", "name_fr": "Bicarbonate de sodium", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 90.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 19, "name": "كربونات الكالسيوم", "name_ar": "كربونات الكالسيوم", "name_fr": "Carbonate de calcium", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 90.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 20, "name": "فوسفات أحادي الكالسيوم", "name_ar": "فوسفات أحادي الكالسيوم", "name_fr": "Phosphate monocalcique", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 140.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 21, "name": "مضاد السموم الفطرية", "name_ar": "مضاد السموم الفطرية", "name_fr": "Capteur de mycotoxines", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 2000.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
    {"idx": 22, "name": "CMV عجول", "name_ar": "CMV عجول", "name_fr": "CMV Veaux", "unit": "كغ", "kg_per_unit": 1.0, "price_per_kg": 160.0, "dry_matter_pct": 95.0, "stock_units": 0.0, "actual_consumed_units": 0.0},
]

# INRA reference nutritional values per kg DM (for linking stock feeds to ration optimizer).
FODDER_NUTRIENTS: dict[int, dict[str, float]] = {
    0: {"uel": 1.05, "ufl": 0.78, "pdin": 68.0, "pdie": 66.0, "p": 2.4, "ca": 4.5, "cb": 31.0},     # سيلاج الخرطال
    1: {"uel": 0.95, "ufl": 0.76, "pdin": 118.0, "pdie": 88.0, "p": 2.7, "ca": 14.0, "cb": 27.0},   # فصة مغلفة
    2: {"uel": 1.45, "ufl": 0.44, "pdin": 24.0, "pdie": 42.0, "p": 0.9, "ca": 2.8, "cb": 42.0},     # تبن
    3: {"uel": 0.95, "ufl": 0.91, "pdin": 52.0, "pdie": 68.0, "p": 2.2, "ca": 2.5, "cb": 20.0},     # سيلاج الذرة
    4: {"uel": 0.00, "ufl": 1.05, "pdin": 165.0, "pdie": 150.0, "p": 6.5, "ca": 9.0, "cb": 8.0},    # علف VL 22%
    5: {"uel": 0.75, "ufl": 0.95, "pdin": 195.0, "pdie": 165.0, "p": 6.0, "ca": 3.5, "cb": 15.0},   # ثفل البيرة
    6: {"uel": 0.00, "ufl": 1.24, "pdin": 72.0, "pdie": 108.0, "p": 3.2, "ca": 0.4, "cb": 2.5},     # ذرة مفلطحة
    7: {"uel": 0.00, "ufl": 1.18, "pdin": 360.0, "pdie": 255.0, "p": 6.8, "ca": 3.4, "cb": 6.5},    # صويا
    8: {"uel": 0.00, "ufl": 0.95, "pdin": 38.0, "pdie": 62.0, "p": 0.8, "ca": 9.5, "cb": 0.0},      # دبس
    9: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 0.0, "ca": 0.0, "cb": 0.0},        # إضافات
    10: {"uel": 1.00, "ufl": 0.72, "pdin": 110.0, "pdie": 86.0, "p": 2.6, "ca": 14.5, "cb": 29.0},  # فصة جافة
    11: {"uel": 0.00, "ufl": 0.88, "pdin": 112.0, "pdie": 92.0, "p": 11.5, "ca": 1.6, "cb": 11.0},  # نخالة
    12: {"uel": 0.00, "ufl": 1.02, "pdin": 132.0, "pdie": 124.0, "p": 6.0, "ca": 8.5, "cb": 8.5},   # علف VL 18%
    13: {"uel": 0.00, "ufl": 1.00, "pdin": 115.0, "pdie": 112.0, "p": 5.5, "ca": 8.0, "cb": 9.0},   # علف VL 16%
    14: {"uel": 0.00, "ufl": 0.98, "pdin": 98.0, "pdie": 100.0, "p": 5.0, "ca": 7.5, "cb": 9.5},    # علف VL 14%
    15: {"uel": 0.50, "ufl": 0.85, "pdin": 80.0, "pdie": 80.0, "p": 3.0, "ca": 4.0, "cb": 15.0},    # أخرى
    16: {"uel": 0.00, "ufl": 1.65, "pdin": 250.0, "pdie": 250.0, "p": 7.5, "ca": 9.5, "cb": 0.0},   # حليب (عجول)
    17: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 65.0, "ca": 180.0, "cb": 0.0},    # CMV أبقار
    18: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 0.0, "ca": 0.0, "cb": 0.0},       # بيكربونات الصوديوم
    19: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 0.0, "ca": 380.0, "cb": 0.0},     # كربونات الكالسيوم
    20: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 220.0, "ca": 160.0, "cb": 0.0},   # فوسفات أحادي الكالسيوم
    21: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 0.0, "ca": 0.0, "cb": 0.0},       # مضاد السموم الفطرية
    22: {"uel": 0.00, "ufl": 0.00, "pdin": 0.0, "pdie": 0.0, "p": 55.0, "ca": 150.0, "cb": 0.0},    # CMV عجول
}


def default_rations() -> list[list[float]]:
    n_f = len(DEFAULT_FEEDS)
    r = [[0.0] * n_f for _ in range(9)]
    seed_rows = [
        {0: 18, 1: 8, 2: 2, 3: 9, 4: 5, 6: 2, 8: 0.2, 11: 1},
        {0: 18, 1: 6, 2: 2, 3: 9, 4: 7, 6: 2, 8: 0.2},
        {2: 10, 3: 6, 6: 2, 8: 0.1},
        {3: 1, 8: 0.1, 10: 0.5, 12: 1.5, 16: 6},
        {3: 3.5, 10: 2, 12: 2.7},
        {3: 6, 10: 3.5, 13: 3},
        {3: 10, 10: 3, 13: 3},
        {2: 2, 3: 10},
        {2: 3, 3: 12},
    ]
    for p_idx, mapping in enumerate(seed_rows):
        for f_idx, val in mapping.items():
            r[p_idx][f_idx] = float(val)
    for p_idx in (0, 1, 2):
        r[p_idx][17] = 0.086
        r[p_idx][19] = 0.086
        r[p_idx][20] = 0.043
        r[p_idx][21] = 0.013
    for p_idx in (0, 1):
        r[p_idx][18] = 0.05
    for p_idx in range(3, 9):
        r[p_idx][22] = 0.056
    return r


DEFAULT_LIMITS: dict[int, dict[int, float]] = {
    3: {3: 50.0, 8: 60.0, 10: 60.0, 12: 50.0, 16: 90.0},
}


def default_settings(today: date | None = None) -> dict[str, Any]:
    ref = today or date.today()
    return {
        "ref_date": ref.isoformat(),
        "horizon_days": 365,
        "gestation": 283,
        "dry_days": 60,
        "high_lactation_days": 140,
        "cycle_days": 365,
        "forecast_births": 1,
        "calves_kept_pct": 100.0,
        "alert_days": 30,
        "deviation_threshold_pct": 10.0,
        "milk_yield_high": 28.0,
        "milk_yield_decl": 18.0,
        "milk_ref_price": 65.0,
        "milk_actual_period_l": 0.0,
        "calf_gmq_target_g": [750.0, 800.0, 850.0, 900.0, 900.0, 900.0],
        "calf_sale_price_per_kg": [750.0, 750.0, 720.0, 700.0, 680.0, 650.0],
        "birth_weight": 40.0,
        "overhead_per_head_day": 30.0,
        "sale_alert_days": 15,
        "target_sale_weight": 350.0,
        "birth_sale_price": 15000.0,
        "weaning_age_days": 90,
        "actual_period_start": (ref - timedelta(days=30)).isoformat(),
        "actual_period_end": ref.isoformat(),
    }


def demo_seed(today: date | None = None, lang: str = "ar") -> dict[str, Any]:
    """Optional sample herd, plots, suppliers, and supply lines from the prototype."""
    ref = today or date.today()
    is_fr = lang == "fr"
    cows = []
    for i in range(24):
        c_date = ref - timedelta(days=5 + i * 15)
        a_date = c_date + timedelta(days=60 + (i * 7) % 50)
        cows.append({
            "label": f"V{i + 1}",
            "count": 1,
            "last_calving": c_date.isoformat(),
            "ai_date": a_date.isoformat(),
        })
    calves = []
    for i, age in enumerate((10, 50, 120, 200, 330, 450)):
        calves.append({
            "label": f"Lot {i + 1}" if is_fr else f"دفعة {i + 1}",
            "birth_date": (ref - timedelta(days=age)).isoformat(),
            "count": 3 + (i % 4),
            "sex": "F" if i % 2 else "M",
            "measured_weight": None,
        })
    plots = [
        {"label": "Ensilage maïs" if is_fr else "سيلاج الذرة", "crop_feed_idx": 3, "area_ha": 6.0, "sowing_date": (ref - timedelta(days=30)).isoformat(), "harvest_date": (ref + timedelta(days=60)).isoformat(), "yield_fresh_t_ha": 45.0, "yield_dm_t_ha": 14.4, "storage_loss_pct": 10.0},
        {"label": "Luzerne foin" if is_fr else "فصة للتجفيف", "crop_feed_idx": 10, "area_ha": 4.0, "sowing_date": (ref - timedelta(days=200)).isoformat(), "harvest_date": (ref + timedelta(days=20)).isoformat(), "yield_fresh_t_ha": 8.0, "yield_dm_t_ha": 7.0, "storage_loss_pct": 5.0},
        {"label": "Ensilage Méteil" if is_fr else "سيلاج الخرطال", "crop_feed_idx": 0, "area_ha": 8.0, "sowing_date": (ref - timedelta(days=45)).isoformat(), "harvest_date": (ref + timedelta(days=120)).isoformat(), "yield_fresh_t_ha": 25.0, "yield_dm_t_ha": 8.5, "storage_loss_pct": 10.0},
        {"label": "Paille céréales" if is_fr else "قش الحبوب", "crop_feed_idx": 2, "area_ha": 10.0, "sowing_date": (ref - timedelta(days=150)).isoformat(), "harvest_date": (ref - timedelta(days=20)).isoformat(), "yield_fresh_t_ha": 3.5, "yield_dm_t_ha": 3.2, "storage_loss_pct": 0.0},
    ]
    suppliers = [
        {"id": 11, "name": "Fournisseur concentrés" if is_fr else "مورد الأعلاف المركزة", "phone": "", "payment_term_days": 30, "note": ""},
        {"id": 12, "name": "Fournisseur fourrages" if is_fr else "مورد الأعلاف الخشنة", "phone": "", "payment_term_days": 15, "note": ""},
        {"id": 13, "name": "Fournisseur additifs & minéraux" if is_fr else "مورد المضافات والمعادن", "phone": "", "payment_term_days": 45, "note": ""},
    ]
    supply_lines = [
        {"supplier_id": 11, "feed_idx": 4, "share_pct": 100.0, "agreed_price_per_kg": 54.0, "delivered_units": 100.0, "delivery_date": (ref - timedelta(days=40)).isoformat(), "paid_amount": 300000.0},
        {"supplier_id": 11, "feed_idx": 12, "share_pct": 100.0, "agreed_price_per_kg": 60.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 11, "feed_idx": 13, "share_pct": 100.0, "agreed_price_per_kg": 60.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 11, "feed_idx": 6, "share_pct": 100.0, "agreed_price_per_kg": 18.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 11, "feed_idx": 11, "share_pct": 100.0, "agreed_price_per_kg": 23.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 12, "feed_idx": 1, "share_pct": 100.0, "agreed_price_per_kg": 45.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 12, "feed_idx": 10, "share_pct": 100.0, "agreed_price_per_kg": 45.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 12, "feed_idx": 2, "share_pct": 60.0, "agreed_price_per_kg": 25.0, "delivered_units": 500.0, "delivery_date": (ref - timedelta(days=5)).isoformat(), "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 2, "share_pct": 40.0, "agreed_price_per_kg": 26.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 8, "share_pct": 100.0, "agreed_price_per_kg": 16.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 17, "share_pct": 100.0, "agreed_price_per_kg": 220.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 18, "share_pct": 100.0, "agreed_price_per_kg": 90.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 19, "share_pct": 100.0, "agreed_price_per_kg": 90.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 20, "share_pct": 100.0, "agreed_price_per_kg": 140.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 21, "share_pct": 100.0, "agreed_price_per_kg": 2000.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
        {"supplier_id": 13, "feed_idx": 22, "share_pct": 100.0, "agreed_price_per_kg": 160.0, "delivered_units": 0.0, "delivery_date": "", "paid_amount": 0.0},
    ]
    return {"cows": cows, "calves": calves, "plots": plots, "suppliers": suppliers, "supply_lines": supply_lines}


# ----------------------------------------------------------------- date helpers
_RE_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_RE_DMY = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$")


def parse_day(s: Any) -> int | None:
    if s is None:
        return None
    if isinstance(s, int):
        return s
    if isinstance(s, date):
        return (s - EPOCH).days
    text = str(s).strip()
    if not text:
        return None
    m = _RE_ISO.match(text)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            return (d - EPOCH).days
        except ValueError:
            return None
    m = _RE_DMY.match(text)
    if m:
        try:
            d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            return (d - EPOCH).days
        except ValueError:
            return None
    return None


def iso_day(d: int | None) -> str | None:
    if d is None:
        return None
    return (EPOCH + timedelta(days=int(d))).isoformat()


def fm(n: float | int) -> str:
    return f"{int(round(float(n))):,}"


def calf_phase_idx(age_days: int) -> int:
    if age_days < 90:
        return 0
    if age_days < 180:
        return 1
    if age_days < 270:
        return 2
    if age_days < 420:
        return 3
    if age_days < 510:
        return 4
    return 5


# ------------------------------------------------------------ core stage & calc
def kc(cow: dict[str, Any], gestation: int, cycle_days: int) -> dict[str, Any]:
    last = parse_day(cow.get("last_calving"))
    ia = parse_day(cow.get("ai_date"))
    exp = (ia + gestation) if ia is not None else ((last + cycle_days) if last is not None else None)
    if exp is not None and last is not None and exp <= last:
        exp = last + cycle_days
    n_raw = cow.get("count")
    try:
        n = float(n_raw) if n_raw not in (None, "", 0) else 1.0
    except (TypeError, ValueError):
        n = 1.0
    if n == 0:
        n = 1.0
    return {"last": last, "exp": exp, "n": n}


def stage(k: dict[str, Any], d: int, dry_days: int, high_lactation_days: int, cycle_days: int) -> int | None:
    last = k["last"]
    exp = k["exp"]
    if exp is None:
        return None
    if last is None:
        if d < exp - dry_days:
            return None
        if d < exp:
            return 2
        last = exp
        exp += cycle_days
    while d >= exp:
        last = exp
        exp += cycle_days
    if d < last:
        return 2 if d >= last - dry_days else None
    if d >= exp - dry_days:
        return 2
    return 0 if (d - last) < high_lactation_days else 1


def calc(
    settings: dict[str, Any],
    cows: list[dict[str, Any]],
    calves: list[dict[str, Any]],
    rations: list[list[float]],
    limits: dict[int, dict[int, float]],
    feeds_count: int,
    ref_override: int | None = None,
    horizon_override: int | None = None,
) -> dict[str, Any]:
    ref = ref_override if ref_override is not None else (parse_day(settings.get("ref_date")) or parse_day(date.today()))
    assert ref is not None
    horizon = max(1, int(horizon_override if horizon_override is not None else (settings.get("horizon_days") or 365)))
    gestation = int(settings.get("gestation") or 283)
    dry_days = int(settings.get("dry_days") or 60)
    high_days = int(settings.get("high_lactation_days") or 140)
    cycle_days = int(settings.get("cycle_days") or 365)
    forecast_births = bool(int(settings.get("forecast_births") if settings.get("forecast_births") is not None else 1))
    keep_pct = float(settings.get("calves_kept_pct") if settings.get("calves_kept_pct") is not None else 100.0)

    need = [[0.0] * feeds_count for _ in range(9)]
    cons = [[0.0] * horizon for _ in range(feeds_count)]
    heads = [0.0] * 9
    h0 = [0.0] * 9
    hd = [[0.0] * horizon for _ in range(9)]

    ks = [kc(c, gestation, cycle_days) for c in cows]
    # Group identical cow (last, exp) pairs for O(unique_states * H) performance
    grouped_cows: dict[tuple[int | None, int | None], float] = defaultdict(float)
    for k in ks:
        grouped_cows[(k["last"], k["exp"])] += k["n"]

    co: list[dict[str, Any]] = []
    for x in calves:
        b = parse_day(x.get("birth_date"))
        if b is not None:
            co.append({"b": b, "n": float(x.get("count") or 0)})

    if forecast_births:
        for k in ks:
            if k["last"] is not None and ref <= k["last"] < ref + horizon:
                co.append({"b": k["last"], "n": k["n"] * keep_pct / 100.0})
            if k["exp"] is not None:
                e = k["exp"]
                while e < ref + horizon:
                    if e >= ref:
                        co.append({"b": e, "n": k["n"] * keep_pct / 100.0})
                    e += cycle_days

    grouped_calves: dict[int, float] = defaultdict(float)
    for x in co:
        if x["n"]:
            grouped_calves[x["b"]] += x["n"]

    cow_list = [{"last": k[0], "exp": k[1], "n": n} for k, n in grouped_cows.items()]
    calf_list = list(grouped_calves.items())

    # Pre-extract non-zero ration entries per phase for speed
    nonzero_rations = [
        [(f, q, (limits.get(p) or {}).get(f)) for f, q in enumerate(rations[p]) if q > 0]
        for p in range(9)
    ]

    for t in range(horizon):
        d = ref + t
        cnt = [0.0, 0.0, 0.0]
        for gk in cow_list:
            s = stage(gk, d, dry_days, high_days, cycle_days)
            if s is not None:
                cnt[s] += gk["n"]
        for p in range(3):
            cp_cnt = cnt[p]
            heads[p] += cp_cnt
            hd[p][t] += cp_cnt
            if t == 0:
                h0[p] = cp_cnt
            if cp_cnt:
                for f, q, _lim in nonzero_rations[p]:
                    amt = q * cp_cnt
                    need[p][f] += amt
                    cons[f][t] += amt

        for b, x_n in calf_list:
            age = d - b
            if age < 0 or age >= 600:
                continue
            c = calf_phase_idx(age)
            p = 3 + c
            heads[p] += x_n
            hd[p][t] += x_n
            if t == 0:
                h0[p] += x_n
            age_in_band = age - CALF_BAND_START_DAYS[c]
            for f, q, lim in nonzero_rations[p]:
                if lim is None or age_in_band < lim:
                    amt = q * x_n
                    need[p][f] += amt
                    cons[f][t] += amt

    tot = [sum(need[p][f] for p in range(9)) for f in range(feeds_count)]
    return {
        "ref": ref,
        "H": horizon,
        "need": need,
        "cons": cons,
        "heads": heads,
        "hd": hd,
        "h0": h0,
        "tot": tot,
        "ks": ks,
        "co": co,
    }


# ----------------------------------------------------------- fodder plots & od
def farm(
    settings: dict[str, Any],
    plots: list[dict[str, Any]],
    feeds_count: int,
    ref_day: int,
    horizon: int,
) -> dict[str, Any]:
    pa = [[0.0] * horizon for _ in range(feeds_count)]
    pt = [0.0] * feeds_count
    pr = [{"mb": 0.0, "ms": 0.0} for _ in range(feeds_count)]
    for p in plots:
        hv = parse_day(p.get("harvest_date"))
        f = int(p.get("crop_feed_idx") or 0)
        loss = float(p.get("storage_loss_pct") or 0.0)
        l_factor = 1.0 - loss / 100.0
        ha = float(p.get("area_ha") or 0.0)
        mb = ha * float(p.get("yield_fresh_t_ha") or 0.0) * 1000.0 * l_factor
        ms = ha * float(p.get("yield_dm_t_ha") or 0.0) * 1000.0 * l_factor
        if hv is not None and ref_day <= hv < ref_day + horizon and 0 <= f < feeds_count:
            pa[f][hv - ref_day] += mb
            pt[f] += mb
            pr[f]["mb"] += mb
            pr[f]["ms"] += ms
    return {"pa": pa, "pt": pt, "pr": pr}


def od(
    feed_idx: int,
    stock_units: float,
    kg_per_unit: float,
    pa_row: list[float],
    cons_row: list[float],
    horizon: int,
) -> int | None:
    s = float(stock_units) * float(kg_per_unit)
    c = 0.0
    for t in range(horizon):
        s += pa_row[t]
        c += cons_row[t]
        if c > s:
            return t
    return None


def ya(feed_idx: int, plots: list[dict[str, Any]]) -> float | None:
    matching = [
        p for p in plots
        if int(p.get("crop_feed_idx") or -1) == feed_idx
        and float(p.get("area_ha") or 0) > 0
        and float(p.get("yield_fresh_t_ha") or 0) > 0
    ]
    if not matching:
        return None
    total_ha = sum(float(p.get("area_ha") or 0) for p in matching)
    if total_ha <= 0:
        return None
    total_kg = sum(
        float(p.get("area_ha") or 0) * float(p.get("yield_fresh_t_ha") or 0) * 1000.0
        * (1.0 - float(p.get("storage_loss_pct") or 0) / 100.0)
        for p in matching
    )
    return total_kg / total_ha


# ------------------------------------------------------------------- suppliers
def sup_calc(
    feeds: list[dict[str, Any]],
    tot: list[float],
    pt: list[float],
    suppliers: list[dict[str, Any]],
    supply_lines: list[dict[str, Any]],
    lang: str = "ar",
) -> dict[str, Any]:
    sup_map: dict[int, dict[str, Any]] = {}
    for s in suppliers:
        sid = int(s["id"])
        sup_map[sid] = {
            "id": sid,
            "name": s.get("name") or "",
            "fe": [],
            "_fe_set": set(),
            "val": 0.0,
            "dv": 0.0,
            "paid": 0.0,
            "bal": 0.0,
            "due": None,
        }
    fd: dict[int, dict[str, float]] = {}
    for i, f in enumerate(feeds):
        if i != MILK_FEED_IDX:
            stock_kg = float(f.get("stock_units") or 0) * float(f.get("kg_per_unit") or 1)
            need_kg = max(0.0, tot[i] - stock_kg - (pt[i] or 0.0))
            fd[i] = {"need": need_kg, "pct": 0.0}

    lines_out: list[dict[str, Any]] = []
    tv = 0.0
    sup_by_id = {int(s["id"]): s for s in suppliers}

    for k, line in enumerate(supply_lines):
        i = int(line.get("feed_idx") or 0)
        x = fd.get(i)
        if x is None:
            continue
        pct = float(line.get("share_pct") or 0)
        pr = float(line.get("agreed_price_per_kg") or 0)
        al = x["need"] * pct / 100.0
        val = al * pr
        kg_u = float(feeds[i].get("kg_per_unit") or 1)
        dl = float(line.get("delivered_units") or 0) * kg_u
        dv = dl * pr
        paid = float(line.get("paid_amount") or 0)
        bal = dv - paid
        dd = parse_day(line.get("delivery_date"))
        sid = int(line.get("supplier_id") or 0)
        sp = sup_by_id.get(sid)
        term = int((sp or {}).get("payment_term_days") or 0)
        due = (dd + term) if dd is not None else None

        x["pct"] += pct
        acc = sup_map.get(sid)
        if acc is not None:
            fname = feed_name(feeds[i], lang)
            if fname not in acc["_fe_set"]:
                acc["_fe_set"].add(fname)
                acc["fe"].append(fname)
            acc["val"] += val
            acc["dv"] += dv
            acc["paid"] += paid
            acc["bal"] += bal
            if bal > 0 and due is not None and (acc["due"] is None or due < acc["due"]):
                acc["due"] = due
        tv += val
        lines_out.append({
            "k": k,
            "id": line.get("id"),
            "i": i,
            "supplier_id": sid,
            "al": al,
            "val": val,
            "dl": dl,
            "dv": dv,
            "paid": paid,
            "bal": bal,
            "due": due,
            "due_iso": iso_day(due),
            "pend": al - dl,
        })

    un: list[dict[str, Any]] = []
    for i in range(len(feeds)):
        x = fd.get(i)
        if x and x["need"] > 0 and x["pct"] < 99.9:
            un.append({"i": i, "pct": x["pct"], "rest": x["need"] * (100.0 - x["pct"]) / 100.0})

    for acc in sup_map.values():
        acc.pop("_fe_set", None)
        acc["due_iso"] = iso_day(acc["due"])

    return {"sup": sup_map, "fd": fd, "lines": lines_out, "tv": tv, "un": un}


# ----------------------------------------------------------------- calf model
def cmodel(
    settings: dict[str, Any],
    rations: list[list[float]],
    limits: dict[int, dict[int, float]],
    feeds: list[dict[str, Any]],
) -> dict[str, Any]:
    w0 = float(settings.get("birth_weight") if settings.get("birth_weight") is not None else 40.0)
    gm = [float(x) for x in (settings.get("calf_gmq_target_g") or [750, 800, 850, 900, 900, 900])]
    prices = [float(f.get("price_per_kg") or 0) for f in feeds]
    n_f = len(feeds)

    cum = [0.0] * 601
    w = [0.0] * 601
    w[0] = w0
    for a in range(600):
        c = calf_phase_idx(a)
        p = 3 + c
        lim_map = limits.get(p) or {}
        d_cost = 0.0
        for f in range(n_f):
            q = rations[p][f]
            if q > 0:
                lim = lim_map.get(f)
                if lim is None or (a - CALF_BAND_START_DAYS[c]) < lim:
                    d_cost += q * prices[f]
        cum[a + 1] = cum[a] + d_cost
        w[a + 1] = w[a] + gm[c] / 1000.0
    return {"cum": cum, "W": w}


def split_costs(need: list[list[float]], feeds: list[dict[str, Any]]) -> dict[str, Any]:
    prices = [float(f.get("price_per_kg") or 0) for f in feeds]
    cc = [sum(q * prices[f] for f, q in enumerate(need[p])) for p in range(9)]
    cow = sum(cc[:3])
    calf = sum(cc[3:9])
    return {"cc": cc, "cow": cow, "calf": calf}


def sc_rows(settings: dict[str, Any], cmd: dict[str, Any], lang: str = "ar") -> list[dict[str, Any]]:
    cum = cmd["cum"]
    w = cmd["W"]
    pp = [float(x) for x in (settings.get("calf_sale_price_per_kg") or [750, 750, 720, 700, 680, 650])]
    oh = float(settings.get("overhead_per_head_day") if settings.get("overhead_per_head_day") is not None else 30.0)
    pb = float(settings.get("birth_sale_price") if settings.get("birth_sale_price") is not None else 15000.0)
    w0 = float(settings.get("birth_weight") if settings.get("birth_weight") is not None else 40.0)
    wa = int(settings.get("weaning_age_days") or 90)

    if lang == "fr":
        stages = [
            (0, "À la naissance"),
            (wa, "Au sevrage"),
            (180, "À 6 mois"),
            (270, "À 9 mois"),
        ]
    else:
        stages = [
            (0, "عند الولادة"),
            (wa, "عند الفطام"),
            (180, "عند 6 أشهر"),
            (270, "عند 9 أشهر"),
        ]
    rows: list[dict[str, Any]] = []
    for a, lab in stages:
        a_clamped = min(max(0, a), 599)
        p = pp[calf_phase_idx(a_clamped - 1)] if a_clamped > 0 else 0.0
        rev = (w[a_clamped] * p) if a_clamped > 0 else pb
        feed = cum[a_clamped]
        oh_cost = oh * a_clamped
        net = rev - feed - oh_cost
        rows.append({
            "a": a_clamped,
            "lab": lab,
            "w": w[a_clamped],
            "p": p,
            "rev": rev,
            "feed": feed,
            "oh": oh_cost,
            "net": net,
            "vs": net - pb,
            "nd": (net / a_clamped) if a_clamped else None,
            "ckg": (feed / (w[a_clamped] - w0)) if (a_clamped and w[a_clamped] > w0) else None,
        })
    return rows


def calfs(
    settings: dict[str, Any],
    feeds: list[dict[str, Any]],
    calc_res: dict[str, Any],
    calves: list[dict[str, Any]],
    cmd: dict[str, Any],
    lang: str = "ar",
) -> dict[str, Any]:
    ref = calc_res["ref"]
    cum = cmd["cum"]
    w = cmd["W"]
    pp = [float(x) for x in (settings.get("calf_sale_price_per_kg") or [750, 750, 720, 700, 680, 650])]
    gm = [float(x) for x in (settings.get("calf_gmq_target_g") or [750, 800, 850, 900, 900, 900])]
    w0 = float(settings.get("birth_weight") if settings.get("birth_weight") is not None else 40.0)
    oh = float(settings.get("overhead_per_head_day") if settings.get("overhead_per_head_day") is not None else 30.0)
    tw = float(settings.get("target_sale_weight") if settings.get("target_sale_weight") is not None else 350.0)
    pb = float(settings.get("birth_sale_price") if settings.get("birth_sale_price") is not None else 15000.0)

    ce: list[dict[str, Any]] = []
    for c in calves:
        b = parse_day(c.get("birth_date"))
        n = float(c.get("count") or 0)
        if b is None:
            continue
        a = ref - b
        if a < 0 or a >= 600:
            continue
        cw_raw = c.get("measured_weight")
        cw = float(cw_raw) if (cw_raw not in (None, "") and float(cw_raw) > 0) else None
        weight = cw if cw is not None else w[a]
        gain = weight - w0
        gmq = (gain / a * 1000.0) if a > 0 else None
        gm_t = ((w[a] - w0) / a * 1000.0) if a > 0 else None

        def wp(x: int) -> float:
            return weight + w[x] - w[a]

        def mg(x: int) -> float:
            return (wp(x) - w0) * pp[calf_phase_idx(min(x, 599))] - cum[x] - oh * x

        xt = 599
        if tw > 0:
            xt = a
            while xt < 599 and wp(xt) < tw:
                xt += 1
        best = a
        bm = mg(a)
        for x in range(a + 1, xt + 1):
            m = mg(x)
            if m > bm:
                bm = m
                best = x

        ce.append({
            "id": c.get("label") or "",
            "n": n,
            "sx": "F" if str(c.get("sex") or "").upper().startswith("F") else "M",
            "a": a,
            "cw": cw,
            "w": weight,
            "gain": gain,
            "cost": cum[a],
            "gmq": gmq,
            "gmT": gm_t,
            "ckg": (cum[a] / gain) if gain > 0 else None,
            "mNow": mg(a),
            "best": best,
            "d": best - a,
            "wS": wp(best),
            "mS": bm,
            "date": iso_day(ref + best - a),
        })

    sr = sc_rows(settings, cmd, lang=lang)
    best_sc_net = max(sr, key=lambda r: r["net"])["a"] if sr else None

    sc2_rows: list[dict[str, Any]] = []
    for e in ce:
        if e["sx"] != "M":
            continue
        rs: list[float | None] = []
        for r_sc in sr:
            x = r_sc["a"]
            if x < e["a"]:
                rs.append(None)
            else:
                rev = ((e["w"] + w[x] - w[e["a"]]) * pp[calf_phase_idx(x - 1)]) if x > 0 else pb
                rs.append(rev - cum[x] - oh * x)
        bi = -1
        for idx, val in enumerate(rs):
            if val is not None and (bi < 0 or val > rs[bi]):  # type: ignore[operator]
                bi = idx
        sc2_rows.append({
            "id": e["id"],
            "n": e["n"],
            "a": e["a"],
            "options": [
                {"a": sr[idx]["a"], "lab": sr[idx]["lab"], "per_head": val, "cohort_total": (val * e["n"]) if val is not None else None}
                for idx, val in enumerate(rs)
            ],
            "best_idx": bi,
            "best_label": sr[bi]["lab"] if bi >= 0 else None,
        })

    cg_rows: list[dict[str, Any]] = []
    for a in (0, 90, 180, 270, 420, 510, 599):
        c = calf_phase_idx(a)
        g = w[a] - w0
        cg_rows.append({
            "age_days": a,
            "age_months": round(a / 30.4),
            "weight": w[a],
            "cum_cost": cum[a],
            "cost_per_kg": (cum[a] / g) if g > 0 else None,
            "marginal_day_cost": cum[a + 1] - cum[a],
            "daily_growth_value": (gm[c] / 1000.0) * pp[c],
            "margin_at_age": g * pp[c] - cum[a] - oh * a,
        })

    sp = split_costs(calc_res["need"], feeds)
    return {
        "ce": ce,
        "sc_rows": sr,
        "sc_best_age": best_sc_net,
        "sc2_rows": sc2_rows,
        "cg_rows": cg_rows,
        "split": sp,
    }


# --------------------------------------------------------------- milk & actual
def milk_balance(
    settings: dict[str, Any],
    feeds: list[dict[str, Any]],
    calc_res: dict[str, Any],
) -> dict[str, Any]:
    hd = calc_res["hd"]
    horizon = calc_res["H"]
    tot = calc_res["tot"]
    yh = float(settings.get("milk_yield_high") if settings.get("milk_yield_high") is not None else 28.0)
    yd = float(settings.get("milk_yield_decl") if settings.get("milk_yield_decl") is not None else 18.0)
    mp = float(settings.get("milk_ref_price") if settings.get("milk_ref_price") is not None else 65.0)
    mq = float(settings.get("milk_actual_period_l") or 0.0)

    pr = sum(hd[0][t] * yh + hd[1][t] * yd for t in range(horizon))
    fc = sum(q * float(feeds[i].get("price_per_kg") or 0) for i, q in enumerate(tot) if i != MILK_FEED_IDX)
    ac = sum(
        float(feeds[i].get("actual_consumed_units") or 0)
        * float(feeds[i].get("kg_per_unit") or 1)
        * float(feeds[i].get("price_per_kg") or 0)
        for i in range(len(feeds)) if i != MILK_FEED_IDX
    )

    def mk(p: float, cv: float, c: float) -> dict[str, Any]:
        v = p * mp
        b = v - c
        return {
            "p": p,
            "cvl": cv,
            "sold": p - cv,
            "v": v,
            "c": c,
            "b": b,
            "cl": (c / p) if p > 0 else None,
            "m": (b / p) if p > 0 else None,
        }

    m1 = mk(pr, tot[MILK_FEED_IDX], fc)
    act_milk_l = float(feeds[MILK_FEED_IDX].get("actual_consumed_units") or 0) * float(feeds[MILK_FEED_IDX].get("kg_per_unit") or 1)
    m2 = mk(mq, act_milk_l, ac) if mq > 0 else None
    return {"m1": m1, "m2": m2}


def actual_comparison(
    settings: dict[str, Any],
    feeds: list[dict[str, Any]],
    calc_res: dict[str, Any],
    rations: list[list[float]],
    limits: dict[int, dict[int, float]],
    cows: list[dict[str, Any]],
    calves: list[dict[str, Any]],
    lang: str = "ar",
) -> dict[str, Any]:
    d0 = parse_day(settings.get("actual_period_start"))
    d1 = parse_day(settings.get("actual_period_end"))
    n = (d1 - d0 + 1) if (d0 is not None and d1 is not None) else 0
    if n < 1:
        return {"days": max(0, n), "rows": []}

    th_threshold = float(settings.get("deviation_threshold_pct") if settings.get("deviation_threshold_pct") is not None else 10.0)
    t_calc = calc(settings, cows, calves, rations, limits, len(feeds), ref_override=d0, horizon_override=n)
    rows: list[dict[str, Any]] = []
    for i, f in enumerate(feeds):
        th = t_calc["tot"][i]
        ac = float(f.get("actual_consumed_units") or 0) * float(f.get("kg_per_unit") or 1)
        if th <= 0 and ac <= 0:
            continue
        dv = ac - th
        p = (dv / th * 100.0) if th > 0 else None
        bad = (p is None) or (abs(p) > th_threshold)
        status = "not_recorded" if ac == 0 else ("over" if (bad and dv > 0) else ("under" if bad else "ok"))
        rows.append({
            "i": i,
            "name": feed_name(f, lang),
            "unit": feed_unit(f, lang),
            "th": th,
            "ac": ac,
            "dv": dv,
            "p": p,
            "bad": bad,
            "status": status,
            "annual_actual": ac / n * 365.0,
            "annual_theoretical": calc_res["tot"][i] * 365.0 / calc_res["H"],
        })
    return {"days": n, "rows": rows}


# ----------------------------------------------------------- monthly & DM views
def monthly_table(calc_res: dict[str, Any], feeds: list[dict[str, Any]]) -> dict[str, Any]:
    cons = calc_res["cons"]
    hd = calc_res["hd"]
    ref = calc_res["ref"]
    horizon = calc_res["H"]
    months: dict[str, list[int]] = {}
    for t in range(horizon):
        ym = (iso_day(ref + t) or "")[:7]
        months.setdefault(ym, []).append(t)

    fs = [i for i in range(len(feeds)) if calc_res["tot"][i] > 0]
    rows: list[dict[str, Any]] = []
    for ym, ts in months.items():
        kg = [sum(cons[i][t] for t in ts) for i in fs]
        cw = sum(sum(hd[p][t] for p in range(3)) for t in ts) / len(ts)
        cf = sum(sum(hd[p][t] for p in range(3, 9)) for t in ts) / len(ts)
        cost = sum(kg[j] * float(feeds[i].get("price_per_kg") or 0) for j, i in enumerate(fs))
        rows.append({"month": ym, "cw": cw, "cf": cf, "kg": kg, "cost": cost})
    max_cost = max((r["cost"] for r in rows), default=1.0) or 1.0
    return {"feed_indices": fs, "rows": rows, "max_cost": max_cost}


def dm_table(
    feeds: list[dict[str, Any]],
    calc_res: dict[str, Any],
    farm_res: dict[str, Any],
    plots: list[dict[str, Any]],
    lang: str = "ar",
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    pr = farm_res["pr"]
    pt = farm_res["pt"]
    for i, f in enumerate(feeds):
        if calc_res["tot"][i] <= 0 and pr[i]["mb"] <= 0:
            continue
        dm_pct = float(f.get("dry_matter_pct") or 0)
        k = dm_pct / 100.0
        nmb = calc_res["tot"][i] / 1000.0
        nms = nmb * k
        stock_kg = float(f.get("stock_units") or 0) * float(f.get("kg_per_unit") or 1)
        sms = stock_kg * k / 1000.0
        pmb = pr[i]["mb"] / 1000.0
        pms = pr[i]["ms"] / 1000.0
        bal = sms + pms - nms
        cv = ((sms + pms) / nms * 100.0) if nms > 0 else None
        deficit_kg = max(0.0, calc_res["tot"][i] - stock_kg - pt[i])
        y = ya(i, plots)
        extra_ha = (deficit_kg / y) if (deficit_kg > 0 and y) else (None if deficit_kg > 0 else 0.0)
        rows.append({
            "i": i,
            "name": feed_name(f, lang),
            "need_fresh_t": nmb,
            "dm_pct": dm_pct,
            "need_dm_t": nms,
            "stock_dm_t": sms,
            "own_fresh_t": pmb,
            "own_dm_t": pms,
            "balance_dm_t": bal,
            "coverage_pct": cv,
            "extra_ha": extra_ha,
        })
    return rows


# --------------------------------------------------- alerts & recommendations
def build_alerts(
    settings: dict[str, Any],
    feeds: list[dict[str, Any]],
    calc_res: dict[str, Any],
    farm_res: dict[str, Any],
    runout_days: list[int | None],
    sup_res: dict[str, Any],
    calfs_res: dict[str, Any],
    milk_res: dict[str, Any],
    act_res: dict[str, Any],
    cows: list[dict[str, Any]],
    calves: list[dict[str, Any]],
    plots: list[dict[str, Any]],
    suppliers: list[dict[str, Any]],
    supply_lines: list[dict[str, Any]],
    lang: str = "ar",
) -> list[dict[str, str]]:
    alerts_list: list[dict[str, str]] = []
    is_fr = lang == "fr"
    ref = calc_res["ref"]
    ks = calc_res["ks"]
    w = int(settings.get("alert_days") or 30)
    cyc = int(settings.get("cycle_days") or 365)
    dry_days = int(settings.get("dry_days") or 60)
    sw = int(settings.get("sale_alert_days") or 15)
    pt = farm_res["pt"]
    pa = farm_res["pa"]

    for i, f in enumerate(feeds):
        if calc_res["tot"][i] <= 0 or i == MILK_FEED_IDX:
            continue
        o = runout_days[i]
        if o is not None:
            stock_kg = float(f.get("stock_units") or 0) * float(f.get("kg_per_unit") or 1)
            deficit = max(0.0, calc_res["tot"][i] - stock_kg - (pt[i] or 0.0))
            fname = feed_name(f, lang)
            msg = (
                f"{fname} : le stock couvre {o} j seulement (rupture le {iso_day(ref + o)}), déficit de {fm(deficit)} kg sur l'horizon"
                if is_fr else
                f"{fname}: المخزون يكفي {o} يوما فقط (ينفد في {iso_day(ref + o)})، والعجز خلال المدة {fm(deficit)} كغ"
            )
            alerts_list.append({
                "k": f"s{i}",
                "l": "ko" if o < w else "wa",
                "t": msg,
            })

    for m in act_res["rows"]:
        if m["ac"] > 0 and m["bad"]:
            p_str = "—" if m["p"] is None else f"{m['p']:.0f}"
            msg = (
                f"{m['name']} : écart entre consommation réelle et théorique de {p_str} %"
                if is_fr else
                f"{m['name']}: انحراف الاستهلاك الفعلي عن النظري {p_str}%"
            )
            alerts_list.append({
                "k": f"d{m['i']}",
                "l": "wa",
                "t": msg,
            })

    def short_list(arr: list[str]) -> str:
        if is_fr:
            return ", ".join(arr[:6]) + (f" et {len(arr) - 6} autre(s)" if len(arr) > 6 else "")
        return "، ".join(arr[:6]) + (f" و{len(arr) - 6} أخرى" if len(arr) > 6 else "")

    dry: list[str] = []
    cal: list[str] = []
    op: list[str] = []
    ms: list[str] = []
    for idx, c in enumerate(cows):
        k = ks[idx]
        cid = str(c.get("label") or f"V{idx + 1}")
        if k["exp"] is None:
            ms.append(cid)
            continue
        e = k["exp"]
        while e < ref:
            e += cyc
        if k["last"] is not None and ref <= k["last"] < ref + 14:
            cal.append(cid)
        elif ref <= e < ref + 14:
            cal.append(cid)
        if ref <= (e - dry_days) < ref + 14:
            dry.append(cid)
        if parse_day(c.get("ai_date")) is None and k["last"] is not None and (ref - k["last"]) > 90:
            op.append(cid)

    if cal:
        alerts_list.append({
            "k": "cal", "l": "wa",
            "t": f"Vêlages attendus sous 14 jours ({len(cal)}) : {short_list(cal)}" if is_fr else f"ولادات متوقعة خلال 14 يوما ({len(cal)}): {short_list(cal)}",
        })
    if dry:
        alerts_list.append({
            "k": "dry", "l": "wa",
            "t": f"Tarissements dus sous 14 jours ({len(dry)}) : {short_list(dry)}" if is_fr else f"تجفيف مستحق خلال 14 يوما ({len(dry)}): {short_list(dry)}",
        })
    if op:
        alerts_list.append({
            "k": "op", "l": "wa",
            "t": f"Vaches sans IA enregistrée > 90 j après vêlage ({len(op)}) : {short_list(op)}" if is_fr else f"أبقار بلا تلقيح مسجل بعد 90 يوما من الولادة ({len(op)}): {short_list(op)}",
        })
    if ms:
        alerts_list.append({
            "k": "ms", "l": "wa",
            "t": f"Données incomplètes (ni vêlage ni IA) : {short_list(ms)}" if is_fr else f"بيانات ناقصة (لا ولادة ولا تلقيح): {short_list(ms)}",
        })

    for c in calves:
        b = parse_day(c.get("birth_date"))
        if b is None:
            continue
        a = ref - b
        nxt = next((v for v in (90, 180, 270, 420, 510, 600) if v > a), None)
        if a >= 0 and nxt is not None and (nxt - a) <= 14:
            cid = str(c.get("label") or "")
            if is_fr:
                target_label = "Hors programme" if nxt == 600 else PHASE_LABELS_FR[3 + calf_phase_idx(nxt)]
                t_msg = f"Lot {cid} : passage vers « {target_label} » dans {nxt - a} j"
            else:
                target_label = "خارج البرنامج" if nxt == 600 else PHASE_LABELS_AR[3 + calf_phase_idx(nxt)]
                t_msg = f"دفعة {cid}: تنتقل إلى {target_label} خلال {nxt - a} يوما"
            alerts_list.append({"k": f"c{cid}{nxt}", "l": "ok", "t": t_msg})

    for e in calfs_res["ce"]:
        if e["sx"] != "M":
            continue
        if is_fr:
            nm = f"Lot mâles {e['id']} ({fm(e['n'])} tête(s), {e['a']} j, {e['w']:.0f} kg)"
            if e["d"] <= 0:
                alerts_list.append({
                    "k": f"sale{e['id']}", "l": "ko",
                    "t": f"{nm} : moment optimal de vente atteint (poids cible atteint ou marge en baisse) (marge {fm(e['mNow'])} DA/tête)",
                })
            elif e["d"] <= sw:
                alerts_list.append({
                    "k": f"sale{e['id']}", "l": "wa",
                    "t": f"{nm} : vente optimale proche dans {e['d']} j ({e['date']}), poids attendu {e['wS']:.0f} kg et marge {fm(e['mS'])} DA/tête",
                })
            elif e["d"] <= 60:
                alerts_list.append({
                    "k": f"sale{e['id']}", "l": "ok",
                    "t": f"{nm} : vente optimale dans {e['d']} j ({e['date']})",
                })
            if e["mNow"] < 0:
                ckg_str = "—" if e["ckg"] is None else f"{e['ckg']:.0f}"
                alerts_list.append({
                    "k": f"neg{e['id']}", "l": "ko",
                    "t": f"{nm} : marge alimentaire négative ({fm(e['mNow'])} DA/tête) ; coût/kg gagné {ckg_str} DA",
                })
        else:
            nm = f"دفعة الذكور {e['id']} ({fm(e['n'])} رأسا، {e['a']} يوما، {e['w']:.0f} كغ)"
            if e["d"] <= 0:
                alerts_list.append({
                    "k": f"sale{e['id']}",
                    "l": "ko",
                    "t": f"{nm}: حان وقت البيع (بلغ الوزن المستهدف أو لم يعد الهامش يزيد) (هامش الرأس {fm(e['mNow'])} دج)",
                })
            elif e["d"] <= sw:
                alerts_list.append({
                    "k": f"sale{e['id']}",
                    "l": "wa",
                    "t": f"{nm}: يقترب موعد البيع الأمثل بعد {e['d']} يوما ({e['date']}) بوزن متوقع {e['wS']:.0f} كغ وهامش {fm(e['mS'])} دج للرأس",
                })
            elif e["d"] <= 60:
                alerts_list.append({
                    "k": f"sale{e['id']}",
                    "l": "ok",
                    "t": f"{nm}: البيع الأمثل بعد {e['d']} يوما ({e['date']})",
                })
            if e["mNow"] < 0:
                ckg_str = "—" if e["ckg"] is None else f"{e['ckg']:.0f}"
                alerts_list.append({
                    "k": f"neg{e['id']}",
                    "l": "ko",
                    "t": f"{nm}: هامش التغذية سلبي ({fm(e['mNow'])} دج للرأس)؛ تكلفة الكغ المكتسب {ckg_str} دج",
                })

    for e in calfs_res["ce"]:
        if e["cw"] and e["gmq"] is not None and e["gmT"] is not None and e["gmq"] < e["gmT"] * 0.85:
            alerts_list.append({
                "k": f"gm{e['id']}",
                "l": "wa",
                "t": (
                    f"Retard de croissance lot {e['id']} : GMQ réel {fm(e['gmq'])} g/j vs {fm(e['gmT'])} g/j cible"
                    if is_fr else
                    f"تأخر نمو الدفعة {e['id']}: GMQ فعلي {fm(e['gmq'])} غ/يوم مقابل {fm(e['gmT'])} غ/يوم مستهدف"
                ),
            })

    for p in plots:
        hv = parse_day(p.get("harvest_date"))
        sw_d = parse_day(p.get("sowing_date"))
        if hv is None:
            continue
        d_diff = hv - ref
        f_idx = int(p.get("crop_feed_idx") or 0)
        f_name = feed_name(feeds[f_idx], lang) if 0 <= f_idx < len(feeds) else ""
        nm = f"{p.get('label') or ''} ({f_name})"
        mb_val = float(p.get("yield_fresh_t_ha") or 0)
        ms_val = float(p.get("yield_dm_t_ha") or 0)
        ha_val = float(p.get("area_ha") or 0)
        loss_val = float(p.get("storage_loss_pct") or 0)
        pr_net = ha_val * mb_val * (1.0 - loss_val / 100.0)
        pid = str(p.get("label") or "")
        if 0 <= d_diff <= 30:
            alerts_list.append({
                "k": f"h{pid}",
                "l": "ok",
                "t": (
                    f"Récolte {nm} dans {d_diff} j ({p.get('harvest_date')}) : production nette attendue {pr_net:.1f} t brut"
                    if is_fr else
                    f"حصاد {nm} بعد {d_diff} يوما ({p.get('harvest_date')}): إنتاج صافي متوقع {pr_net:.1f} طن مادة خام"
                ),
            })
        if sw_d is not None and sw_d >= ref and (sw_d - ref) <= 14:
            alerts_list.append({
                "k": f"z{pid}",
                "l": "ok",
                "t": (
                    f"Semis {nm} prévu dans {sw_d - ref} j ({p.get('sowing_date')})"
                    if is_fr else
                    f"موعد زراعة {nm} خلال {sw_d - ref} يوما ({p.get('sowing_date')})"
                ),
            })
        if d_diff >= 0 and not (mb_val > 0):
            alerts_list.append({
                "k": f"y{pid}",
                "l": "wa",
                "t": (
                    f"Rendement non saisi pour {nm} : sa production n'est pas intégrée au stock"
                    if is_fr else
                    f"لم يُدخل مردود {nm}: لا يُحتسب إنتاجها في المخزون"
                ),
            })
        if ms_val > mb_val and mb_val > 0:
            alerts_list.append({
                "k": f"m{pid}",
                "l": "wa",
                "t": (
                    f"{nm} : rendement MS supérieur au brut, vérifiez la saisie"
                    if is_fr else
                    f"{nm}: مردود المادة الجافة أكبر من الخام، راجع الإدخال"
                ),
            })

    for i, f in enumerate(feeds):
        fname = feed_name(f, lang)
        if pt[i] > 0 and calc_res["tot"][i] > 0:
            pct_cov = pt[i] / calc_res["tot"][i] * 100.0
            alerts_list.append({
                "k": f"own{i}",
                "l": "ok" if pt[i] >= calc_res["tot"][i] else "wa",
                "t": (
                    f"{fname} : l'autoproduction attendue couvre {pct_cov:.0f} % du besoin sur la période"
                    if is_fr else
                    f"{fname}: الإنتاج الذاتي المتوقع يغطي {pct_cov:.0f}% من الاحتياج خلال المدة"
                ),
            })
        o = runout_days[i]
        fa = next((idx for idx, x in enumerate(pa[i]) if x > 0), -1)
        if o is not None and fa >= 0 and o < fa:
            alerts_list.append({
                "k": f"gap{i}",
                "l": "ko",
                "t": (
                    f"{fname} : rupture dans {o} j, soit {fa - o} j avant la récolte — prévoir un achat relais"
                    if is_fr else
                    f"{fname}: ينفد المخزون بعد {o} يوما، قبل الحصاد المتوقع بـ {fa - o} يوما — فجوة تحتاج شراء مؤقتا"
                ),
            })

    for sid, a in sup_res["sup"].items():
        if a["bal"] > 0:
            due = a["due"]
            lv = "ko" if (due is not None and due < ref) else ("wa" if (due is not None and due - ref <= 7) else "ok")
            due_part = ""
            if due is not None:
                if is_fr:
                    late_part = f" (en retard de {ref - due} j)" if due < ref else ""
                    due_part = f" — échéance {iso_day(due)}{late_part}"
                else:
                    late_part = f" (متأخر {ref - due} يوما)" if due < ref else ""
                    due_part = f" — الاستحقاق {iso_day(due)}{late_part}"
            alerts_list.append({
                "k": f"sb{sid}",
                "l": lv,
                "t": (
                    f"Fournisseur {a['name']} : solde dû {fm(a['bal'])} DA{due_part}"
                    if is_fr else
                    f"المورد {a['name']}: رصيد مستحق {fm(a['bal'])} دج{due_part}"
                ),
            })

    for u in sup_res["un"]:
        f = feeds[u["i"]]
        kg_u = float(f.get("kg_per_unit") or 1)
        fname = feed_name(f, lang)
        funit = feed_unit(f, lang)
        alerts_list.append({
            "k": f"un{u['i']}",
            "l": "wa",
            "t": (
                f"{fname} : seulement {u['pct']:.0f} % du besoin d'achat réparti entre fournisseurs (non affecté : {fm(u['rest'] / kg_u)} {funit})"
                if is_fr else
                f"{fname}: {u['pct']:.0f}% فقط من احتياج الشراء موزّع على الموردين (غير موزّع {fm(u['rest'] / kg_u)} {funit})"
            ),
        })

    sup_name_by_id = {int(s["id"]): s.get("name") or "—" for s in suppliers}
    for ln in sup_res["lines"]:
        o = runout_days[ln["i"]]
        if ln["pend"] > 0 and o is not None and o <= w:
            sp_name = sup_name_by_id.get(ln["supplier_id"], "—")
            f = feeds[ln["i"]]
            kg_u = float(f.get("kg_per_unit") or 1)
            fname = feed_name(f, lang)
            funit = feed_unit(f, lang)
            alerts_list.append({
                "k": f"ord{ln['k']}",
                "l": "ko" if o <= 7 else "wa",
                "t": (
                    f"Commander chez {sp_name} {fm(ln['pend'] / kg_u)} {funit} de {fname} avant le {iso_day(ref + o)}"
                    if is_fr else
                    f"اطلب من المورد {sp_name} {fm(ln['pend'] / kg_u)} {funit} من {fname} قبل {iso_day(ref + o)}"
                ),
            })

    milk_labels = (
        ((milk_res["m1"], "Bilan laitier (théorique)", "mb"), (milk_res["m2"], "Bilan laitier (réel)", "mba"))
        if is_fr else
        ((milk_res["m1"], "ميزان إنتاج الحليب (نظري)", "mb"), (milk_res["m2"], "ميزان إنتاج الحليب (فعلي)", "mba"))
    )
    for m_obj, label, key in milk_labels:
        if not m_obj or m_obj["p"] <= 0:
            continue
        margin_str = "0.0" if m_obj["m"] is None else f"{m_obj['m']:.1f}"
        if is_fr:
            status_str = "Rentable — solde positif" if m_obj["b"] >= 0 else "Déficitaire — solde négatif"
            t_msg = f"{label} : {status_str} {fm(abs(m_obj['b']))} DA (production {fm(m_obj['v'])} vs coût alimentaire {fm(m_obj['c'])}, marge {margin_str} DA/L)"
        else:
            status_str = "مربح — ميزان إيجابي" if m_obj["b"] >= 0 else "عجز — ميزان سلبي"
            t_msg = f"{label}: {status_str} {fm(abs(m_obj['b']))} دج (قيمة الإنتاج {fm(m_obj['v'])} مقابل تكلفة تغذية {fm(m_obj['c'])}، هامش {margin_str} دج/لتر)"
        alerts_list.append({
            "k": key,
            "l": "ok" if m_obj["b"] >= 0 else "ko",
            "t": t_msg,
        })

    order_rank = {"ko": 0, "wa": 1, "ok": 2}
    alerts_list.sort(key=lambda a: order_rank.get(a["l"], 3))
    return alerts_list


def build_recommendations(
    settings: dict[str, Any],
    feeds: list[dict[str, Any]],
    calc_res: dict[str, Any],
    farm_res: dict[str, Any],
    runout_days: list[int | None],
    sup_res: dict[str, Any],
    calfs_res: dict[str, Any],
    milk_res: dict[str, Any],
    act_res: dict[str, Any],
    alerts_visible: list[dict[str, str]],
    plots: list[dict[str, Any]],
    lang: str = "ar",
) -> list[dict[str, str]]:
    is_fr = lang == "fr"
    tot = calc_res["tot"]
    ref = calc_res["ref"]
    pt = farm_res["pt"]
    pa = farm_res["pa"]
    w = int(settings.get("alert_days") or 30)
    sw = int(settings.get("sale_alert_days") or 15)
    mp = float(settings.get("milk_ref_price") or 65.0)
    alert_keys = {a["k"] for a in alerts_visible}

    def feed_cost(i: int) -> float:
        return tot[i] * float(feeds[i].get("price_per_kg") or 0)

    total_cost = sum(feed_cost(i) for i in range(len(feeds)))
    rows = [i for i in range(len(feeds)) if i != MILK_FEED_IDX and tot[i] > 0]

    def nb(i: int) -> int:
        stock_kg = float(feeds[i].get("stock_units") or 0) * float(feeds[i].get("kg_per_unit") or 1)
        kg_u = float(feeds[i].get("kg_per_unit") or 1)
        return max(0, math.ceil((tot[i] - (pt[i] or 0.0) - stock_kg) / kg_u))

    recs: list[dict[str, str]] = []
    sep = ", " if is_fr else "، "

    df = sorted([i for i in rows if runout_days[i] is not None], key=lambda i: runout_days[i])  # type: ignore[arg-type, return-value]
    u = [i for i in df if (runout_days[i] or 0) < w]
    if df:
        urgent_txt = ""
        if u:
            items = sep.join(f"{feed_name(feeds[i], lang)} ({fm(nb(i))} {feed_unit(feeds[i], lang)})" for i in u)
            urgent_txt = (
                f"Achetez en priorité {items} (rupture avant {w} j) ; "
                if is_fr else
                f"ابدأ بشراء {items} فورا لأنها تنفد قبل {w} يوما؛ "
            )
        sched = sep.join(f"{feed_name(feeds[i], lang)} {iso_day(ref + (runout_days[i] or 0))}" for i in df[:4])
        recs.append({
            "title": "Stocks" if is_fr else "المخزون",
            "body": (
                f"{urgent_txt}planifiez ensuite les autres achats selon les dates de rupture ({sched}). Pistes : contrats à terme avec les fournisseurs pour figer les prix, livraisons échelonnées pour alléger la trésorerie et limiter les pertes, et autoproduction d'ensilage, foin et paille."
                if is_fr else
                f"{urgent_txt}ثم جدول بقية المشتريات حسب تاريخ النفاد ({sched}). حلول ممكنة: التعاقد المسبق مع الموردين لتثبيت السعر، تقسيط التسليم لتخفيف التمويل وتقليل التلف، وإنتاج جزء من السيلاج والتبن والفصة في المزرعة."
            ),
        })
    else:
        recs.append({
            "title": "Stocks" if is_fr else "المخزون",
            "body": (
                f"Le stock enregistré couvre le besoin ; maintenez un stock de sécurité d'au moins {w} j et poursuivez l'inventaire régulier."
                if is_fr else
                f"المخزون المسجل يغطي الاحتياج؛ حافظ على احتياطي أمان لا يقل عن {w} يوما واستمر في الجرد الدوري."
            ),
        })

    top = sorted([(i, feed_cost(i)) for i in rows], key=lambda x: x[1], reverse=True)[:3]
    if total_cost and top:
        top_txt = sep.join(f"{feed_name(feeds[i], lang)} ({c / total_cost * 100.0:.0f}%)" for i, c in top)
        recs.append({
            "title": "Structure des coûts" if is_fr else "هيكل التكلفة",
            "body": (
                f"Postes les plus coûteux : {top_txt}. Recherchez des alternatives moins onéreuses à valeur nutritive équivalente (drêche, son de blé en substitution partielle des concentrés), ajustez les rations par phase et réduisez les pertes au silo."
                if is_fr else
                f"أعلى المواد كلفة: {top_txt}. ابحث عن بدائل أرخص بنفس القيمة الغذائية (كالثفل أو النخالة بدل جزء من الأعلاف المركزة)، وراجع الحصص حسب مرحلة الإنتاج، وقلّل الضياع بتخزين جيد للسيلاج وتغطية الأكوام."
            ),
        })

    adc = sum(feed_cost(i) for i in rows if i >= 17 or i == 9)
    if total_cost and adc / total_cost > 0.08:
        recs.append({
            "title": "Additifs" if is_fr else "المضافات",
            "body": (
                f"Représentent {adc / total_cost * 100.0:.1f} % du coût ; réservez les capteurs de mycotoxines aux périodes à risque (humidité, fourrages douteux) et comparez les offres pour les CMV."
                if is_fr else
                f"تمثل {adc / total_cost * 100.0:.1f}% من التكلفة؛ يمكن حصر مضاد السموم الفطرية في فترات الخطر (الرطوبة، جودة علف مشكوك فيها) ومقارنة أسعار الموردين لمركبات CMV."
            ),
        })

    m1 = milk_res["m1"]
    if m1 and m1["p"] > 0 and m1["v"] > 0:
        if m1["b"] < 0:
            inc_pct = (m1["c"] / m1["v"] - 1.0) * 100.0
            cut_pct = (1.0 - m1["v"] / m1["c"]) * 100.0
            recs.append({
                "title": "Déficit du bilan laitier" if is_fr else "عجز ميزان الحليب",
                "body": (
                    f"Coût alimentaire de {m1['cl']:.1f} DA/L face au prix de référence {mp:g} DA ; l'équilibre exige soit un prix de {m1['cl']:.1f} DA, soit +{inc_pct:.0f} % de production, soit -{cut_pct:.0f} % de coût alimentaire. Pistes : rationaliser les rations, améliorer la santé/fertilité et le confort, réformer les vaches improductives ou stériles et valoriser le prix de vente (qualité, vente directe)."
                    if is_fr else
                    f"تكلفة التغذية {m1['cl']:.1f} دج للتر مقابل سعر مرجعي {mp:g} دج؛ يتحقق التعادل برفع السعر إلى {m1['cl']:.1f} دج أو بزيادة الإنتاج بنحو {inc_pct:.0f}% أو بخفض تكلفة التغذية بنحو {cut_pct:.0f}%. حلول: خفض الكلفة (بدائل أرخص، تقنين الحصص)، رفع المردود (تحسين الصحة والتلقيح والراحة)، التخلص من الأبقار الأقل إنتاجا والعقيمة، وتحسين السعر بالبيع المباشر أو لمجمعات تدفع علاوة الجودة."
                ),
            })
        else:
            recs.append({
                "title": "Bilan laitier positif" if is_fr else "ميزان الحليب إيجابي",
                "body": (
                    f"Marge de {m1['m']:.1f} DA/L ; réinvestissez une part de l'excédent pour constituer des réserves fourragères à bas prix et lisser les variations de marché."
                    if is_fr else
                    f"هامش {m1['m']:.1f} دج/لتر؛ يُستحسن توجيه جزء من الفائض لبناء مخزون علفي وقت الرخص ولتأمين تقلبات الأسعار."
                ),
            })

    m2 = milk_res["m2"]
    if m2 and m2["b"] < 0:
        recs.append({
            "title": "Période réelle" if is_fr else "الفترة الفعلية",
            "body": (
                "Le bilan réel est déficitaire ; comparez la consommation réelle à la théorique pour chaque aliment afin d'identifier les gaspillages avant d'ajuster les rations."
                if is_fr else
                "الميزان سلبي فعلا؛ قارن الاستهلاك الفعلي بالنظري لكل مادة لتحديد مصدر الهدر قبل تعديل الحصص."
            ),
        })

    bad_act = [x for x in act_res["rows"] if x["ac"] > 0 and x["bad"]]
    if bad_act:
        bad_items = [
            f"{x['name']} ({'—' if x['p'] is None else format(x['p'], '.0f') + '%'})"
            for x in bad_act[:5]
        ]
        bad_txt = sep.join(bad_items)
        recs.append({
            "title": "Écarts de consommation" if is_fr else "انحراف الاستهلاك",
            "body": (
                f"{bad_txt} ; un excès traduit souvent du gaspillage ou une surdistribution, et un manque peut pénaliser la production laitière. Vérifiez le pesage et la distribution."
                if is_fr else
                f"{bad_txt}؛ الإفراط يعني غالبا ضياعا أو زيادة في التقديم، والنقص قد يؤثر على الإدرار. راجع أدوات الوزن والتوزيع وسجلات الصرف."
            ),
        })

    if "op" in alert_keys:
        recs.append({
            "title": "Fertilité" if is_fr else "الخصوبة",
            "body": (
                "Des vaches dépassent 90 j après vêlage sans insémination ; programmez un examen vétérinaire, surveillez les chaleurs et enregistrez les IA pour réduire les jours ouverts."
                if is_fr else
                "توجد أبقار بلا تلقيح بعد 90 يوما من الولادة؛ اطلب فحصا بيطريا وراقب الشبق وسجّل التلقيحات، فكل يوم مفتوح يرفع كلفة التغذية للتر."
            ),
        })
    if "dry" in alert_keys:
        recs.append({
            "title": "Tarissement" if is_fr else "التجفيف",
            "body": (
                "Préparez la ration des vaches taries (paille, ensilage, minéraux) et transférez les vaches concernées à temps."
                if is_fr else
                "حضّر حصة الأبقار الجافة (تبن وسيلاج ومعادن) وانقل الأبقار المعنية في موعدها."
            ),
        })
    if "cal" in alert_keys:
        recs.append({
            "title": "Vêlages imminents" if is_fr else "الولادات القريبة",
            "body": (
                "Préparez le box de vêlage, le colostrum et le lait d'allaitement, et vérifiez le stock de CMV veaux et d'aliments de démarrage."
                if is_fr else
                "جهّز مكان الولادة والسرسوب وحليب الرضاعة، وتأكد من مخزون CMV العجول والأعلاف الأولية."
            ),
        })
    if "ms" in alert_keys:
        recs.append({
            "title": "Données" if is_fr else "البيانات",
            "body": (
                "Complétez les dates de vêlage et d'insémination manquantes pour affiner la prévision."
                if is_fr else
                "أكمل تواريخ الولادة والتلقيح الناقصة لتحسين دقة التقدير."
            ),
        })

    ce = calfs_res["ce"]
    males = [e for e in ce if e["sx"] == "M"]
    sell_now = [e for e in males if e["d"] <= sw]
    lag = [e for e in ce if e["cw"] and e["gmq"] is not None and e["gmT"] is not None and e["gmq"] < e["gmT"] * 0.85]
    neg_m = [e for e in males if e["mNow"] < 0]

    if sell_now:
        ids = sep.join(e["id"] for e in sell_now)
        recs.append({
            "title": "Vente des mâles" if is_fr else "بيع الذكور",
            "body": (
                f"Vendez les lots ({ids}) à leur date optimale indiquée ci-dessus, car les conserver au-delà augmente plus le coût alimentaire que la valeur du gain de poids."
                if is_fr else
                f"بع دفعات ({ids}) في موعدها الأمثل المبين أعلاه، لأن إبقاءها بعد ذلك يرفع كلفة التغذية أكثر مما يضيفه الوزن. للاستفادة: رتّب مسبقا مع التجار أو أسواق التسمين، وتجنب البيع عند تراجع الأسعار الموسمي إن أمكن."
            ),
        })
    elif males:
        earliest = min(males, key=lambda e: e["d"])
        recs.append({
            "title": "Vente des mâles" if is_fr else "بيع الذكور",
            "body": (
                f"Pas de vente immédiate nécessaire ; prochaine échéance optimale le {earliest['date']}. Surveillez le marché et mettez à jour le prix du kg vif."
                if is_fr else
                f"لا حاجة للبيع الفوري؛ أقرب موعد أمثل {earliest['date']}. راقب الأسعار وحدّث سعر الكغ الحي في المعاملات."
            ),
        })
    if lag:
        recs.append({
            "title": "Croissance des veaux" if is_fr else "نمو العجول",
            "body": (
                f"Retard de GMQ pour ({sep.join(e['id'] for e in lag)}) ; vérifiez la quantité/qualité de lait et d'aliment starter, la conduite du sevrage, la santé et la pesée mensuelle."
                if is_fr else
                f"تأخر GMQ في ({'، '.join(e['id'] for e in lag)})؛ راجع كمية الحليب والعلف الأولي وجودته، وانتظام الفطام والصحة (الإسهال والتنفس) والوزن الدوري كل شهر."
            ),
        })
    if neg_m:
        recs.append({
            "title": "Marge des veaux" if is_fr else "هامش العجول",
            "body": (
                f"Marge alimentaire négative pour ({sep.join(e['id'] for e in neg_m)}) ; réduisez le coût de ration (substituts locaux) ou vendez plus tôt à un meilleur prix."
                if is_fr else
                f"هامش التغذية سلبي في ({'، '.join(e['id'] for e in neg_m)})؛ خفّض كلفة الحصة (بدائل محلية أرخص للمركزات)، أو بع مبكرا عند سعر أفضل بدل مواصلة التسمين."
            ),
        })

    sup_vals = list(sup_res["sup"].values())
    total_due = sum(max(0.0, a["bal"]) for a in sup_vals)
    top_sup = max(sup_vals, key=lambda a: a["val"], default=None)
    if top_sup and sup_res["tv"] > 0 and top_sup["val"] / sup_res["tv"] > 0.6:
        pct_sup = top_sup["val"] / sup_res["tv"] * 100.0
        recs.append({
            "title": "Fournisseurs" if is_fr else "الموردون",
            "body": (
                f"Le fournisseur {top_sup['name']} représente {pct_sup:.0f} % des engagements d'achat ; diversifiez vers un second fournisseur pour réduire le risque de rupture."
                if is_fr else
                f"المورد {top_sup['name']} يمثل {pct_sup:.0f}% من التزامات الشراء؛ وزّع جزءا منها على مورد آخر لتقليل مخاطر الانقطاع وتحسين التفاوض على الأسعار."
            ),
        })
    if total_due > 0:
        recs.append({
            "title": "Créances fournisseurs" if is_fr else "المستحقات",
            "body": (
                f"Total dû aux fournisseurs : {fm(total_due)} DA ; planifiez un échéancier de règlement selon les dates d'échéance pour sécuriser l'approvisionnement."
                if is_fr else
                f"مجموع المستحق للموردين {fm(total_due)} دج؛ رتّب جدول سداد حسب تواريخ الاستحقاق لتجنب التأخر والمحافظة على التوريد، واستغل آجال الدفع الممنوحة."
            ),
        })
    if sup_res["un"]:
        un_txt = sep.join(feed_name(feeds[u["i"]], lang) for u in sup_res["un"][:5])
        recs.append({
            "title": "Couverture fournisseurs" if is_fr else "تغطية الموردين",
            "body": (
                f"Aliments non répartis à 100 % entre fournisseurs ({un_txt}) ; assignez un fournisseur ou complétez les parts."
                if is_fr else
                f"مواد لم تُوزّع كاملة على موردين ({un_txt})؛ أدخل موردا أو وزّع النسبة لضمان التوريد."
            ),
        })

    gaps = []
    for i in range(len(feeds)):
        o = runout_days[i]
        fa = next((idx for idx, x in enumerate(pa[i]) if x > 0), -1)
        if o is not None and fa >= 0 and o < fa:
            gaps.append((i, o, fa))
    if gaps:
        gp_txt = (
            sep.join(f"{feed_name(feeds[i], lang)} (rupture à {o} j, récolte à {fa} j)" for i, o, fa in gaps)
            if is_fr else
            "، ".join(f"{feed_name(feeds[i], lang)} (ينفد بعد {o} ي، الحصاد بعد {fa} ي)" for i, o, fa in gaps)
        )
        recs.append({
            "title": "Soudure avant récolte" if is_fr else "الفجوة قبل الحصاد",
            "body": (
                f"{gp_txt} ; sécurisez un achat de soudure, avancez la récolte si possible ou adaptez temporairement la ration."
                if is_fr else
                f"{gp_txt}؛ أمّن شراء مؤقتا لتغطية الفترة أو قدّم موعد الحصاد أو خفّض الحصة مؤقتا بمواد بديلة."
            ),
        })

    area_recs = []
    for i in rows:
        y = ya(i, plots)
        stock_kg = float(feeds[i].get("stock_units") or 0) * float(feeds[i].get("kg_per_unit") or 1)
        d_need = max(0.0, tot[i] - stock_kg - (pt[i] or 0.0))
        if y and d_need > 0:
            area_recs.append((i, d_need / y))
    if area_recs:
        ar_txt = (
            sep.join(f"{feed_name(feeds[i], lang)} ≈ {ha_val:.1f} ha supp." for i, ha_val in area_recs)
            if is_fr else
            "، ".join(f"{feed_name(feeds[i], lang)} ≈ {ha_val:.1f} هكتار إضافي" for i, ha_val in area_recs)
        )
        recs.append({
            "title": "Surfaces fourragères" if is_fr else "المساحات العلفية",
            "body": (
                f"Pour combler le déficit en autoproduction, il faudrait {ar_txt} (selon les rendements saisis) ; comparez coût de production et prix d'achat avant d'étendre."
                if is_fr else
                f"لسد العجز ذاتيا يلزم {ar_txt} (حسب المردود الصافي المدخل)؛ قارن كلفة الإنتاج بكلفة الشراء قبل التوسع."
            ),
        })
    elif len(plots) == 0:
        recs.append({
            "title": "Surfaces fourragères" if is_fr else "المساحات العلفية",
            "body": (
                "Aucune parcelle enregistrée ; ajoutez vos cultures pour relier l'autoproduction au stock."
                if is_fr else
                "لا مساحات مسجلة؛ سجّل القطع المزروعة لربط الإنتاج الذاتي بالمخزون."
            ),
        })

    sr = calfs_res["sc_rows"]
    if sr:
        best_net = max(sr, key=lambda r: r["net"])
        pos_age = [r for r in sr if r["a"] > 0]
        best_day = max(pos_age, key=lambda r: r["nd"] or -1e18) if pos_age else best_net
        recs.append({
            "title": "Scénarios de vente des mâles" if is_fr else "خيارات بيع الذكور",
            "body": (
                f"Le meilleur net par tête est obtenu {best_net['lab'].lower()} ({fm(best_net['net'])} DA) et le meilleur net par jour d'élevage {best_day['lab'].lower()} ({fm(best_day['nd'] or 0)} DA/j) ; choisissez selon l'espace, la main-d'œuvre et la trésorerie."
                if is_fr else
                f"أعلى صافٍ للرأس يتحقق بالبيع {best_net['lab']} ({fm(best_net['net'])} دج)، وأعلى صافٍ لكل يوم رعاية يتحقق بالبيع {best_day['lab']} ({fm(best_day['nd'] or 0)} دج/يوم)؛ اختر بينهما حسب توفر المكان واليد العاملة والتمويل."
            ),
        })

    return recs


# ------------------------------------------------------------ full computation
def compute_all(state: dict[str, Any], lang: str = "ar") -> dict[str, Any]:
    """Compute the full feed-stock planning payload from an in-memory state dict."""
    is_fr = lang == "fr"
    settings = state["settings"]
    feeds = state["feeds"]
    cows = state["cows"]
    calves = state["calves"]
    rations = state["rations"]
    limits = state["limits"]
    plots = state["plots"]
    suppliers = state["suppliers"]
    supply_lines = state["supply_lines"]
    dismissed = set(state.get("dismissed_alerts") or [])

    n_f = len(feeds)
    calc_res = calc(settings, cows, calves, rations, limits, n_f)
    ref = calc_res["ref"]
    horizon = calc_res["H"]
    tot = calc_res["tot"]

    farm_res = farm(settings, plots, n_f, ref, horizon)
    runout_days = [
        od(
            i,
            float(feeds[i].get("stock_units") or 0),
            float(feeds[i].get("kg_per_unit") or 1),
            farm_res["pa"][i],
            calc_res["cons"][i],
            horizon,
        )
        for i in range(n_f)
    ]

    sup_res = sup_calc(feeds, tot, farm_res["pt"], suppliers, supply_lines, lang=lang)
    cmd = cmodel(settings, rations, limits, feeds)
    calfs_res = calfs(settings, feeds, calc_res, calves, cmd, lang=lang)
    milk_res = milk_balance(settings, feeds, calc_res)
    act_res = actual_comparison(settings, feeds, calc_res, rations, limits, cows, calves, lang=lang)
    monthly_res = monthly_table(calc_res, feeds)
    dm_res = dm_table(feeds, calc_res, farm_res, plots, lang=lang)

    all_alerts = build_alerts(
        settings, feeds, calc_res, farm_res, runout_days, sup_res, calfs_res,
        milk_res, act_res, cows, calves, plots, suppliers, supply_lines, lang=lang,
    )
    visible_alerts = [a for a in all_alerts if a["k"] not in dismissed]
    recommendations = build_recommendations(
        settings, feeds, calc_res, farm_res, runout_days, sup_res, calfs_res,
        milk_res, act_res, visible_alerts, plots, lang=lang,
    )

    # Category summary
    cc = calfs_res["split"]["cc"]
    categories = [
        {
            "phase_idx": p,
            "label": PHASE_LABELS_FR[p] if is_fr else PHASE_LABELS_AR[p],
            "label_ar": PHASE_LABELS_AR[p],
            "label_fr": PHASE_LABELS_FR[p],
            "heads_today": calc_res["h0"][p],
            "heads_avg": calc_res["heads"][p] / horizon,
            "cost": cc[p],
        }
        for p in range(9)
    ]

    # Per-feed evaluation
    total_cost = sum(cc)
    buy_cost_total = 0.0
    deficit_count = 0
    feed_eval: list[dict[str, Any]] = []
    for i, f in enumerate(feeds):
        kg_u = float(f.get("kg_per_unit") or 1)
        price = float(f.get("price_per_kg") or 0)
        stock_u = float(f.get("stock_units") or 0)
        ow_u = (farm_res["pt"][i] or 0.0) / kg_u
        need_u = tot[i] / kg_u
        bal_u = stock_u + ow_u - need_u
        out = runout_days[i]
        to_buy_u = max(0, math.ceil(need_u - stock_u - ow_u))
        buy_cost = to_buy_u * kg_u * price
        if tot[i] > 0:
            buy_cost_total += buy_cost
            if out is not None:
                deficit_count += 1
        status = "ok" if out is None else ("ko" if out < int(settings.get("alert_days") or 30) else "wa")
        feed_eval.append({
            "i": i,
            "name": feed_name(f, lang),
            "name_ar": feed_name(f, "ar"),
            "name_fr": feed_name(f, "fr"),
            "unit": feed_unit(f, lang),
            "need_kg": tot[i],
            "need_units": need_u,
            "stock_units": stock_u,
            "own_units": ow_u,
            "balance_units": bal_u,
            "runout_day": out,
            "runout_iso": iso_day(ref + out) if out is not None else None,
            "to_buy_units": to_buy_u,
            "buy_cost": buy_cost,
            "feed_cost": tot[i] * price,
            "cost_pct": (tot[i] * price / total_cost * 100.0) if total_cost > 0 else 0.0,
            "is_additive": i >= 17 or i == 9,
            "status": status,
        })

    # Annotated cows and calves for inline display
    cows_annotated: list[dict[str, Any]] = []
    cyc = int(settings.get("cycle_days") or 365)
    dry_days = int(settings.get("dry_days") or 60)
    high_days = int(settings.get("high_lactation_days") or 140)
    stage_labels_ar = {0: "إنتاج مرتفع", 1: "إنتاج متناقص", 2: "جافة", None: "غير محددة"}
    stage_labels_fr = {0: "Pic de lactation", 1: "Lactation décroissante", 2: "Tarie", None: "Non définie"}
    for idx, c in enumerate(cows):
        k = calc_res["ks"][idx]
        s = stage(k, ref, dry_days, high_days, cyc)
        e = k["exp"]
        if e is not None:
            while e < ref:
                e += cyc
        cows_annotated.append({
            **c,
            "stage": s,
            "stage_label": (stage_labels_fr if is_fr else stage_labels_ar).get(s, "—"),
            "dim": (ref - k["last"]) if (k["last"] is not None and ref >= k["last"]) else None,
            "expected_calving": iso_day(e),
            "dry_start": iso_day(e - dry_days) if e is not None else None,
        })

    calves_annotated: list[dict[str, Any]] = []
    for c in calves:
        b = parse_day(c.get("birth_date"))
        a = (ref - b) if b is not None else None
        p_ar = "خارج البرنامج" if (a is None or a < 0 or a >= 600) else PHASE_LABELS_AR[3 + calf_phase_idx(a)]
        p_fr = "Hors programme" if (a is None or a < 0 or a >= 600) else PHASE_LABELS_FR[3 + calf_phase_idx(a)]
        calves_annotated.append({
            **c,
            "age_days": a,
            "age_months": round(a / 30.4, 1) if a is not None else None,
            "phase_label": p_fr if is_fr else p_ar,
            "phase_label_ar": p_ar,
            "phase_label_fr": p_fr,
        })

    plots_annotated: list[dict[str, Any]] = []
    for p in plots:
        ha = float(p.get("area_ha") or 0)
        mb = float(p.get("yield_fresh_t_ha") or 0)
        ms = float(p.get("yield_dm_t_ha") or 0)
        loss = float(p.get("storage_loss_pct") or 0)
        l_f = 1.0 - loss / 100.0
        net_mb = ha * mb * l_f
        net_ms = ha * ms * l_f
        f_idx = int(p.get("crop_feed_idx") or 0)
        kg_u = float(feeds[f_idx].get("kg_per_unit") or 1) if 0 <= f_idx < n_f else 1.0
        sw = parse_day(p.get("sowing_date"))
        hv = parse_day(p.get("harvest_date"))
        st_code, st_ar, st_fr = "none", "—", "—"
        if hv is not None:
            if hv < ref:
                st_code, st_ar, st_fr = "harvested", "محصود", "Récoltée"
            elif sw is not None and sw > ref:
                st_code, st_ar, st_fr = "not_sown", "لم يُزرع بعد", "Non semée"
            elif hv - ref <= 30:
                st_code, st_ar, st_fr = "harvest_soon", "حصاد قريب", "Récolte proche"
            else:
                st_code, st_ar, st_fr = "growing", "قيد النمو", "En croissance"
        plots_annotated.append({
            **p,
            "feed_name": feed_name(feeds[f_idx], lang) if 0 <= f_idx < n_f else "",
            "unit": feed_unit(feeds[f_idx], lang) if 0 <= f_idx < n_f else "",
            "cycle_days": (hv - sw) if (sw is not None and hv is not None) else None,
            "dm_pct_calc": (ms / mb * 100.0) if mb > 0 else None,
            "net_fresh_t": net_mb,
            "net_dm_t": net_ms,
            "stock_units_equiv": net_mb * 1000.0 / kg_u,
            "status_code": st_code,
            "status_ar": st_ar,
            "status_fr": st_fr,
            "status_label": st_fr if is_fr else st_ar,
        })

    return {
        "lang": lang,
        "kpis": {
            "heads_today": sum(calc_res["h0"]),
            "total_cost": total_cost,
            "deficit_count": deficit_count,
            "buy_cost": buy_cost_total,
            "horizon_days": horizon,
            "ref_date": iso_day(ref),
            "end_date": iso_day(ref + horizon - 1),
        },
        "cows_annotated": cows_annotated,
        "calves_annotated": calves_annotated,
        "plots_annotated": plots_annotated,
        "categories": categories,
        "feed_eval": feed_eval,
        "need_matrix": calc_res["need"],
        "dm_table": dm_res,
        "monthly": monthly_res,
        "milk": milk_res,
        "calves_eval": calfs_res,
        "actual": act_res,
        "suppliers_calc": sup_res,
        "alerts": visible_alerts,
        "all_alerts_count": len(all_alerts),
        "critical_alerts_count": sum(1 for a in visible_alerts if a["l"] == "ko"),
        "recommendations": recommendations,
    }
