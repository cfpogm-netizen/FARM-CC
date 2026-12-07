"""Speech-act and semantic frame parsing."""
from __future__ import annotations

import re
from typing import Any, Callable

from ._common import (
    _has_phrase,
    normalize_text,
    semantic_tokens,
)

_EXISTENCE_PATTERNS = (
    "هل يوجد", "هل توجد", "هل لدينا", "هل عندنا", "هل هناك", "هل فيه",
    "يوجد", "توجد", "كاين", "فيش", "واش كاين", "عندنا",
    "y a t il", "ya t il", "est ce qu il y a", "est ce que nous avons", "avons nous",
    "existe t il", "on a des", "il y a des",
    "do we have", "are we having", "have we got", "is there any", "are there any", "is there", "are there",
)


_COUNT_PATTERNS = (
    "كم عدد", "كم", "شحال", "قداش",
    "combien", "nombre de", "quel est le nombre",
    "how many", "count of", "number of",
)


_FOLLOWUP_PATTERNS = (
    "ما هي", "ماهي", "ما هو", "ماهو", "شنو هي", "واش هما", "تفاصيل", "اكثر", "لها", "لهم", "منها", "منهم",
    "عددها", "عددهم", "اسماء", "ارقام", "اعرضهم", "اظهرهم", "السابق", "السابقه", "من التقرير", "في التقرير",
    "quels sont", "quelles sont", "lesquels", "lesquelles", "combien sont", "de ce rapport", "du rapport",
    "ceux la", "celles ci", "ces vaches", "ces evenements", "en tableau",
    "what are they", "what are the", "which ones", "from the report", "in the report",
    "show them", "list them", "how many are there",
)


