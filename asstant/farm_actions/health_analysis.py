"""Read-only animal health lookup + structured Animal Health Report action."""
from __future__ import annotations

import re
from typing import Any

from ._common import _detect_lang, _find_cow_row, _render, _resolve_today
from ._farm_context import _SPECIES_NAMES, _calc_age_str, _loc, _lookup_farm_context, _safe_one, _safe_rows
from .diagnosis import (
    _DISCLAIMERS,
    _KB_SPECIES_MAP,
    _SPECIES_DETECT_RE,
    _engine,
    _engine_paths,
    _kb_query,
)

# Multilingual symptom -> English vet KB terms covering General, Digestive,
# Respiratory/Mobility, Mammary/Skin/Aquatic, and Vet Action categories.
_SYMPTOM_KB_HINTS: dict[str, str] = {
    "sick": "lethargy anorexia weakness",
    "fever": "fever high temperature pyrexia",
    "infection": "infection inflammation sepsis abscess",
    "pain": "pain colic discomfort",
    "swelling": "swelling edema inflammation lump",
    "wound": "wound lesion injury trauma",
    "weakness": "weakness lethargy depression fatigue",
    "weight_loss": "weight loss emaciation wasting",
    "quarantine": "contagious outbreak isolation",
    "appetite_loss": "anorexia loss of appetite off feed not eating",
    "bloating": "bloat ruminal tympany distended abdomen",
    "diarrhea": "diarrhea watery scours enteritis",
    "constipation": "constipation impaction",
    "vomiting": "vomiting regurgitation",
    "dehydration": "dehydration sunken eyes",
    "rumination_stopped": "rumen stasis stopped rumination acidosis",
    "cough": "cough coughing respiratory pneumonia",
    "sneezing": "sneezing nasal respiratory",
    "nasal_discharge": "nasal discharge mucus rhinitis",
    "breathing_difficulty": "dyspnea labored breathing respiratory distress",
    "lameness": "lameness limping foot rot hoof lesion",
    "paralysis": "paralysis downer recumbent unable to stand hypocalcemia",
    "mastitis": "mastitis udder infection",
    "udder_swelling": "mastitis swollen hard udder",
    "blood_in_milk": "mastitis blood clots in milk",
    "production_drop": "milk drop egg drop reduced yield",
    "skin_rash": "skin lesions scabs rash pox lumpy skin",
    "hair_feather_loss": "alopecia hair loss feather loss mange mites",
    "parasites": "parasites ticks lice mites worms",
    "fish_floating": "swim bladder floating buoyancy loss",
    "fin_rot": "fin rot bacterial aeromonas ulcer",
    "gill_issue": "gill rot hypoxia respiratory gill parasite",
}


_KB_SPECIES_MAP: dict[str, str] = {
    "cows": "cow",
    "sheep": "sheep",
    "chicken": "chicken",
    "turkey": "chicken",
    "pigeons": "chicken",
    "camels": "cow",
}

_SPECIES_DETECT_RE: tuple[tuple[str, str], ...] = (
    ("turkey", r"\b(?:turkeys?|dindes?|dindons?)\b|ديك\s*رومي|الديك\s*الرومي|داندو"),
    ("pigeons", r"\b(?:pigeons?|doves?|colombes?)\b|حمام|حمامة|حمامه"),
    ("fish", r"\b(?:fish(?:es)?|tilapia|carp|trout|catfish|poissons?|aquaculture|pisciculture)\b|سمك|اسماك|أسماك|سمكة|سمكه|حوت"),
    ("camels", r"\b(?:camels?|dromedary|chameaux?|chamelles?|dromadaires?)\b|جمل|جمال|ناقة|ناقه|ابل|إبل"),
    ("sheep", r"\b(?:sheep|lambs?|ewes?|rams?|ovine?s?|moutons?|brebis|agneaux?|ovins?)\b|خروف|خرفان|نعجة|نعجه|كبش|غنم|أغنام|اغنام"),
    ("chicken", r"\b(?:chickens?|hens?|roosters?|broilers?|layers?|poultry|poulets?|poules?|coqs?|poussins?|volailles?)\b|دجاج|دجاجة|دجاجه|دواجن|فراخ|كتاكيت"),
    ("cows", r"\b(?:cows?|cattle|heifers?|calves?|calf|bovins?|vaches?|g[eé]nisses?|veaux?)\b|بقرة|بقره|بقر|أبقار|ابقار|عجلة|عجله|عجل|عجول"),
)

