# -*- coding: utf-8 -*-
"""One-time (re-runnable) migration: asstant/dataset/bot_knowledge.json + manual_catalog.json -> asstant/dataset/.

Builds the modular dataset tree (development/build time only, never shipped):

    asstant/dataset/
      config.json                 languages, confidence tiers, terse rules, UI templates,
                                  app_profile, synonyms, nav_targets, setting_aliases, suggested_commands
      tools/<group>.json          intent_id -> {group, type, action_id, nav_target, thresholds}
      french/training.json        intent_id -> [phrases] (only that language's phrases)
      french/responds/<group>.json group_label + per-intent localized templates / guide cards
      french/reports/<name>.md    multi-block report templates (<!-- block:name --> markers)
      arabic/...                 (same shape)
      english/...                (dormant — ready for future activation, excluded from build)
      bot_knowledge.json         legacy plain-text knowledge (dev fallback for explicit overrides)
      manual_catalog.json        legacy manual catalog (dev fallback)

Run:  .venv\\Scripts\\python.exe scripts\\migrate_dataset.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from asstant.farm_bot import DEFAULT_KNOWLEDGE_PATH, DEFAULT_CATALOG_PATH  # noqa: E402

DATASET_DIR = ROOT / "asstant" / "dataset"

# ------------------------------------------------------------------ language map
# detect_message_language() returns 'en' | 'fr' | 'ar'; dataset dir names:
LANG_DIR = {"en": "english", "fr": "french", "ar": "arabic"}
ACTIVE_LANGS = ["french", "arabic"]
DISABLED_LANGS = ["english"]


def lang_code_of(dataset_lang: str) -> str:
    return {v: k for k, v in LANG_DIR.items()}[dataset_lang]


# ------------------------------------------------- intent -> tools group + type
# type: "static" (pure Q&A), "action" (dynamic handler), "report" (multi-block md),
#       "manual_guide" (catalog topic card)
INTENT_SPEC: dict[str, tuple[str, str, str]] = {
    # intent_id: (tools group, type, nav_target)
    "milk_chart": ("milk", "action", "#/milk"),
    "milk_average": ("milk", "action", "#/milk"),
    "milk_production": ("milk", "action", "#/milk"),
    "herd_summary": ("herd", "action", "#/herd"),
    "repro_kpis": ("herd", "action", "#/repro"),
    "growth_performance": ("herd", "action", "#/herd"),
    "urgent_alerts": ("herd", "action", "#/alerts"),
    "navigate_app": ("settings_nav", "action", ""),
    "update_setting": ("settings_nav", "action", "#/settings"),
    "printable_report": ("settings_nav", "action", "#/reports"),
    "cow_lookup": ("settings_nav", "action", "#/herd"),
    "greeting": ("static", "static", ""),
    "help": ("static", "static", ""),
    "app_developer": ("static", "static", ""),
    "best_feed_mix": ("feed_mix", "action", "#/ration"),
    "group_nutrition_needs": ("feed_mix", "action", "#/ration"),
    "feed_stock_forecast": ("feed_mix", "action", "#/fodder"),
    "feed_cost": ("feed_mix", "action", "#/ration"),
    "farm_report": ("cow_health_report", "action", "#/reports"),
    "cost_margin": ("daily_profit_report", "action", "#/reports"),
}

# ------------------------------------------------------------------ new intents
# Phrases authored per language; templates per state per language.
NEW_INTENTS: list[dict] = [
    {
        "intent_id": "cow_health_report",
        "group": "cow_health_report",
        "type": "report",
        "action_id": "cow_health_report",
        "nav_target": "#/health",
        "report_template": "cow_health_report",
        "required_params": [],
        "thresholds": {
            "sick_ratio": {"good_max": 0.0, "warning_max": 0.10},
            "vaccine_due_days": 7,
        },
        "examples": {
            "fr": [
                "rapport santé du troupeau",
                "rapport sanitaire de la ferme",
                "état de santé des vaches aujourd'hui",
                "bilan sanitaire du troupeau",
                "rapport sur les vaches malades",
                "rapport santé de la ferme ce mois",
                "quelles vaches sont malades en ce moment",
                "rapport de santé du troupeau",
            ],
            "ar": [
                "تقرير صحة القطيع",
                "تقرير الحالة الصحية للمزرعة",
                "حالة صحة الأبقار اليوم",
                "تقرير الأبقار المريضة",
                "تقرير صحي للقطيع هذا الشهر",
                "ملخص صحة المزرعة",
                "ما هي الأبقار المريضة الآن",
                "عرض تقرير الصحة الحيوانية للقطيع",
            ],
            "en": [
                "herd health report",
                "farm health status today",
                "report on sick cows",
                "cow health report this month",
                "which cows are sick right now",
                "veterinary status of the herd",
                "sanitary report of the farm",
                "animal health overview",
            ],
        },
        "templates": {
            "ok": {
                "fr": "Rapport de santé du troupeau ({today}) : statut {status} — {sick_count} animal(aux) concerné(s) sur {total_cows} ({sick_pct} %). {sick_lines}{vaccine_note}",
                "ar": "تقرير صحة القطيع ({today}): الحالة {status} — {sick_count} حيوانًا معنيًا من أصل {total_cows} ({sick_pct}٪). {sick_lines}{vaccine_note}",
                "en": "Herd health report ({today}): status {status} — {sick_count} animal(s) concerned out of {total_cows} ({sick_pct}%). {sick_lines}{vaccine_note}",
            },
            "no_data": {
                "fr": "Aucune donnée sanitaire disponible pour ce rapport. Enregistrez des événements de santé (maladie, traitement, vaccination) dans la page Santé.",
                "ar": "لا توجد بيانات صحية متاحة لهذا التقرير. سجّل أحداث الصحة (مرض، علاج، تطعيم) في صفحة الصحة.",
                "en": "No health data available for this report. Record health events (disease, treatment, vaccination) in the Health page.",
            },
        },
    },
    {
        "intent_id": "calculate_profit",
        "group": "daily_profit_report",
        "type": "action",
        "action_id": "calculate_profit",
        "nav_target": "#/reports",
        "required_params": [],
        "thresholds": {},
        "examples": {
            "fr": [
                "quel est le bénéfice de la ferme aujourd'hui",
                "calculer le bénéfice de la semaine",
                "quel est le profit de la ferme ce mois-ci",
                "combien la ferme a-t-elle gagné hier",
                "calculer le bénéfice net de la journée",
                "quel est le résultat financier de la ferme ce mois",
                "bénéfice de la ferme cette semaine",
                "profit net de la ferme aujourd'hui",
            ],
            "ar": [
                "ما هو ربح المزرعة اليوم",
                "احسب ربح المزرعة هذا الأسبوع",
                "ما هو صافي ربح المزرعة هذا الشهر",
                "كم ربحت المزرعة أمس",
                "حساب صافي ربح اليوم في المزرعة",
                "ما هو الربح المالي للمزرعة هذا الشهر",
                "ربح المزرعة هذا الأسبوع",
                "صافي ربح المزرعة اليوم",
            ],
            "en": [
                "what is the farm profit today",
                "calculate weekly farm profit",
                "farm profit this month",
                "how much did the farm earn yesterday",
                "calculate the daily net profit",
                "financial result of the farm this month",
                "farm earnings this week",
                "net farm profit today",
            ],
        },
        "templates": {
            "ok": {
                "fr": "Bénéfice ({timeframe_label}) : recettes {revenue} DA − coûts {total_cost} DA = {profit} DA nets. Marge : {margin_pct} %.",
                "ar": "الربح ({timeframe_label}): مداخيل {revenue} دج − مصاريف {total_cost} دج = {profit} دج صافي. الهامش: {margin_pct}٪.",
                "en": "Profit ({timeframe_label}): revenue {revenue} DA − costs {total_cost} DA = {profit} DA net. Margin: {margin_pct}%.",
            },
            "no_data": {
                "fr": "Aucune donnée de recette ou de coût disponible pour {timeframe_label}.",
                "ar": "لا توجد بيانات مداخيل أو مصاريف لـ {timeframe_label}.",
                "en": "No revenue or cost data available for {timeframe_label}.",
            },
        },
    },
    {
        "intent_id": "daily_profit_report",
        "group": "daily_profit_report",
        "type": "report",
        "action_id": "daily_profit_report",
        "nav_target": "#/reports",
        "report_template": "daily_profit_report",
        "required_params": [],
        "thresholds": {
            "margin_pct": {"good_min": 20.0, "warning_min": 0.0},
            "low_feed_alert": {"feed_share_pct_min": 60.0},
        },
        "examples": {
            "fr": [
                "rapport quotidien des bénéfices",
                "rapport de rentabilité de la ferme aujourd'hui",
                "bilan financier de la journée",
                "rapport profit et coûts du jour",
                "rapport financier de la ferme ce mois",
                "bénéfice net de la ferme hier",
                "rapport de marge de la ferme cette semaine",
                "bilan des recettes et dépenses",
            ],
            "ar": [
                "تقرير أرباح اليوم",
                "تقرير ربحية المزرعة اليوم",
                "الحساب المالي للمزرعة هذا الشهر",
                "تقرير صافي الربح أمس",
                "تقرير أرباح المزرعة هذا الأسبوع",
                "الملخص المالي اليومي للمزرعة",
                "تقرير المداخيل والمصاريف",
                "تقرير الهامش والمصاريف لهذا اليوم",
            ],
            "en": [
                "daily profit report",
                "farm profit and costs report today",
                "net profit report this month",
                "farm earnings report yesterday",
                "profit margin report this week",
                "daily financial summary of the farm",
                "revenue and expenses report",
                "farm income and cost report",
            ],
        },
        "templates": {
            "ok": {
                "fr": "Rapport financier ({timeframe_label}) : marge {status} — recettes {revenue} DA, coûts {total_cost} DA, bénéfice net {profit} DA ({margin_pct} %). {alerts_note}",
                "ar": "التقرير المالي ({timeframe_label}): الهامش {status} — مداخيل {revenue} دج، مصاريف {total_cost} دج، صافي الربح {profit} دج ({margin_pct}٪). {alerts_note}",
                "en": "Financial report ({timeframe_label}): margin {status} — revenue {revenue} DA, costs {total_cost} DA, net profit {profit} DA ({margin_pct}%). {alerts_note}",
            },
            "no_data": {
                "fr": "Aucune donnée financière pour {timeframe_label} : enregistrez des ventes de lait et des coûts.",
                "ar": "لا توجد بيانات مالية لـ {timeframe_label}: سجّل مبيعات الحليب والمصاريف.",
                "en": "No financial data for {timeframe_label}: record milk sales and costs.",
            },
        },
    },
]


# Explicit per-language extra phrases for intents whose migrated examples don't
# detect correctly (e.g. app_developer's FR phrases contain no FR marker words, so
# detect_message_language() files them under english). Active languages must keep
# native phrasing in their training corpus.
EXTRA_PHRASES: dict[str, dict[str, list[str]]] = {
    "app_developer": {
        "fr": [
            "qui a programmé cette application",
            "qui a développé cette application",
            "qui a créé ce logiciel",
            "qui est le développeur de cette application",
        ],
        "ar": [
            "من برمج هذا التطبيق",
            "من طور هذا البرنامج",
            "من أنشأ هذا التطبيق",
            "من هو المطور لهذا التطبيق",
        ],
        "en": [
            "who programmed this app",
            "who created this app",
            "who developed this application",
            "who is the developer of this app",
        ],
    },
}


# ------------------------------------------------------------------ helpers
def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def detect(example: str) -> str:
    """Language code 'en'|'fr'|'ar' for one example string."""
    from asstant.farm_bot import detect_message_language

    return detect_message_language(example, default_lang="en")


def partition_examples(examples: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"en": [], "fr": [], "ar": []}
    for ex in examples:
        raw = str(ex or "").strip()
        if not raw:
            continue
        out[detect(raw)].append(raw)
    return out


def pick_loc(value, lang: str, default=None):
    if isinstance(value, dict):
        return value.get(lang) or value.get("en") or value.get("fr") or value.get("ar") or default
    return value if value is not None else default


# ------------------------------------------------------------------ config.json
def build_config(bot: dict, router_meta_defaults: dict) -> dict:
    cfg = bot.get("config", {})
    return {
        "version": "3.0",
        "active_languages": ACTIVE_LANGS,
        "disabled_languages": DISABLED_LANGS,
        "language_codes": {l: l[:2] for l in ACTIVE_LANGS} | {"english": "en"},
        "confidence": {
            "execute_min": float(cfg.get("confidence_threshold", 0.60)),
            "suggest_min": float(cfg.get("suggestion_min_threshold", 0.25)),
            "max_suggestions": int(cfg.get("max_suggestions", 2)),
            "tiers": {
                "execute": ">= 0.60",
                "did_you_mean": "0.25 - 0.59",
                "fallback": "< 0.25 or OOD",
            },
        },
        "short_query_rules": router_meta_defaults,
        "ui_templates": {
            "did_you_mean": cfg.get("did_you_mean") or {},
            "fallback": cfg.get("fallback") or {},
            "disabled": cfg.get("disabled") or {},
            "suggested_commands": cfg.get("suggested_commands") or {},
        },
        "app_profile": cfg.get("app_profile") or {},
        "synonyms": cfg.get("synonyms") or {},
        "nav_targets": cfg.get("nav_targets") or {},
        "setting_aliases": cfg.get("setting_aliases") or {},
    }


# ------------------------------------------------------------------ tools/
def build_tools(bot: dict, catalog: dict) -> dict[str, dict]:
    intents = bot.get("intents", [])
    groups: dict[str, dict] = {}

    def bucket(group: str) -> dict:
        return groups.setdefault(group, {"group": group, "intents": []})

    for item in intents:
        iid = str(item.get("intent") or "").strip()
        if not iid:
            continue
        group, itype, nav = INTENT_SPEC.get(iid, (iid, "action", ""))
        entry = {
            "intent_id": iid,
            "group": group,
            "type": itype,
            "action_id": item.get("action_id") or itype,
            "nav_target": nav,
            "required_params": item.get("required_params") or [],
            "group_label": item.get("group_label") or {},
        }
        bucket(group)["intents"].append(entry)

    # catalog topics -> manual_guide
    for topic in catalog.get("topics", []):
        tid = str(topic.get("id") or "").strip()
        if not tid:
            continue
        entry = {
            "intent_id": tid,
            "group": "manual_guides",
            "type": "manual_guide",
            "action_id": "manual_guide",
            "nav_target": topic.get("nav_target") or "",
            "required_params": [],
            "group_label": pick_loc(topic.get("title"), "en"),
        }
        bucket("manual_guides")["intents"].append(entry)

    # new intents (reports + profit)
    for spec in NEW_INTENTS:
        entry = {
            "intent_id": spec["intent_id"],
            "group": spec["group"],
            "type": spec["type"],
            "action_id": spec["action_id"],
            "nav_target": spec.get("nav_target") or "",
            "required_params": spec.get("required_params") or [],
            "thresholds": spec.get("thresholds") or {},
        }
        if "report_template" in spec:
            entry["report_template"] = spec["report_template"]
        if "group_label" in spec:
            entry["group_label"] = spec["group_label"]
        else:
            entry["group_label"] = spec["intent_id"]
        bucket(spec["group"])["intents"].append(entry)

    return groups


# ------------------------------------------------------------------ per-language
def write_language_folders(
    lang_dir: str,
    bot: dict,
    catalog: dict,
    tools: dict[str, dict],
) -> None:
    lc = lang_code_of(lang_dir)  # 'fr' | 'ar' | 'en'
    base = DATASET_DIR / lang_dir
    intents = bot.get("intents", [])

    # ---- training.json
    training: dict[str, list[str]] = {}
    for item in intents:
        iid = str(item.get("intent") or "").strip()
        if not iid:
            continue
        ex = partition_examples(list(item.get("examples") or []) + list(item.get("questions") or []))
        phr = list(ex[lc])
        phr.extend(p for p in EXTRA_PHRASES.get(iid, {}).get(lc, []) if p not in phr)
        if phr:
            training[iid] = phr
    for spec in NEW_INTENTS:
        if spec["examples"].get(lc):
            training[spec["intent_id"]] = list(spec["examples"][lc])
    for topic in catalog.get("topics", []):
        tid = str(topic.get("id") or "").strip()
        if tid:
            ex = partition_examples(list(topic.get("questions") or []) + list(topic.get("examples") or []))
            if ex[lc]:
                training[tid] = ex[lc]
    write_json(base / "training.json", {"language": lang_dir, "intents": training})

    # ---- responds/<group>.json
    by_group: dict[str, list[dict]] = {}
    for item in intents:
        iid = str(item.get("intent") or "").strip()
        if not iid:
            continue
        by_group.setdefault(INTENT_SPEC.get(iid, (iid, "action", ""))[0], []).append(item)
    for topic in catalog.get("topics", []):
        by_group.setdefault("manual_guides", []).append(topic)

    groups_to_write = set(by_group) | {spec["group"] for spec in NEW_INTENTS}
    responds_dir = base / "responds"
    for stale in responds_dir.glob("*.json"):  # drop stale files from earlier runs
        if stale.stem not in groups_to_write:
            stale.unlink()

    for group_name, members in by_group.items():
        out: dict[str, dict] = {"language": lang_dir, "group": group_name, "intents": {}}
        labels: dict[str, str] = {}
        for member in members:
            iid = str(member.get("intent") or member.get("id") or "").strip()
            if not iid:
                continue
            if "intent" in member:  # bot intent
                templates = {
                    state: pick_loc(txt, lc)
                    for state, txt in (member.get("templates") or {}).items()
                    if pick_loc(txt, lc)
                }
                out["intents"][iid] = {"templates": templates}
                labels[iid] = pick_loc(member.get("group_label"), lc, iid)
            else:  # catalog topic
                card = {
                    "badge": pick_loc(member.get("badge"), lc, ""),
                    "title": pick_loc(member.get("title"), lc, iid),
                    "subtitle": pick_loc(member.get("subtitle"), lc, ""),
                    "summary": pick_loc(member.get("summary"), lc, ""),
                    "steps": list(pick_loc(member.get("steps"), lc, []) or []),
                    "nav_target": member.get("nav_target") or "",
                    "nav_label": pick_loc(member.get("nav_label"), lc, member.get("title")),
                }
                out["intents"][iid] = {"card": card}
                labels[iid] = card["title"]
        for spec in NEW_INTENTS:
            if spec["group"] != group_name:
                continue
            out["intents"][spec["intent_id"]] = {
                "templates": {s: t[lc] for s, t in spec["templates"].items() if t.get(lc)},
            }
            labels[spec["intent_id"]] = spec["intent_id"]
        out["group_labels"] = labels
        if out["intents"]:
            write_json(base / "responds" / f"{group_name}.json", out)


def main() -> None:
    bot = load_json(DEFAULT_KNOWLEDGE_PATH)
    catalog = load_json(DEFAULT_CATALOG_PATH)

    router_meta_defaults = {
        # mirrors router_meta.json calibration constants (build_jev_router.py:748-770)
        "short_query_max_tokens": 1,
        "short_query_conf_cap": 0.57,
        "short_catalog_exec_floor": 0.75,
        "ood_prob_threshold": 0.45,
        "proto_cos_gate": 0.44,
        "ood_fallback_conf_cap": 0.19,
        "norm_blend_weight": 0.55,
    }

    config = build_config(bot, router_meta_defaults)
    tools = build_tools(bot, catalog)

    DATASET_DIR.mkdir(parents=True, exist_ok=True)
    write_json(DATASET_DIR / "config.json", config)
    tools_dir = DATASET_DIR / "tools"
    # Drop stale tools files from earlier runs (groups may have been merged).
    for stale in tools_dir.glob("*.json"):
        if stale.stem not in tools:
            stale.unlink()
    for group_name, payload in sorted(tools.items()):
        write_json(tools_dir / f"{group_name}.json", payload)

    for lang_dir in ("french", "arabic", "english"):
        write_language_folders(lang_dir, bot, catalog, tools)

    n_int = len(bot.get("intents", [])) + len(NEW_INTENTS) + len(catalog.get("topics", []))
    print(f"dataset/ written: config.json + {len(tools)} tools files + 3 language folders "
          f"({n_int} intent/topic classes total, {len(NEW_INTENTS)} new).")


if __name__ == "__main__":
    main()
