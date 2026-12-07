"""Format-clarification prompts for ambiguous requests."""
from __future__ import annotations

import re
from typing import Any, Callable

from ._common import (
    _loc,
    normalize_text,
)

_CHART_RE = re.compile(
    r"(?:مخطط|منحنى|رسم\s+بياني|رسم|chart|graphique|graphe|courbe|plot)",
    re.IGNORECASE,
)


_REPORT_RE = re.compile(r"(?:تقرير|rapport|report|bilan)", re.IGNORECASE)


_HEALTH_RE = re.compile(r"(?:مريض|مريضة|مرض|sick|malade|health|صحة)", re.IGNORECASE)


_ALERT_RE = re.compile(r"(?:تنبيه|تنبيهات|alert|alerte|urgent|عاجل)", re.IGNORECASE)


_CHART_SUBJECT_RE = re.compile(
    r"(?:حليب|milk|lait|نمو|growth|croissance|تكلف|cost|finance|marge|margin|"
    r"تغذ|feed|علف|repro|تكاثر|إنتاج|production)",
    re.IGNORECASE,
)


_REPORT_SUBJECT_RE = re.compile(
    r"(?:يومي|يومية|أسبوعي|شهري|daily|weekly|monthly|journalier|hebdomadaire|mensuel|"
    r"اسبوعي|اسبوعيه|شهريه|يوميه|"
    r"صحة|health|santé|sante|تكاثر|repro|أبقار|البقر|بقر|vache|cow|milk|lait|حليب|"
    r"growth|نمو|تكلف|cost|finance|marge|margin|إنتاج|production|"
    r"طباعه|طباعة|print|imprim|"
    r"بيطري|vet|v[eé]t[eé]rinaire|خروف|غنم|نعجة|دجاج|جمل|ناقة|ديك|داندو|حمام|سمك|حوت|"
    r"sheep|lamb|chicken|poultry|camel|turkey|pigeon|fish|mouton|brebis|poulet|chameau|dinde|poisson)",
    re.IGNORECASE,
)


_HEALTH_SUBJECT_RE = re.compile(
    r"(?:بقرة|بقر|أبقار|الابقار|vache|vaches|cow|cows|قطيع|herd|troupeau|"
    r"خروف|خرفان|غنم|اغنام|نعجة|دجاج|دواجن|جمل|ناقة|ديك|داندو|حمام|سمك|حوت|"
    r"sheep|lamb|ewe|chicken|poultry|hen|camel|turkey|pigeon|fish|"
    r"mouton|brebis|poulet|poule|chameau|dinde|pigeon|poisson|"
    r"حوض|حظيرة|عنبر|pond|bassin|pen|coop|enclos|poulailler|"
    r"حمى|سخانة|سخونة|حرارة|اسهال|انتفاخ|تخمة|سعال|كحة|عرج|يعرج|جرح|ورم|ضرع|طفيليات|قراد|قمل|يطفو|زعانف|خياشيم|ياكلش|الشهية|"
    r"fever|fi[eè]vre|diarrh|bloat|ballonn|cough|toux|tousse|limp|boite|mastitis|mammite|udder|pis|"
    r"swelling|gonflement|wound|plaie|bleed|paralys|rash|parasite|ticks|lice|floating|flotte|fin\s+rot|nageoires|gill|branchies|"
    r"appetit|eating|mange|rumination|vomiting|vomissement|dehydrat|sneez|[eé]ternue|nasal|breath|respirat|antibiotic|antibiotique|vaccin|vet|v[eé]t[eé]rinaire|"
    r"\d{1,5})",
    re.IGNORECASE,
)


_ALERT_SUBJECT_RE = re.compile(
    r"(?:حليب|milk|lait|إنتاج|production|نمو|growth|تكاثر|repro|مالي|finance|"
    r"مخزون|stock|علف|feed|أعلاف|aliment)",
    re.IGNORECASE,
)