_SYMPTOM_LABELS: dict[str, dict[str, str]] = {
    "sick": {"en": "general illness", "fr": "état malade", "ar": "أعراض مرضية عامة"},
    "fever": {"en": "fever / elevated temperature", "fr": "fièvre / température élevée", "ar": "حمى / ارتفاع الحرارة"},
    "infection": {"en": "infection / inflammation", "fr": "infection / inflammation", "ar": "عدوى / التهاب"},
    "pain": {"en": "pain", "fr": "douleur", "ar": "ألم"},
    "swelling": {"en": "swelling", "fr": "gonflement", "ar": "انتفاخ / تورم"},
    "wound": {"en": "wound / injury", "fr": "plaie / blessure", "ar": "جرح / إصابة"},
    "weakness": {"en": "weakness / fatigue", "fr": "faiblesse / abattement", "ar": "ضعف / خمول"},
    "weight_loss": {"en": "weight loss", "fr": "perte de poids", "ar": "نقص الوزن"},
    "quarantine": {"en": "isolation check", "fr": "isolement / quarantaine", "ar": "عزل / حجر صحي"},
    "appetite_loss": {"en": "loss of appetite", "fr": "perte d'appétit", "ar": "فقدان الشهية"},
    "bloating": {"en": "bloating", "fr": "ballonnement", "ar": "انتفاخ البطن / تخمة"},
    "diarrhea": {"en": "diarrhea", "fr": "diarrhée", "ar": "إسهال"},
    "constipation": {"en": "constipation", "fr": "constipation", "ar": "إمساك"},
    "vomiting": {"en": "vomiting", "fr": "vomissement", "ar": "قيء"},
    "dehydration": {"en": "dehydration", "fr": "déshydratation", "ar": "جفاف"},
    "rumination_stopped": {"en": "stopped rumination", "fr": "arrêt de la rumination", "ar": "توقف الاجترار"},
    "cough": {"en": "coughing", "fr": "toux", "ar": "سعال / كحة"},
    "sneezing": {"en": "sneezing", "fr": "éternuement", "ar": "عطس"},
    "nasal_discharge": {"en": "nasal discharge", "fr": "écoulement nasal", "ar": "سيلان الأنف"},
    "breathing_difficulty": {"en": "breathing difficulty", "fr": "difficulté respiratoire", "ar": "صعوبة التنفس"},
    "lameness": {"en": "limping / lameness", "fr": "boiterie", "ar": "عرج"},
    "paralysis": {"en": "unable to stand / paralysis", "fr": "paralysie / décubitus", "ar": "شلل / عدم القدرة على الوقوف"},
    "mastitis": {"en": "mastitis", "fr": "mammite", "ar": "التهاب الضرع"},
    "udder_swelling": {"en": "udder swelling", "fr": "gonflement du pis", "ar": "تورم الضرع"},
    "blood_in_milk": {"en": "blood/clots in milk", "fr": "sang dans le lait", "ar": "دم في الحليب"},
    "production_drop": {"en": "drop in production", "fr": "baisse de production", "ar": "انخفاض الإنتاج"},
    "skin_rash": {"en": "skin rash / lesions", "fr": "éruption cutanée", "ar": "طفح جلدي / بثور"},
    "hair_feather_loss": {"en": "hair/feather loss", "fr": "perte de poils/plumes", "ar": "تساقط الشعر/الريش"},
    "parasites": {"en": "parasites / ticks / lice", "fr": "parasites / tiques / poux", "ar": "طفيليات / قراد / قمل"},
    "fish_floating": {"en": "fish floating / buoyancy issue", "fr": "poisson qui flotte", "ar": "طفو السمك"},
    "fin_rot": {"en": "fin rot", "fr": "pourriture des nageoires", "ar": "تعفن الزعانف"},
    "gill_issue": {"en": "gill / oxygen stress", "fr": "atteinte des branchies", "ar": "مشكلة الخياشيم"},
}


def _urgency_text(level: str, lang: str) -> str:
    m = {
        "critical_notifiable": _loc(lang, "حرج (يستلزم التبليغ)", "Critique (déclaration obligatoire)", "Critical (notifiable)"),
        "high": _loc(lang, "مرتفع", "Élevée", "High"),
        "medium": _loc(lang, "متوسط", "Moyenne", "Medium"),
        "low": _loc(lang, "منخفض", "Faible", "Low"),
    }
    return m.get(level, m["medium"])


def _detect_species_code(entities: dict[str, Any], message: str) -> str:
    sp = str(entities.get("species") or "").strip().lower()
    if sp in _SPECIES_NAMES:
        return sp
    low = str(message or "").lower()
    for code, pat in _SPECIES_DETECT_RE:
        if re.search(pat, low, re.IGNORECASE):
            return code
    return "cows"