def parse_semantic_frame(
    text: str,
    entities: dict[str, Any] | None = None,
    lang: str = "fr",
) -> dict[str, Any]:
    """Parse user message into a compositional semantic QueryFrame."""
    ents = dict(entities or {})
    norm = normalize_text(text)
    toks = semantic_tokens(text)
    tok_set = set(toks)

    has_sick = "sick" in tok_set or "mastitis" in tok_set or "fever" in tok_set or "treatment" in tok_set or "symptom" in tok_set
    has_withdrawal = "withdrawal" in tok_set
    has_vet_terms = "vet" in tok_set or bool(ents.get("has_vet_action"))
    has_clinical_symptoms = bool(ents.get("has_clinical_symptoms")) or ("symptom" in tok_set) or ("mastitis" in tok_set) or ("fever" in tok_set)
    has_health_terms = has_sick or has_withdrawal or has_vet_terms or has_clinical_symptoms or ("health" in tok_set) or bool(ents.get("has_health_signal"))
    has_cow_id = bool(ents.get("cow_id")) or bool(ents.get("animal_tag"))
    explicit_table_word = bool(tok_set & {"table", "list"})
    has_table_terms = explicit_table_word or (
        not has_cow_id
        and (
            bool(("show" in tok_set or "give" in tok_set) and ("ids" in tok_set or "names" in tok_set or "event" in tok_set))
            or bool("cow_count" in ents and ("cow" in tok_set or "herd" in tok_set))
        )
    )
    has_event_terms = "event" in tok_set
    has_alert_terms = "alert" in tok_set or "urgent" in tok_set
    has_task_terms = "task" in tok_set
    has_vaccine_terms = "vaccine" in tok_set
    has_cow_terms = "cow" in tok_set
    has_heifer_terms = "heifer" in tok_set
    has_calf_terms = "calf" in tok_set
    has_bull_terms = "bull" in tok_set
    non_cattle_species = next(
        (sp for sp in ("sheep", "goat", "camel", "horse", "poultry", "turkey", "pigeon", "fish") if sp in tok_set),
        None,
    )
    has_herd_terms = "herd" in tok_set
    has_finance_terms = "finance" in tok_set or bool(
        re.search(r"\b(?:da|dzd)\b|دج|دينار", norm)
    )
    has_feed_terms = "feed" in tok_set or "feed_stock" in tok_set
    has_milk_terms = "milk" in tok_set
    has_report_terms = "report" in tok_set
    has_repro_kpi_terms = bool(re.search(
        r"\b(?:kpi|kpis|conception|fertilite|ivv|calving interval|vwp)\b|معدل|نسبه|مؤشرات",
        norm,
    ))
    has_growth_terms = bool(re.search(r"\b(?:gmq|growth|croissance|poids|adg)\b|نمو|وزن|اوزان", norm))
    has_setting_terms = "setting_key" in ents

    filters: list[str] = []
    if has_sick or has_withdrawal:
        filters.append("sick")
    if "pregnant" in tok_set:
        filters.append("pregnant")
    if "dry" in tok_set:
        filters.append("dry")
    if "open" in tok_set:
        filters.append("open")
    if "lactating" in tok_set:
        filters.append("lactating")
    if "low" in tok_set and (has_milk_terms or has_cow_terms):
        filters.append("low_milk")
    if "urgent" in tok_set:
        filters.append("urgent")

    # Entity type resolution
    entity_type: str | None = None
    if has_event_terms:
        entity_type = "events"
    elif has_vaccine_terms:
        entity_type = "vaccines"
    elif has_task_terms:
        entity_type = "tasks"
    elif has_alert_terms and not (has_cow_terms and filters):
        entity_type = "alerts"
    elif non_cattle_species is not None:
        entity_type = f"species:{non_cattle_species}"
    elif has_bull_terms:
        entity_type = "bulls"
    elif has_cow_terms:
        entity_type = "cows"
    elif has_heifer_terms:
        entity_type = "heifers"
    elif has_calf_terms:
        entity_type = "calves"
    elif has_herd_terms:
        entity_type = "herd"

    # Speech act classification
    is_existence = _has_phrase(norm, _EXISTENCE_PATTERNS)
    is_count = _has_phrase(norm, _COUNT_PATTERNS)
    explicit_followup = _has_phrase(norm, _FOLLOWUP_PATTERNS)

    speech_act: str | None = None
    if has_table_terms:
        speech_act = "table_list"
    elif is_count:
        speech_act = "count"
    elif is_existence:
        speech_act = "existence"
    elif explicit_followup and (entity_type is not None or has_health_terms or has_table_terms):
        speech_act = "followup"

    # Limit (e.g. "جدول ل 15 بقرة" or "table for 15 cows")
    limit: int | None = None
    if ents.get("cow_count"):
        limit = int(ents["cow_count"])
    else:
        m_lim = re.search(
            r"(?:ل|لـ|top|first|premiers?|premieres?|de|pour|for|of)?\s*(\d{1,3})\s*(?:cow|rows?|بقره|بقر|ابقار|vache)",
            norm,
        )
        if m_lim:
            limit = max(1, min(200, int(m_lim.group(1))))

    is_today = ("today" in tok_set) or ents.get("period") == "daily"
    timeframe_days: int | None = None
    if ents.get("days"):
        timeframe_days = int(ents["days"])
    elif "week" in tok_set or "weekly" in tok_set or ents.get("timeframe") == "this_week":
        timeframe_days = 7
    elif "month" in tok_set or "monthly" in tok_set or ents.get("timeframe") == "this_month":
        timeframe_days = 30
    elif is_today:
        timeframe_days = 1

    content_toks = [t for t in toks if len(t) > 1 and not t.isdigit()]

    return {
        "raw": text,
        "norm": norm,
        "lang": lang,
        "tokens": toks,
        "token_set": tok_set,
        "speech_act": speech_act,
        "entity_type": entity_type,
        "filters": filters,
        "limit": limit,
        "is_today": is_today,
        "timeframe_days": timeframe_days,
        "explicit_followup": explicit_followup,
        "has_sick": has_sick,
        "has_vet_terms": has_vet_terms,
        "has_clinical_symptoms": has_clinical_symptoms,
        "has_health_signal": bool(ents.get("has_health_signal")) or has_clinical_symptoms or has_vet_terms,
        "has_health_terms": has_health_terms,
        "has_table_terms": has_table_terms,
        "has_event_terms": has_event_terms,
        "has_alert_terms": has_alert_terms,
        "has_task_terms": has_task_terms,
        "has_vaccine_terms": has_vaccine_terms,
        "has_cow_terms": has_cow_terms,
        "has_heifer_terms": has_heifer_terms,
        "has_calf_terms": has_calf_terms,
        "has_bull_terms": has_bull_terms,
        "non_cattle_species": non_cattle_species,
        "has_herd_terms": has_herd_terms,
        "has_finance_terms": has_finance_terms,
        "has_feed_terms": has_feed_terms,
        "has_milk_terms": has_milk_terms,
        "has_report_terms": has_report_terms,
        "has_repro_kpi_terms": has_repro_kpi_terms,
        "has_growth_terms": has_growth_terms,
        "has_setting_terms": has_setting_terms,
        "has_specific_cow": bool(ents.get("cow_id")) or bool(ents.get("animal_tag")),
        "has_habitat": bool(ents.get("habitat_name")),
        "content_token_count": len(content_toks),
    }