def build_format_clarification(text: str, lang: str) -> dict[str, Any] | None:
    """Return a localized clarification for a format/domain without a subject.

    Examples: ``"اعطيني المخطط"``, ``"un graphique"``, ``"تقرير"``,
    ``"مريض"``, ``"alerte"``.  The caller uses this before ``did_you_mean``
    so short ambiguous queries never suggest an unrelated veterinary topic.
    """
    norm = normalize_text(text)
    if not norm:
        return None

    def _actions(items: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for idx, (label, target, kind) in enumerate(items):
            out.append({
                "label": label,
                "kind": kind,
                "target": target,
                "primary": idx == 0,
            })
        return out

    if _CHART_RE.search(norm) and not _CHART_SUBJECT_RE.search(norm):
        reply = _loc(
            lang,
            "أي مخطط تريد؟ الحليب، النمو، أم التكاليف؟",
            "Quel graphique voulez-vous ? Lait, croissance ou coûts ?",
            "Which chart do you want? Milk, growth, or costs?",
        )
        return {
            "reply": reply,
            "action": "clarification",
            "data": {
                "status": "ok",
                "intent": "clarification",
                "group": "clarification",
                "entities": {},
                "lang": lang,
                "quick_actions": _actions([
                    (_loc(lang, "مخطط الحليب (7 أيام)", "Graphique du lait (7 j)", "Milk chart (7 days)"),
                     _loc(lang, "مخطط الحليب آخر 7 أيام", "Graphique du lait sur 7 jours", "Milk chart last 7 days"), "ask"),
                    (_loc(lang, "مخطط النمو", "Graphique de croissance", "Growth chart"),
                     _loc(lang, "أداء النمو", "Performances de croissance", "Growth performance"), "ask"),
                    (_loc(lang, "مخطط التكاليف", "Graphique des coûts", "Costs chart"),
                     _loc(lang, "التكاليف والهامش هذا الشهر", "Coûts et marge ce mois", "Costs and margin this month"), "ask"),
                ]),
            },
            "confidence": 0.55,
        }

    if _REPORT_RE.search(norm) and not _REPORT_SUBJECT_RE.search(norm):
        reply = _loc(
            lang,
            "أي تقرير تريد؟ يومي، أسبوعي، صحي، أم تكاثر؟",
            "Quel rapport voulez-vous ? Journalier, hebdomadaire, sanitaire ou reproduction ?",
            "Which report do you want? Daily, weekly, health, or reproduction?",
        )
        return {
            "reply": reply,
            "action": "clarification",
            "data": {
                "status": "ok",
                "intent": "clarification",
                "group": "clarification",
                "entities": {},
                "lang": lang,
                "quick_actions": _actions([
                    (_loc(lang, "تقرير يومي", "Rapport journalier", "Daily report"),
                     _loc(lang, "تقرير يومي للطباعة", "Rapport journalier à imprimer", "Daily printable report"), "ask"),
                    (_loc(lang, "تقرير أسبوعي", "Rapport hebdomadaire", "Weekly report"),
                     _loc(lang, "تقرير أسبوعي للطباعة", "Rapport hebdomadaire à imprimer", "Weekly printable report"), "ask"),
                    (_loc(lang, "تقرير صحي", "Rapport sanitaire", "Health report"),
                     _loc(lang, "تقرير صحة القطيع", "Rapport santé du troupeau", "Herd health report"), "ask"),
                    (_loc(lang, "تقرير التكاثر", "Rapport reproduction", "Reproduction report"),
                     _loc(lang, "مؤشرات التكاثر", "Indicateurs de reproduction", "Reproduction KPIs"), "ask"),
                ]),
            },
            "confidence": 0.55,
        }

    if _HEALTH_RE.search(norm) and not _HEALTH_SUBJECT_RE.search(norm):
        reply = _loc(
            lang,
            "هل تقصد الأبقار المريضة اليوم، تقرير الصحة، أم العلاج؟",
            "Voulez-vous les vaches malades aujourd’hui, le rapport sanitaire ou le traitement ?",
            "Do you mean sick cows today, the health report, or treatment?",
        )
        return {
            "reply": reply,
            "action": "clarification",
            "data": {
                "status": "ok",
                "intent": "clarification",
                "group": "clarification",
                "entities": {},
                "lang": lang,
                "quick_actions": _actions([
                    (_loc(lang, "الأبقار المريضة اليوم", "Vaches malades aujourd’hui", "Sick cows today"),
                     _loc(lang, "هل يوجد بقر مريض اليوم؟", "Y a-t-il des vaches malades aujourd’hui ?", "Do we have sick cows today?"), "ask"),
                    (_loc(lang, "تقرير الصحة", "Rapport sanitaire", "Health report"),
                     _loc(lang, "تقرير صحة القطيع", "Rapport santé du troupeau", "Herd health report"), "ask"),
                    (_loc(lang, "العلاج", "Traitement", "Treatment"),
                     _loc(lang, "ما هو علاج الأبقار المريضة", "Quel est le traitement des vaches malades", "What is the treatment for sick cows"), "ask"),
                ]),
            },
            "confidence": 0.55,
        }

    if _ALERT_RE.search(norm) and not _ALERT_SUBJECT_RE.search(norm):
        reply = _loc(
            lang,
            "هل تقصد التنبيهات العاجلة، المهام المفتوحة، أم التطعيمات القريبة؟",
            "Voulez-vous les alertes urgentes, les tâches ouvertes ou les vaccinations à venir ?",
            "Do you mean urgent alerts, open tasks, or upcoming vaccinations?",
        )
        return {
            "reply": reply,
            "action": "clarification",
            "data": {
                "status": "ok",
                "intent": "clarification",
                "group": "clarification",
                "entities": {},
                "lang": lang,
                "quick_actions": _actions([
                    (_loc(lang, "التنبيهات العاجلة", "Alertes urgentes", "Urgent alerts"),
                     _loc(lang, "التنبيهات العاجلة اليوم", "Alertes urgentes aujourd’hui", "Urgent alerts today"), "ask"),
                    (_loc(lang, "المهام المفتوحة", "Tâches ouvertes", "Open tasks"),
                     _loc(lang, "المهام المفتوحة اليوم", "Tâches ouvertes aujourd’hui", "Open tasks today"), "ask"),
                    (_loc(lang, "التطعيمات القريبة", "Vaccinations à venir", "Upcoming vaccinations"),
                     _loc(lang, "هل يوجد تطعيمات قريبة؟", "Y a-t-il des vaccinations à venir ?", "Are there upcoming vaccinations?"), "ask"),
                ]),
            },
            "confidence": 0.55,
        }

    # Ambiguous first-turn follow-up/compare/detail with no subject ("اعطيني التفاصيل", "قارن مع الشهر الماضي")
    if re.fullmatch(
        r"(?:اعطيني التفاصيل|التفاصيل|تفاصيل|قارن|مقارنه|قارن مع الشهر الماضي|"
        r"details|show details|compare|compare with last month|comparer|les details|donne les details)",
        norm,
        re.IGNORECASE,
    ):
        reply = _loc(
            lang,
            "بأي مجال يتعلق سؤالك؟ الحليب، الصحة، القطيع، أم التكاليف؟",
            "À quel domaine faites-vous référence ? Lait, santé, troupeau ou coûts ?",
            "Which area would you like to check? Milk, health, herd, or costs?",
        )
        return {
            "reply": reply,
            "action": "clarification",
            "data": {
                "status": "ok",
                "intent": "clarification",
                "group": "clarification",
                "entities": {},
                "lang": lang,
                "quick_actions": _actions([
                    (_loc(lang, "حالة الحليب", "Situation du lait", "Milk status"),
                     _loc(lang, "كيف حال الحليب اليوم؟", "Comment va la production de lait aujourd'hui ?", "How is milk production today?"), "ask"),
                    (_loc(lang, "الصحة والأبقار المريضة", "Santé et vaches malades", "Health & sick cows"),
                     _loc(lang, "هل يوجد بقر مريض اليوم؟", "Y a-t-il des vaches malades aujourd'hui ?", "Do we have sick cows today?"), "ask"),
                    (_loc(lang, "الأرباح والتكاليف", "Coûts et bénéfices", "Profit & costs"),
                     _loc(lang, "الأرباح والتكاليف هذا الشهر", "Coûts et bénéfices ce mois", "Profit and costs this month"), "ask"),
                ]),
            },
            "confidence": 0.55,
        }

    return None