def _aquatic_fish_causes(symptoms: list[str], pen: dict[str, Any] | None, lang: str) -> list[dict[str, Any]]:
    causes: list[dict[str, Any]] = []
    sym_set = set(symptoms)
    do_val = float(pen["dissolved_oxygen"]) if pen and pen.get("dissolved_oxygen") is not None else None
    ph_val = float(pen["water_ph"]) if pen and pen.get("water_ph") is not None else None
    temp_val = float(pen["water_temp_c"]) if pen and pen.get("water_temp_c") is not None else None

    if "fin_rot" in sym_set or "wound" in sym_set or "infection" in sym_set:
        causes.append({
            "id": "fish_fin_rot",
            "name": _loc(lang, "تعفن الزعانف البكتيري (Aeromonas / Flavobacterium)", "Pourriture bactérienne des nageoires (Aeromonas)", "Bacterial Fin Rot (Aeromonas / Flavobacterium)"),
            "likelihood": _loc(lang, "مرتفعة", "Élevée", "High"),
            "urgency": "high",
            "reason": _loc(lang, "تطابق تآكل الزعانف أو التقرحات الجلدية مع عدوى بكتيرية شائعة في الأحواض.", "Correspond aux nageoires abîmées/ulcères souvent liés au stress de qualité d'eau.", "Matches frayed fins/lesions typically triggered by water quality stress or overcrowding."),
        })
    if "gill_issue" in sym_set or "breathing_difficulty" in sym_set or (do_val is not None and do_val < 5.0):
        do_note = f" (O2={do_val} mg/L)" if do_val is not None else ""
        causes.append({
            "id": "fish_hypoxia_gill",
            "name": _loc(lang, f"نقص الأكسجين / التهاب الخياشيم{do_note}", f"Hypoxie / Atteinte branchiale{do_note}", f"Hypoxia / Gill Stress or Gill Rot{do_note}"),
            "likelihood": _loc(lang, "مرتفعة", "Élevée", "High"),
            "urgency": "high",
            "reason": _loc(lang, "أعراض الخياشيم أو اللهاث على السطح تشير إلى انخفاض الأكسجين المذاب أو ارتفاع الأمونيا.", "Les signes branchiaux ou poissons en surface indiquent un déficit en O₂ dissous ou pic d'ammoniac.", "Gill signs or surface gasping indicate low dissolved oxygen, high ammonia, or gill parasites."),
        })
    if "fish_floating" in sym_set:
        causes.append({
            "id": "fish_swim_bladder",
            "name": _loc(lang, "اضطراب المثانة الهوائية / عدوى جهازية", "Trouble de la vessie natatoire / infection", "Swim Bladder Disorder / Systemic Infection"),
            "likelihood": _loc(lang, "متوسطة إلى مرتفعة", "Moyenne à élevée", "Moderate-High"),
            "urgency": "medium",
            "reason": _loc(lang, "طفو السمك وفقدان التوازن يرتبطان بالتهاب المثانة الهوائية أو سوء الهضم أو تغير الحرارة.", "Le flottement dorsal est lié à une atteinte de la vessie natatoire, gaz digestif ou choc thermique.", "Floating or loss of equilibrium reflects swim bladder inflammation, feed bloat, or thermal shock."),
        })
    if "parasites" in sym_set or "skin_rash" in sym_set or len(causes) < 2:
        ph_note = f" (pH={ph_val}, T={temp_val}°C)" if ph_val is not None or temp_val is not None else ""
        causes.append({
            "id": "fish_water_parasite",
            "name": _loc(lang, f"طفيليات خارجية أو إجهاد جودة المياه{ph_note}", f"Parasitose externe / Stress physico-chimique{ph_note}", f"External Parasites / Water Chemistry Stress{ph_note}"),
            "likelihood": _loc(lang, "متوسطة", "Moyenne", "Moderate"),
            "urgency": "medium",
            "reason": _loc(lang, "يجب التحقق من نسبة الأمونيا والنتريت والـ pH ودرجة الحرارة لاستبعاد التسمم المائي.", "Vérifiez NH₃/NO₂, pH et température pour écarter une toxicité hydrique ou parasitose.", "Verify ammonia/nitrite, pH, and temperature to rule out chemical stress or external parasites."),
        })
    return causes[:4]


def _camel_overlays(symptoms: list[str], lang: str) -> list[dict[str, Any]]:
    sym_set = set(symptoms)
    out: list[dict[str, Any]] = []
    if "parasites" in sym_set or "skin_rash" in sym_set or "hair_feather_loss" in sym_set:
        out.append({
            "id": "camel_mange_ticks",
            "name": _loc(lang, "الجرب أو الطفيليات الخارجية (قراد/قمل)", "Gale du dromadaire / Ectoparasites", "Camel Mange / Tick & Lice Infestation"),
            "likelihood": _loc(lang, "مرتفعة", "Élevée", "High"),
            "urgency": "medium",
            "reason": _loc(lang, "شائع عند تساقط الوبر والطفح الجلدي أو وجود القراد، وقد ينقل أمراض الدم.", "Fréquent lors de chute de poils, croûtes et présence de tiques.", "Common with hair loss, crusts, and ticks; ticks can also transmit blood parasites."),
        })
    if "fever" in sym_set or "weakness" in sym_set or "weight_loss" in sym_set:
        out.append({
            "id": "camel_trypanosomiasis",
            "name": _loc(lang, "داء المثقبيات (الذباب/السورا)", "Trypanosomose cameline (Surra)", "Camel Trypanosomiasis (Surra)"),
            "likelihood": _loc(lang, "متوسطة إلى مرتفعة", "Moyenne à élevée", "Moderate-High"),
            "urgency": "high",
            "reason": _loc(lang, "الحمى والهزال المزمن وضعف الشهية في الإبل تستدعي فحص دم للطفيليات.", "Fièvre intermittente, amaigrissement et anémie justifient un frottis sanguin.", "Fever, progressive wasting, and lethargy in camels warrant blood smear screening."),
        })
    return out