def is_intent_vetoed(
    intent_name: str,
    frame: dict[str, Any],
    entities: dict[str, Any] | None = None,
) -> bool:
    """Block clearly incompatible neural/lexical intent candidates."""
    iid = str(intent_name or "")
    if iid in {"cost_margin", "calculate_profit", "daily_profit_report"}:
        if (
            (frame["has_health_terms"] or frame["has_table_terms"] or frame["has_event_terms"])
            and not frame["has_finance_terms"]
        ):
            return True
    if iid == "feed_cost":
        if (
            (frame["has_table_terms"] or frame["has_health_terms"] or frame["has_event_terms"] or bool(frame["filters"]))
            and not (frame["has_feed_terms"] or frame["has_finance_terms"])
        ):
            return True
    if iid in {"milk_average", "milk_production", "milk_chart"}:
        if (
            (frame["has_health_terms"] or frame["has_event_terms"] or frame["has_table_terms"])
            and not frame["has_milk_terms"]
        ):
            return True
    if iid == "evaluate_farm_operations":
        # A feed-stock / ration fragment ("stck dalimentation") is not a full
        # farm audit; without an explicit audit/evaluation cue, drop this class
        # so the query can land in did_you_mean or the feed intent.
        if frame["has_feed_terms"] and not re.search(
            r"(?:audit|evalu|diagnostic|assessment|bilan|قيّم|تقييم|تشخيص|نقاط الخلل|اداء|أداء)",
            frame["norm"],
            re.IGNORECASE,
        ):
            return True
    if iid == "cow_health_report":
        if frame.get("non_cattle_species") is not None:
            return True
    if iid == "health_analysis":
        if (
            not frame.get("has_clinical_symptoms")
            and not frame.get("has_vet_terms")
            and not frame.get("has_specific_cow")
            and not frame.get("has_habitat")
            and frame.get("non_cattle_species") is None
            and frame.get("speech_act") in {"count", "existence", "table_list", "followup"}
        ):
            return True
    if iid == "cow_lookup":
        if frame.get("has_clinical_symptoms") or frame.get("has_vet_terms") or frame.get("non_cattle_species"):
            return True
    if iid == "update_setting":
        if (frame.get("has_clinical_symptoms") or frame.get("has_health_signal")) and not (entities or {}).get("setting_key"):
            return True
    if iid == "urgent_alerts":
        if frame.get("has_clinical_symptoms") and not re.search(
            r"(?:withdrawal|attente|انتظار|overdue|retard|متاخر|calving|velage|ولاده|task|tache|مهم)",
            frame["norm"],
            re.IGNORECASE,
        ):
            return True
    return False