def _build_ranked_causes(
    *,
    species: str,
    symptoms: list[str],
    message: str,
    ctx_data: dict[str, Any],
    lang: str,
) -> list[dict[str, Any]]:
    if species == "fish":
        return _aquatic_fish_causes(symptoms, ctx_data.get("pen_record"), lang)

    eng = _engine()
    kb_species = _KB_SPECIES_MAP.get(species, "cow")
    hint_words = [_SYMPTOM_KB_HINTS[s] for s in symptoms if s in _SYMPTOM_KB_HINTS]
    if ctx_data.get("latest_scc") and float(ctx_data["latest_scc"]) >= 200000:
        hint_words.append("mastitis somatic cell count")
    if ctx_data.get("prod_drop_pct") is not None and float(ctx_data["prod_drop_pct"]) <= -12.0:
        hint_words.append("milk drop yield loss")
    if ctx_data.get("recent_feeds") and any(s in {"bloating", "diarrhea", "rumination_stopped"} for s in symptoms):
        hint_words.append("acidosis bloat diet change")

    kb_query = f"{_kb_query(message)} {' '.join(hint_words)}".strip()
    causes: list[dict[str, Any]] = []
    if species == "camels":
        causes.extend(_camel_overlays(symptoms, lang))

    if eng is not None and kb_species in {"cow", "sheep", "chicken"}:
        kb_syms = [s for s in symptoms if s not in {"sick", "symptoms"}]
        if "udder_swelling" in kb_syms or "blood_in_milk" in kb_syms:
            kb_syms.append("mastitis")
        if "production_drop" in kb_syms and kb_species in {"cow", "sheep"}:
            kb_syms.append("milk_drop")
        elif "production_drop" in kb_syms and kb_species == "chicken":
            kb_syms.append("egg_drop")
        try:
            res = eng.diagnose(kb_species, symptoms=kb_syms, notes=kb_query, top_k=8)
        except Exception:
            res = []

        med_blob = " ".join(
            f"{m.get('event_type') or ''} {m.get('details') or ''} {m.get('title') or ''}"
            for m in (ctx_data.get("medical_events") or [])
        ).lower()
        has_high_scc = bool(ctx_data.get("latest_scc") and float(ctx_data["latest_scc"]) >= 200000)
        has_mammary_syms = bool(set(symptoms) & {"mastitis", "udder_swelling", "blood_in_milk"})

        rescored: list[tuple[float, Any]] = []
        for r in res:
            conf = float(r.confidence)
            if conf <= 0.01:
                continue
            dname_low = r.disease_name.lower()
            bonus = 0.0
            if "mastitis" in dname_low:
                if has_high_scc:
                    bonus += 0.25
                if has_mammary_syms:
                    bonus += 0.22
                if "mastitis" in med_blob:
                    bonus += 0.15
            if ("acidosis" in dname_low or "bloat" in dname_low or "ketosis" in dname_low) and ctx_data.get("recent_feeds"):
                if set(symptoms) & {"bloating", "rumination_stopped", "appetite_loss", "diarrhea"}:
                    bonus += 0.10
            if ("respir" in dname_low or "pneumon" in dname_low) and (set(symptoms) & {"cough", "nasal_discharge", "breathing_difficulty"}):
                bonus += 0.12
            if ("foot" in dname_low or "lameness" in dname_low or "hypocalc" in dname_low) and (set(symptoms) & {"lameness", "paralysis"}):
                bonus += 0.12
            rescored.append((min(0.95, conf + bonus), r))
        rescored.sort(key=lambda item: (-item[0], item[1].disease_name))

        seen_names = {c["name"].lower() for c in causes}
        for eff_conf, r in rescored:
            if len(causes) >= 4:
                break
            if r.disease_name.lower() in seen_names:
                continue
            seen_names.add(r.disease_name.lower())
            pct = max(5, min(95, round(eff_conf * 100)))
            # Ground reason in farm records + symptoms
            ground_bits: list[str] = []
            if "mastitis" in r.disease_name.lower() and ctx_data.get("latest_scc"):
                ground_bits.append(
                    _loc(lang, f"SCC مرتفع ({int(ctx_data['latest_scc'])})", f"CCS élevé ({int(ctx_data['latest_scc'])})", f"elevated SCC ({int(ctx_data['latest_scc'])})")
                )
            if "mastitis" in r.disease_name.lower() and "mastitis" in med_blob:
                ground_bits.append(
                    _loc(lang, "سوابق التهاب الضرع مسجلة", "antécédent de mammite enregistré", "prior mastitis on record")
                )
            if ctx_data.get("prod_drop_pct") is not None and float(ctx_data["prod_drop_pct"]) <= -10.0:
                ground_bits.append(
                    _loc(lang, f"تراجع الإنتاج {ctx_data['prod_drop_pct']}%", f"baisse prod. {ctx_data['prod_drop_pct']}%", f"output drop {ctx_data['prod_drop_pct']}%")
                )
            if ctx_data.get("recent_pen_events"):
                ground_bits.append(
                    _loc(lang, f"{len(ctx_data['recent_pen_events'])} حالة قريبة بالحظيرة", f"{len(ctx_data['recent_pen_events'])} cas récents en enclos", f"{len(ctx_data['recent_pen_events'])} recent pen event(s)")
                )
            ground_txt = ("; ".join(ground_bits) + ". ") if ground_bits else ""
            causes.append({
                "id": r.disease_id,
                "name": r.disease_name,
                "likelihood": f"{pct}%",
                "urgency": r.urgency_level,
                "reason": ground_txt + _loc(
                    lang,
                    f"يطابق الأعراض المسجلة؛ الأولوية {_urgency_text(r.urgency_level, lang)}.",
                    f"Compatible avec les symptômes décrits ; urgence {_urgency_text(r.urgency_level, lang)}.",
                    f"Matches reported signs ({_urgency_text(r.urgency_level, lang)} urgency).",
                ),
                "treatment_hint": r.treatment_methods,
            })

    # Symptom-grounded differential fallbacks when offline KB returned fewer than 2 non-zero matches
    sym_set = set(symptoms)
    fallback_pool: list[dict[str, Any]] = []
    if sym_set & {"bloating", "appetite_loss", "diarrhea", "rumination_stopped", "constipation", "vomiting"}:
        fallback_pool.append({
            "id": "digestive_acidosis_enteritis",
            "name": _loc(lang, "اضطراب هضمي / حماض أو تخمة كرش", "Trouble digestif / Acidose ou météorisation", "Digestive Upset / Acidosis or Enteritis"),
            "likelihood": _loc(lang, "متوسطة إلى مرتفعة", "Moyenne à élevée", "Moderate-High"),
            "urgency": "high" if "bloating" in sym_set else "medium",
            "reason": _loc(lang, "ترتبط أعراض الشهية والهضم بتغير العليقة أو التخمر غير المتوازن.", "Lié aux troubles d'appétit/rumination ou transition alimentaire récente.", "Appetite, bloat, or scour signs often follow diet shifts or enteritis."),
        })
    if sym_set & {"cough", "sneezing", "nasal_discharge", "breathing_difficulty"}:
        fallback_pool.append({
            "id": "respiratory_complex",
            "name": _loc(lang, "عدوى تنفسية (التهاب رئوي / شعبي)", "Complexe respiratoire / Pneumonie", "Respiratory Tract Infection / Pneumonia"),
            "likelihood": _loc(lang, "متوسطة إلى مرتفعة", "Moyenne à élevée", "Moderate-High"),
            "urgency": "high" if "breathing_difficulty" in sym_set else "medium",
            "reason": _loc(lang, "السعال والإفرازات وضيق التنفس تستدعي فحص التهوية والحرارة.", "Toux, jetage ou dyspnée nécessitent isolement et contrôle de la ventilation.", "Cough, nasal discharge, or dyspnea warrant lung auscultation and isolation."),
        })
    if sym_set & {"lameness", "paralysis"}:
        fallback_pool.append({
            "id": "locomotor_hoof_metabolic",
            "name": _loc(lang, "إصابة قوائم / تعفن الظلف أو نقص الكالسيوم", "Boiterie podale (panaris) / Hypocalcémie", "Hoof Infection / Locomotor Stress or Hypocalcemia"),
            "likelihood": _loc(lang, "متوسطة إلى مرتفعة", "Moyenne à élevée", "Moderate-High"),
            "urgency": "high" if "paralysis" in sym_set else "medium",
            "reason": _loc(lang, "يتطلب فحص الأظلاف والأرضية ومعادن الجسم.", "Vérifier l'état des sabots, la litière et le statut minéral.", "Check hooves, flooring, and mineral status if unable to rise."),
        })
    if sym_set & {"mastitis", "udder_swelling", "blood_in_milk", "production_drop"}:
        fallback_pool.append({
            "id": "mammary_mastitis_stress",
            "name": _loc(lang, "التهاب ضرع سريري أو تحت سريري", "Mammite clinique / subclinique", "Clinical / Subclinical Mastitis"),
            "likelihood": _loc(lang, "مرتفعة", "Élevée", "High"),
            "urgency": "high",
            "reason": _loc(lang, "تورم الضرع وتغير الحليب أو نقص الإنتاج مؤشرات مباشرة للالتهاب.", "Gonflement du pis, sang/grumeaux ou baisse de lait orientent vers une mammite.", "Udder swelling, blood clots, or milk drop strongly suggest mastitis."),
        })
    if not fallback_pool or len(causes) + len(fallback_pool) < 2:
        fallback_pool.append({
            "id": "generic_stress_metabolic",
            "name": _loc(lang, "إجهاد غذائي أو عدوى موضعية", "Stress nutritionnel / Infection débutante", "Nutritional Stress or Early Localized Infection"),
            "likelihood": _loc(lang, "متوسطة", "Moyenne", "Moderate"),
            "urgency": "medium",
            "reason": _loc(lang, "تغير العلف أو جودة المياه أو الإجهاد البيئي قد يفسر الأعراض.", "Un changement de ration, d'eau ou un stress d'ambiance peut contribuer.", "Recent diet shift, water stress, or environmental factors may contribute."),
        })
        fallback_pool.append({
            "id": "parasitic_metabolic_check",
            "name": _loc(lang, "طفيليات داخلية أو نقص عناصر معدنية", "Parasitisme interne / Carence minérale", "Internal Parasitism or Mineral Deficiency"),
            "likelihood": _loc(lang, "محتملة", "Possible", "Possible"),
            "urgency": "low",
            "reason": _loc(lang, "الضعف أو فقدان الوزن قد ينتج عن طفيليات مزمنة أو نقص الأملاح.", "Une faiblesse ou perte d'état oriente vers un déparasitage ou bilan minéral.", "Weakness, weight loss, or coat changes can reflect parasites or trace deficiencies."),
        })
    seen_ids = {c["id"] for c in causes}
    for fb in fallback_pool:
        if len(causes) >= 3:
            break
        if fb["id"] not in seen_ids:
            causes.append(fb)
            seen_ids.add(fb["id"])
    return causes[:4]


def analyze_animal_health(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Read-only Farm Health lookup -> concise, localized Animal Health Report."""
    db = context.get("db")
    lang = _detect_lang(context)
    today = _resolve_today(context)
    message = str(context.get("message") or "").strip()

    species = _detect_species_code(entities, message)
    symptoms = list(entities.get("symptoms") or [])
    ctx_data = _lookup_farm_context(db, species, entities, today, lang)
    resolved_species = ctx_data["species"]
    causes = _build_ranked_causes(
        species=resolved_species,
        symptoms=symptoms,
        message=message,
        ctx_data=ctx_data,
        lang=lang,
    )

    # 1. Animal & Context Summary
    ar = ctx_data.get("animal_record")
    pen = ctx_data.get("pen_record")
    tag_lbl = ctx_data.get("tag") or _loc(lang, "قطيع / مجموعة", "Lot / Groupe", "Herd / Batch")
    pen_lbl = (ar or {}).get("pen_label") or (pen or {}).get("name") or (pen or {}).get("code") or _loc(lang, "غير محدد", "Non précisé", "Unassigned")
    breed_lbl = (ar or {}).get("breed") or "—"
    age_lbl = (ar or {}).get("age") or "—"
    wt_val = (ar or {}).get("weight_kg")
    wt_lbl = f"{wt_val} kg" if wt_val is not None else "—"

    wd_list = ctx_data.get("active_withdrawals") or []
    vac_list = ctx_data.get("vaccinations") or []
    med_list = ctx_data.get("medical_events") or []
    feed_list = ctx_data.get("recent_feeds") or []

    history_bits: list[str] = []
    if med_list:
        last_ev = med_list[0]
        last_det = str(last_ev.get("details") or last_ev.get("title") or last_ev.get("event_type") or "")[:60]
        history_bits.append(_loc(lang, f"آخر سجل ({last_ev.get('event_date')}): {last_det}", f"Dernier antécédent ({last_ev.get('event_date')}) : {last_det}", f"Last history ({last_ev.get('event_date')}): {last_det}"))
    else:
        history_bits.append(_loc(lang, "لا توجد سوابق مرضية مسجلة", "Aucun antécédent médical enregistré", "No prior illness recorded"))
    if vac_list:
        history_bits.append(_loc(lang, f"تطعيم: {vac_list[0].get('event_date')}", f"Vaccin : {vac_list[0].get('event_date')}", f"Vaccinated: {vac_list[0].get('event_date')}"))
    if wd_list:
        history_bits.append(_loc(lang, f"⏳ فترة انتظار سارية حتى {wd_list[0].get('withdrawal_until')}", f"⏳ Délai d'attente actif jusqu'au {wd_list[0].get('withdrawal_until')}", f"⏳ Active withdrawal until {wd_list[0].get('withdrawal_until')}"))
    if ctx_data.get("prod_summary"):
        history_bits.append(_loc(lang, f"الإنتاج: {ctx_data['prod_summary']}", f"Production : {ctx_data['prod_summary']}", f"Production: {ctx_data['prod_summary']}"))
    if feed_list:
        history_bits.append(_loc(lang, f"آخر علف ({feed_list[0].get('log_date')}): {feed_list[0].get('feed_name')}", f"Aliment récent ({feed_list[0].get('log_date')}) : {feed_list[0].get('feed_name')}", f"Recent feed ({feed_list[0].get('log_date')}): {feed_list[0].get('feed_name')}"))

    # 2. Enclosure / Herd Risk
    pen_events = ctx_data.get("recent_pen_events") or []
    notifiable = any(c.get("urgency") == "critical_notifiable" for c in causes)
    high_contagion_syms = bool(set(symptoms) & {"fever", "diarrhea", "cough", "sneezing", "nasal_discharge", "skin_rash", "fin_rot", "parasites", "quarantine"})
    isolate_advised = notifiable or high_contagion_syms or len(pen_events) >= 2
    if notifiable or len(pen_events) >= 2:
        risk_level = "high"
    elif isolate_advised or resolved_species == "fish":
        risk_level = "medium"
    else:
        risk_level = "low"

    occ_txt = f" ({ctx_data['pen_occupancy']})" if ctx_data.get("pen_occupancy") else ""
    if isolate_advised:
        herd_risk_summary = _loc(
            lang,
            f"خطر انتقال داخل {pen_lbl}{occ_txt}: يُنصح بالعزل الفوري والمراقبة. ({len(pen_events)} حالة حديثة خلال 14 يومًا).",
            f"Risque pour {pen_lbl}{occ_txt} : isolement recommandé dès maintenant ({len(pen_events)} événement(s) récent(s) sur 14 j).",
            f"Enclosure risk in {pen_lbl}{occ_txt}: immediate isolation & monitoring advised ({len(pen_events)} event(s) in last 14d).",
        )
    else:
        herd_risk_summary = _loc(
            lang,
            f"خطر العدوى في {pen_lbl}{occ_txt} منخفض حاليًا ({len(pen_events)} حالة حديثة)؛ راقب باقي الحيوانات 48 ساعة.",
            f"Risque collectif modéré/faible dans {pen_lbl}{occ_txt} ({len(pen_events)} cas récent(s)) ; surveiller le lot pendant 48 h.",
            f"Low immediate herd risk in {pen_lbl}{occ_txt} ({len(pen_events)} recent case(s)); observe pen-mates for 48h.",
        )

    # 3. Immediate Next Steps + Warehouse Medications
    if resolved_species == "fish":
        steps = [
            _loc(lang, "فحص الأكسجين المذاب ودرجة حرارة الماء والـ pH والأمونيا فورًا.", "Mesurer oxygène dissous, température, pH et ammoniac immédiatement.", "Test dissolved oxygen, water temperature, pH, and ammonia immediately."),
            _loc(lang, "زيادة التهوية وتغيير جزئي للمياه (20–30%) وعزل الأسماك المصابة.", "Augmenter l'aération, renouveler 20–30 % de l'eau et isoler les poissons atteints.", "Increase aeration, perform 20–30% water exchange, and isolate affected fish."),
            _loc(lang, "تقليل التغذية مؤقتًا ومراجعة صلاحية وتخزين العلف المائي.", "Réduire temporairement l'alimentation et vérifier la fraîcheur des granulés.", "Pause/reduce feeding temporarily and check feed freshness."),
        ]
    else:
        steps = [
            _loc(lang, "قياس درجة الحرارة الشرجية، فحص الشهية والاجترار والجفاف (مرونة الجلد).", "Prendre la température rectale, vérifier rumination/appétit et hydratation.", "Check rectal temperature, appetite/rumination, hydration, and mucous membranes."),
            _loc(lang, "فحص الضرع والحليب (CMT) أو القوائم والتنفس حسب الأعراض وعزل الحالة إذا وُجدت حمى.", "Examiner pis/lait (CMT), membres ou respiration et isoler en cas de fièvre.", "Inspect udder/milk (CMT), hooves, or breathing; isolate if fever or discharge is present."),
            _loc(lang, "توفير ماء نظيف وظل وتهوية جيدين وتجنب أي تغيير مفاجئ في العليقة.", "Assurer eau propre, litière sèche/ventilation et éviter tout changement brusque de ration.", "Provide clean water, dry bedding/ventilation, and avoid abrupt feed changes."),
        ]

    wh_meds = ctx_data.get("warehouse_meds") or []
    med_items = [
        {
            "name": str(m.get("name") or ""),
            "category": str(m.get("category") or "medicine"),
            "quantity": m.get("quantity"),
            "unit": str(m.get("unit") or ""),
            "expiry_date": m.get("expiry_date") or "",
        }
        for m in wh_meds[:5]
    ]
    if med_items:
        med_str = ", ".join(f"{m['name']} ({m['quantity']} {m['unit']})" for m in med_items[:3])
        steps.append(_loc(
            lang,
            f"المتوفر في المخزن (يُصرف حسب إرشاد البيطري): {med_str}.",
            f"Disponible en stock (usage selon protocole vétérinaire) : {med_str}.",
            f"Available in Warehouse stock (administer per veterinary label/protocol): {med_str}.",
        ))
    else:
        steps.append(_loc(
            lang,
            "لا توجد أدوية بيطرية مسجلة في مخزون المستودع حاليًا.",
            "Aucun médicament vétérinaire en stock dans l'entrepôt actuellement.",
            "No veterinary medications currently stocked in Warehouse inventory.",
        ))

    # 4. Veterinary Note (Red flags + Decision-Support Disclaimer)
    red_flags = _loc(
        lang,
        "علامات خطر تستدعي طبيبًا بيطريًا فورًا: حرارة > 40°م، عجز عن الوقوف، ضيق تنفس شديد، نزيف أو دم بالحليب/البراز، أو انتشار سريع بالحظيرة.",
        "Signes d'alerte exigeant un vétérinaire sans délai : fièvre > 40 °C, incapacité à se lever, détresse respiratoire, sang dans le lait/selles, mortalité rapide.",
        "Red-flag emergency signs requiring immediate veterinary care: high fever (>40°C), inability to stand, severe respiratory distress, bloody milk/stool, or rapid spread/mortality.",
    )
    disclaimer = {
        "en": "Decision-support summary based on farm records — not a formal veterinary diagnosis.",
        "fr": "Outil d'aide à la décision basé sur les registres de la ferme — ne remplace pas un diagnostic vétérinaire officiel.",
        "ar": "تقرير مساندة للقرار مبني على سجلات المزرعة — لا يُعد تشخيصًا بيطريًا رسميًا.",
    }.get(lang, _DISCLAIMERS["en"])

    # Structured payload for UI Card + One-Click Save Observation Note
    title = _loc(
        lang,
        f"تقرير صحة الحيوان — {ctx_data['species_label']} ({tag_lbl})",
        f"Rapport sanitaire animal — {ctx_data['species_label']} ({tag_lbl})",
        f"Animal Health Report — {ctx_data['species_label']} ({tag_lbl})",
    )
    badge = _loc(lang, "الصحة البيطرية", "Santé & Véto", "Health & Vet")
    symptom_names = [_SYMPTOM_LABELS.get(s, {}).get(lang, s.replace("_", " ")) for s in symptoms]
    subtitle = (", ".join(symptom_names[:4]) or _loc(lang, "تحليل الأعراض", "Analyse clinique", "Symptom analysis")) + f" · {pen_lbl}"

    causes_lines = "\n".join(
        f"{idx}. {c['name']} ({c['likelihood']}) — {c['reason']}"
        for idx, c in enumerate(causes, 1)
    )
    summary_text = "; ".join(history_bits)
    report_text = "\n".join([
        f"**{title}**",
        f"• {_loc(lang, 'الملخص والسياق', 'Animal & Contexte', 'Animal & Context')}: {tag_lbl} ({ctx_data['species_label']}) · {pen_lbl} · {summary_text}",
        f"• {_loc(lang, 'الأسباب المحتملة (مرتبة)', 'Causes possibles (classées)', 'Possible Causes (Ranked)')}:\n{causes_lines}",
        f"• {_loc(lang, 'خطر الحظيرة / القطيع', 'Risque enclos / troupeau', 'Enclosure / Herd Risk')}: {herd_risk_summary}",
        f"• {_loc(lang, 'الخطوات الفورية', 'Actions immédiates', 'Immediate Next Steps')}: " + " | ".join(steps[:3]),
        f"⚠️ {red_flags}",
        f"ℹ️ {disclaimer}",
    ])

    health_report_obj = {
        "title": title,
        "animal_summary": {
            "tag": tag_lbl,
            "species": resolved_species,
            "species_label": ctx_data["species_label"],
            "breed": breed_lbl,
            "age": age_lbl,
            "weight": wt_lbl,
            "pen": pen_lbl,
            "history": history_bits,
            "active_withdrawals": [str(w.get("withdrawal_until")) for w in wd_list],
        },
        "possible_causes": [
            {
                "rank": idx,
                "name": c["name"],
                "likelihood": c["likelihood"],
                "urgency": c["urgency"],
                "urgency_label": _urgency_text(c["urgency"], lang),
                "reason": c["reason"],
            }
            for idx, c in enumerate(causes, 1)
        ],
        "herd_risk": {
            "level": risk_level,
            "isolate": isolate_advised,
            "summary": herd_risk_summary,
            "recent_pen_cases": len(pen_events),
        },
        "immediate_steps": steps,
        "available_meds": med_items,
        "vet_note": {
            "red_flags": red_flags,
            "disclaimer": disclaimer,
            "notifiable": notifiable,
        },
    }

    note_summary = (
        f"[{_loc(lang, 'ملاحظة صحية', 'Observation sanitaire', 'Health Observation')}] "
        + (", ".join(symptom_names[:4]) or message[:80])
        + " | "
        + _loc(lang, "الاحتمال الأبرز: ", "Hypothèse principale : ", "Top likely: ")
        + (causes[0]["name"] if causes else "—")
        + (" | ⚠️ " + _loc(lang, "عزل موصى به", "Isolement recommandé", "Isolation advised") if isolate_advised else "")
    )
    note_payload = {
        "animal_type": (ar or {}).get("kind") or ("cow" if resolved_species == "cows" else resolved_species),
        "animal_id": (ar or {}).get("id"),
        "animal_tag": (ar or {}).get("tag") or ctx_data.get("tag"),
        "species": resolved_species,
        "pen_id": (ar or {}).get("pen_id") or (pen or {}).get("id"),
        "title": title,
        "summary": note_summary,
        "report_text": report_text,
        "symptoms": symptoms,
        "top_cause": causes[0]["name"] if causes else "",
        "lang": lang,
    }

    fields = [
        {"label": _loc(lang, "الحيوان / المجموعة", "Animal / Lot", "Animal / Batch"), "value": f"{tag_lbl} ({ctx_data['species_label']})"},
        {"label": _loc(lang, "الحظيرة / الحوض", "Enclos / Bassin", "Pen / Pond"), "value": pen_lbl},
        {"label": _loc(lang, "السلالة / العمر", "Race / Âge", "Breed / Age"), "value": f"{breed_lbl} · {age_lbl}"},
        {"label": _loc(lang, "الوزن / الإنتاج", "Poids / Prod.", "Weight / Output"), "value": ctx_data.get("prod_summary") or wt_lbl},
    ]
    card = {
        "badge": badge,
        "title": title,
        "subtitle": subtitle,
        "summary": summary_text,
        "fields": fields,
        "footer": disclaimer,
    }

    target_nav = (
        f"#/animal/{ar['kind']}/{ar['id']}"
        if ar and ar.get("kind") in {"cow", "heifer", "calf"} and ar.get("id")
        else "#/health"
    )
    quick_actions = [
        {
            "label": _loc(lang, "حفظ كملاحظة صحية", "Enregistrer note d’observation", "Save as Health Note"),
            "kind": "save_health_note",
            "target": "save_health_note",
            "params": note_payload,
            "primary": True,
        },
        {
            "label": _loc(lang, "فتح السجل الصحي", "Ouvrir Santé", "Open Health Records"),
            "kind": "nav",
            "target": target_nav,
            "primary": False,
        },
    ]

    rendered = _render(intent_meta, "ok", lang, {"report_text": report_text}) if intent_meta.get("templates") else report_text
    if not rendered or rendered == "{report_text}":
        rendered = report_text

    return rendered, {
        "action": "health_analysis",
        "state": "ok",
        "species": resolved_species,
        "animal_tag": ctx_data.get("tag"),
        "notifiable": notifiable,
        "card": card,
        "health_report": health_report_obj,
        "health_note_payload": note_payload,
        "quick_actions": quick_actions,
    }
