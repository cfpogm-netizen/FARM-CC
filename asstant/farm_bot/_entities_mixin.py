"""Entity extraction, suggestions, did-you-mean and fallback replies."""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Any

from ._common import (
    _ARABIC_CHAR_RE,
    _ARABIC_DIGIT_TRANS,
    _DAY_WORDS,
    _has_lexical_overlap,
    _norm_text,
    _pure_content_tokens,
    _score_pure_python_entry,
    dialogue_planner,
    normalize_for_nlu,
)

class _EntitiesMixin:
    def extract_entities(self, text: str, today: date | None = None) -> dict[str, Any]:
        """Extract farm parameters (cow_id, group_id, days, target_date, settings, nav_target)."""
        raw = str(text or "").strip()
        lower = raw.lower().replace(",", ".")
        norm = normalize_for_nlu(raw)
        ref_today = today if isinstance(today, date) else date.today()
        entities: dict[str, Any] = {}

        # 0. Target date extraction (YYYY-MM-DD, DD/MM/YYYY, today, yesterday)
        iso_m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", raw)
        dmy_m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b", raw)
        if iso_m:
            try:
                entities["target_date"] = date(int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))).isoformat()
            except ValueError:
                pass
        elif dmy_m:
            y = int(dmy_m.group(3))
            if y < 100:
                y += 2000
            try:
                entities["target_date"] = date(y, int(dmy_m.group(2)), int(dmy_m.group(1))).isoformat()
            except ValueError:
                pass
        elif re.search(r"\b(?:yesterday|hier)\b|أمس|امس|البارحة|البارحه", lower):
            entities["target_date"] = (ref_today - timedelta(days=1)).isoformat()

        # 1. Cow ID extraction (avoid capturing date tokens)
        cow_match = re.search(
            r"(?:cows?|vaches?|tag|ear\s*tag|boucle|n°|no\.?|#|بقرة|بقره|البقرة|البقره|رقم|الحلقة|الحلقه)"
            r"\s*#?:?\s*([a-zA-Z0-9_-]*\d[a-zA-Z0-9_-]*)",
            raw,
            flags=re.IGNORECASE,
        )
        if cow_match:
            cid = cow_match.group(1).strip()
            if cid.lower() not in {"number", "id", "tag", "num"} and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cid):
                entities["cow_id"] = cid
        elif re.fullmatch(r"\d{1,6}", raw.strip()):
            entities["cow_id"] = raw.strip()
        elif re.fullmatch(r"[a-zA-Z]{1,4}[-]?\d{1,6}", raw.strip()):
            entities["cow_id"] = raw.strip()
        elif re.search(
            r"(?:\b(?:milk|dairy|lait|laitier|laitiere|yield|rendement|moyenne|average|avg|prod(?:uction)?|sant[eé]|health|malade|sick|poids|weight)\b|"
            r"حليب|الحليب|ادرار|إدرار|انتاج|إنتاج|متوسط|معدل|صحة|مريضة|وزن)",
            lower,
        ):
            # Extract trailing/contextual cow tag from phrases like "prod laitiere 104", "lait 104", "حليب 104"
            for m_num in re.finditer(r"(?<![a-zA-Z0-9_./-])(\d{1,4})(?![a-zA-Z0-9_./-])", lower.translate(_ARABIC_DIGIT_TRANS)):
                cand_num = m_num.group(1)
                if re.fullmatch(r"(?:19|20)\d{2}", cand_num):
                    continue
                before = lower[: m_num.start()].strip()
                after = lower[m_num.end() :].strip()
                if re.search(
                    r"(?:prix|price|cout|cost|seuil|threshold|temp(?:erature|érature)?|groupe?|lot|bande|"
                    r"مجموعة|مجموعه|سعر|عتبة|عتبه|حرارة|حراره|تكلفة|أيام|ايام|يوم|شهر|أشهر|شهور)\s*#?:?$",
                    before,
                ):
                    continue
                if re.match(
                    r"^(?:jours?|days?|j\b|أيام|ايام|يوم|يوما|يومًا|l\b|litres?|liters?|لتر|kg|kilos?|كغ|"
                    r"vaches?|cows?|heads?|têtes|tetes|بقرة|بقره|أبقار|ابقار|رأس|راس|رؤوس|%|da\b|dzd\b|دج|"
                    r"mois\b|months?|أشهر|شهور|شهر|semaines?|weeks?|أسبوع|اسبوع|°|deg\b)",
                    after,
                ):
                    continue
                entities["cow_id"] = cand_num
                break

        # 2. Group ID extraction (G1, "group 2", "lot G1", full names resolved by handler).
        grp_match = re.search(
            r"(?:groupes?|group|groupe|lots?|bandes?|مجموعة|مجموعه|المجموعة|المجموعه|فوج)\s*#?\s*(?:n[°o]\.?\s*)?"
            r"([a-zA-Z0-9_\-؀-ۿ]{1,24})",
            raw,
            flags=re.IGNORECASE,
        )
        if grp_match:
            candidate = grp_match.group(1).strip()
            if candidate.lower() not in {
                "the", "le", "la", "les", "of", "de", "du", "for", "pour", "من", "في",
            }:
                entities["group_id"] = candidate
        if "group_id" not in entities:
            g_match = re.search(r"\b[gG]\s*-?\s*(\d{1,3})\b", raw)
            if g_match:
                entities["group_id"] = f"G{int(g_match.group(1))}"

        # 3. Days & period extraction (digits and common number words)
        digits = lower.translate(_ARABIC_DIGIT_TRANS)
        days_match = re.search(
            r"(\d+(?:\.\d+)?)\s*(?:days?|jours?|j\b|أيام|ايام|يوم|يوما|يومًا)",
            digits,
        )
        if days_match:
            entities["days"] = max(1, int(round(float(days_match.group(1)))))
        else:
            for word, value in _DAY_WORDS:
                if _ARABIC_CHAR_RE.search(word):
                    if word in digits:
                        entities["days"] = value
                        break
                elif re.search(rf"(?<![\w؀-ۿ]){re.escape(word)}(?![\w؀-ۿ])", digits):
                    entities["days"] = value
                    break
        if "days" not in entities:
            if re.search(r"\b(?:week|weekly|semaine|hebdomadaire)\b|أسبوع|اسبوع|أسبوعي|اسبوعي", lower):
                entities["days"] = 7
                entities["period"] = "weekly"
            elif re.search(r"\b(?:month|monthly|mois|mensuel|mensuelle)\b|شهر|شهري", lower):
                entities["days"] = 30
                entities["period"] = "monthly"
            elif re.search(r"\b(?:today|daily|aujourd'hui|journalier|journaliere)\b|اليوم|يومي|يومية|يوميه", lower):
                entities["days"] = 1
                entities["period"] = "daily"
                entities.setdefault("target_date", ref_today.isoformat())

        # 3b. Timeframe window (financial / report intents): today | yesterday |
        #     this_week | this_month — multilingual, default "today".
        if re.search(r"\bhier\b|أمس|امس|البارحة|البارحه", lower):
            entities["timeframe"] = "yesterday"
        elif re.search(
            r"\bcette\s+semaine\b|this\s+week"
            r"|هذا\s*الاسبوع|هذا\s*الأسبوع|هذه\s*الاسبوع|هذه\s*الأسبوع"
            r"|الاسبوع\s+هذا|الأسبوع\s+هذا|الاسبوع\s+هذه|الأسبوع\s+هذه",
            lower,
        ):
            entities["timeframe"] = "this_week"
        elif re.search(
            r"\bce\s+mois\b|this\s+month"
            r"|هذا\s*الشهر|هذه\s*الشهر"
            r"|الشهر\s+هذا|الشهر\s+هذه",
            lower,
        ):
            entities["timeframe"] = "this_month"
        else:
            entities["timeframe"] = "today"

        # 4. Explicit print request marker
        if re.search(r"\b(?:print|printable|imprimer|imprimable|impression)\b|طباعة|طباعه|للطباعة|للطباعه", lower):
            entities["wants_print"] = True

        # 5. Cow count extraction
        count_match = re.search(
            r"(\d+)\s*(?:cows?|vaches?|heads?|têtes|tetes|بقرة|بقره|أبقار|ابقار|رأس|راس|رؤوس)\b",
            digits,
        )
        if count_match:
            entities["cow_count"] = max(1, int(round(float(count_match.group(1)))))

        # 6. Temperature extraction
        temp_match = re.search(
            r"(?:temperature|température|temp|حرارة|حراره|الحرارة|الحراره)?\s*(?:to|at|à|=|على|إلى|الى)?\s*(\d{2}(?:\.\d+)?)\s*(?:°\s*c|°|deg|c\b|درجة|درجه)?",
            digits,
        )
        if temp_match and any(k in lower for k in ("temp", "°", "حرارة", "حراره", "سخونة", "fever", "fièvre")):
            entities["temperature"] = float(temp_match.group(1))

        # 7. Feed amount (kg)
        feed_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:kg|kilos?|كغ)\b", digits)
        if feed_match:
            entities["feed_amount"] = float(feed_match.group(1))

        def _ar_rx(alts: str) -> str:
            return r"(?<![\w\u0600-\u06FF])(?:[وبفلك]?(?:ال)?)?(?:" + alts + r")(?![\w\u0600-\u06FF])"

        # 1b. Farm species, animal tag/batch, pen/pond, & symptom extraction (EN/FR/AR/Darija)
        species_patterns: tuple[tuple[str, str], ...] = (
            ("turkey", r"\b(?:turkeys?|dindes?|dindons?)\b|" + _ar_rx(r"ديك\s*رومي|الديك\s*الرومي|داندو|بيبي")),
            ("pigeons", r"\b(?:pigeons?|doves?|colombes?)\b|" + _ar_rx(r"حمام|حمامة|حمامه")),
            ("fish", r"\b(?:fish(?:es)?|tilapia|carp|trout|catfish|poissons?|aquaculture|pisciculture)\b|" + _ar_rx(r"سمك|اسماك|أسماك|سمكة|سمكه|حوت|تلابيا|بلطي")),
            ("camels", r"\b(?:camels?|dromedary|dromedaries|chameaux?|chamelles?|dromadaires?)\b|" + _ar_rx(r"جمل|جمال|ناقة|ناقه|ابل|إبل|حوار")),
            ("sheep", r"\b(?:sheep|lambs?|ewes?|rams?|ovine?s?|moutons?|brebis|agneaux?|agnel|beliers?|ovins?)\b|" + _ar_rx(r"خروف|خرفان|خرافي|نعجة|نعجه|نعاج|كبش|كباش|غنم|غنمة|غنمه|أغنام|اغنام|حملان")),
            ("chicken", r"\b(?:chickens?|hens?|roosters?|broilers?|layers?|poultry|poulets?|poules?|coqs?|poussins?|volailles?|aviculture)\b|" + _ar_rx(r"دجاج|دجاجة|دجاجه|دواجن|فراخ|كتاكيت|صيصان|ديك")),
            ("cows", r"\b(?:cows?|cattle|heifers?|calves?|calf|bulls?|dairy|bovins?|vaches?|genisses?|génisses?|veaux?|taureaux?)\b|" + _ar_rx(r"بقرة|بقره|بقرتي|بقر|أبقار|ابقار|عجلة|عجله|عجلات|عجل|عجول")),
        )
        detected_species = None
        for sp_code, sp_pat in species_patterns:
            if re.search(sp_pat, lower, flags=re.IGNORECASE):
                detected_species = sp_code
                break
        if detected_species:
            entities["species"] = detected_species

        # Habitat / Enclosure / Pond extraction
        hab_match = re.search(
            r"(?:pond|bassin|etang|étang|pen|enclosure|enclos|coop|poulailler|barn|bergerie|stable|parc|etable|étable|cage|"
            r"حوض|الحوض|حظيرة|حظيره|الحظيرة|الحظيره|عنبر|العنبر|زريبة|زريبه|قفص)\s*"
            r"(?:#|n[°o]\.?|num(?:ero)?|رقم)?\s*([a-zA-Z0-9_\-؀-ۿ]{1,24})",
            raw,
            flags=re.IGNORECASE,
        )
        if hab_match:
            h_cand = hab_match.group(1).strip()
            if h_cand.lower() not in {"is", "in", "of", "the", "de", "du", "le", "la", "من", "في", "مريض", "مريضة", "sick", "malade"}:
                entities["habitat_name"] = hab_match.group(0).strip()
                entities["pen_code"] = h_cand

        # Animal tag / batch extraction across any farm species
        tag_match = re.search(
            r"(?:tag|ear\s*tag|batch|lot|id|code|boucle|lot|bande|sujet|animal|"
            r"sheep|lamb|ewe|chicken|hen|camel|turkey|pigeon|fish|"
            r"mouton|brebis|poulet|poule|chameau|chamelle|dinde|pigeon|poisson|"
            r"خروف|نعجة|نعجه|دجاج|دجاجة|دجاجه|جمل|ناقة|ناقه|ديك|حمام|سمك|سمكة|سمكه|دفعة|دفعه|فوج|رمز|بطاقة|بطاقه|وسم)\s*"
            r"(?:#|n[°o]\.?|num(?:ber|ero)?|رقم)?\s*([a-zA-Z0-9_-]*\d[a-zA-Z0-9_-]*)",
            raw,
            flags=re.IGNORECASE,
        )
        if tag_match:
            t_cand = tag_match.group(1).strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", t_cand):
                entities["animal_tag"] = t_cand
        elif entities.get("cow_id"):
            entities["animal_tag"] = str(entities["cow_id"])

        if not entities.get("species") and entities.get("cow_id"):
            entities["species"] = "cows"

        # Multilingual Symptom & Veterinary Action extraction
        symptom_rules: tuple[tuple[str, str, str], ...] = (
            # General Health & Symptoms
            ("general", "sick", r"\b(?:sick|ill|illness|unwell|diseased|malades?|maladies?)\b|" + _ar_rx(r"مريض|مريضة|مريضه|مرضى|مرض|امراض|أمراض|تعبان|تعبانة|تعبانه|عيان|عيانة")),
            ("general", "symptoms", r"\b(?:symptoms?|symptômes?|symptomes?|signes?)\b|" + _ar_rx(r"أعراض|اعراض|علامات")),
            ("general", "fever", r"\b(?:fever|high\s+temp(?:erature)?|fièvres?|fievres?|température|temperature)\b|" + _ar_rx(r"حمى|حمّى|سخانة|سخانه|سخونة|سخونه|حرارة|حراره")),
            ("general", "infection", r"\b(?:infection|infected|inflammation|sepsis|abscess|abcès)\b|" + _ar_rx(r"عدوى|التهاب|تعفن|خراج")),
            ("general", "pain", r"\b(?:pain|painful|ache|douleur|souffr\w*)\b|" + _ar_rx(r"ألم|الم|آلام|وجع|توجع")),
            ("general", "swelling", r"\b(?:swelling|swollen|lump|edema|gonflement|enflure|enflé\w*|oedème)\b|" + _ar_rx(r"انتفاخ|ورم|تورم|منتفخ|متورم")),
            ("general", "wound", r"\b(?:wound|injury|injured|cut|bleeding|blessure|plaie)\b|" + _ar_rx(r"جرح|إصابة|اصابة|اصابه|نزيف|مجروح")),
            ("general", "weakness", r"\b(?:weak|weakness|fatigue|lethargy|depressed|faiblesse|faible|abattu\w*)\b|" + _ar_rx(r"ضعف|خمول|هزال|وهن|ضعيف|ضعيفة")),
            ("general", "weight_loss", r"\b(?:weight\s*loss|thin|emaciated|perte\s+de\s+poids|amaigrissement|maigre)\b|" + _ar_rx(r"نقص\s*الوزن|نحافة|ضعف\s*الوزن|خسسان")),
            ("general", "quarantine", r"\b(?:isolat(?:e|ion)|quarantine|isolement|quarantaine|isoler)\b|" + _ar_rx(r"عزل|حجر\s*صحي|معزول")),
            # Digestive & Feeding Symptoms
            ("digestive", "appetite_loss", r"\b(?:loss\s+of\s+appetite|no\s+appetite|not\s+eating|off\s+feed|anorexia|perte\s+d['’ ]app[eé]tit|ne\s+mange\s+pas|ne\s+mange\s+plus|mange\s+pas|anorexie)\b|" + _ar_rx(r"فقدان\s*الشهية|فقدان\s*الشهيه|قلة\s*الشهية|ما\s*ياكلش|ما\s*تاكلش|ماياكلش|مياكلش|لا\s*يأكل|لا\s*ياكل|لا\s*تأكل|لا\s*تاكل|مقاطع\s*العلف")),
            ("digestive", "bloating", r"\b(?:bloat(?:ed|ing)?|tympany|ballonnement|ballonn[ée]\w*|m[eé]t[eé]orisation)\b|" + _ar_rx(r"انتفاخ\s*البطن|نفاخ|تخمة|تخمه|منفوخ|بطنها?\s*منتفخ")),
            ("digestive", "diarrhea", r"\b(?:diarrh(?:ea|oea)|scours?|watery\s+stool|diarrh[eé]e|diarrh[ée]es)\b|" + _ar_rx(r"إسهال|اسهال|براز\s*سائل|كرشه\s*جاريه")),
            ("digestive", "constipation", r"\b(?:constipation|constipated|constip[eé]\w*)\b|" + _ar_rx(r"إمساك|امساك")),
            ("digestive", "vomiting", r"\b(?:vomit(?:ing)?|regurgitat\w*|vomissement)\b|" + _ar_rx(r"قيء|تقيؤ|استفراغ|يرجع")),
            ("digestive", "dehydration", r"\b(?:dehydrat(?:ed|ion)|sunken\s+eyes|d[eé]shydratation|d[eé]shydrat[eé]\w*)\b|" + _ar_rx(r"جفاف|عطش\s*شديد")),
            ("digestive", "rumination_stopped", r"\b(?:rumination\s*stopped|not\s+ruminating|no\s+rumination|arr[eê]t\s+de\s+la\s+rumination|ne\s+rumine\s+plus)\b|" + _ar_rx(r"توقف\s*الاجترار|ما\s*يجترش|لا\s*يجتر|لا\s*تجتر")),
            # Respiratory & Mobility Symptoms
            ("respiratory_mobility", "cough", r"\b(?:cough(?:ing)?|toux|tousse\w*)\b|" + _ar_rx(r"سعال|كحة|كحه|يكح|تكح|تسعل")),
            ("respiratory_mobility", "sneezing", r"\b(?:sneez(?:e|ing)|[eé]ternuement|[eé]ternue\w*)\b|" + _ar_rx(r"عطس|يعطس|تعطس")),
            ("respiratory_mobility", "nasal_discharge", r"\b(?:nasal\s+discharge|runny\s+nose|mucus|[eé]coulement\s+nasal|morve|jetage)\b|" + _ar_rx(r"سيلان\s*الأنف|سيلان\s*الانف|إفرازات\s*أنفية|مخاط")),
            ("respiratory_mobility", "breathing_difficulty", r"\b(?:breathing\s+difficulty|shortness\s+of\s+breath|labored\s+breathing|dyspnea|gasping|difficult[eé]\s+respiratoire|dyspn[eé]e|essouffl\w*)\b|" + _ar_rx(r"صعوبة\s*التنفس|ضيق\s*التنفس|نهجان|يلهث")),
            ("respiratory_mobility", "lameness", r"\b(?:limp(?:ing)?|lameness|lame|hoof|foot\s*rot|boiterie|boite\w*)\b|" + _ar_rx(r"عرج|يعرج|تعرج|التهاب\s*الظلف|ظلف")),
            ("respiratory_mobility", "paralysis", r"\b(?:paralyz(?:ed|is)|downer|unable\s+to\s+stand|can\s*not\s+stand|cannot\s+stand|paralysie|paralys[eé]\w*|ne\s+peut\s+pas\s+se\s+lever)\b|" + _ar_rx(r"شلل|مشلول|لا\s*يستطيع\s*الوقوف|لا\s*تستطيع\s*الوقوف|راقد|مقعد")),
            # Milk, Udder, Skin & Aquatic Symptoms
            ("mammary_skin_aquatic", "mastitis", r"\b(?:mastitis|mammit(?:e|es))\b|" + _ar_rx(r"التهاب\s*الضرع")),
            ("mammary_skin_aquatic", "udder_swelling", r"\b(?:udder\s+swelling|swollen\s+udder|hard\s+udder|gonflement\s+du\s+pis|pis\s+gonfl[eé]|mammelle)\b|" + _ar_rx(r"تورم\s*الضرع|انتفاخ\s*الضرع|الضرع\s*متورم|ضرع")),
            ("mammary_skin_aquatic", "blood_in_milk", r"\b(?:blood\s+in\s+milk|bloody\s+milk|clots?\s+in\s+milk|sang\s+dans\s+le\s+lait|lait\s+caill[eé]|grumeaux)\b|" + _ar_rx(r"دم\s*في\s*الحليب|تجلط\s*الحليب|حليب\s*متخثر")),
            ("mammary_skin_aquatic", "production_drop", r"\b(?:drop\s+in\s+(?:milk|eggs?)|(?:milk|egg)\s+drop|baisse\s+de\s+(?:lait|ponte))\b|" + _ar_rx(r"نقص\s*الحليب|تراجع\s*الحليب|نقص\s*البيض|انخفاض\s*(?:الانتاج|الإنتاج|الحليب|البيض)")),
            ("mammary_skin_aquatic", "skin_rash", r"\b(?:skin\s+rash|lesions?|scabs?|nodules?|pox|[eé]ruption\s+cutan[eé]e|cro[uû]tes?|plaques?)\b|" + _ar_rx(r"طفح\s*جلدي|بثور|جرب|عقد\s*جلدية|جدري")),
            ("mammary_skin_aquatic", "hair_feather_loss", r"\b(?:hair\s+loss|feather\s+loss|molt|bald|perte\s+de\s+(?:poils|plumes)|alop[eé]cie)\b|" + _ar_rx(r"تساقط\s*الشعر|تساقط\s*الريش|انتاف\s*الريش")),
            ("mammary_skin_aquatic", "parasites", r"\b(?:parasites?|ticks?|lice|mites?|worms?|tiques?|poux|gale|vers)\b|" + _ar_rx(r"طفيليات|قراد|قمل|ديدان")),
            ("mammary_skin_aquatic", "fish_floating", r"\b(?:floating\s+fish|fish\s+floating|belly\s+up|swim\s*bladder|poisson\s+qui\s+flotte|flotte\s+a\s+la\s+surface)\b|" + _ar_rx(r"طفو\s*السمك|السمك\s*يطفو|سمك\s*طافي|يطفو\s*على\s*السطح")),
            ("mammary_skin_aquatic", "fin_rot", r"\b(?:fin\s+rot|frayed\s+fins?|tail\s+rot|pourriture\s+des\s+nageoires|nageoires\s+ab[iî]m[eé]es)\b|" + _ar_rx(r"تعفن\s*الزعانف|تآكل\s*الزعانف|زعانف")),
            ("mammary_skin_aquatic", "gill_issue", r"\b(?:gill\s+issue|gills?|pale\s+gills?|gasping\s+at\s+surface|branchies?)\b|" + _ar_rx(r"خياشيم|تعفن\s*الخياشيم")),
        )
        vet_action_pat = (
            r"\b(?:vet|veterinarian|v[eé]t[eé]rinaire|vaccin(?:e|ation)?|medicine|medication|m[eé]dicament|antibiotic|antibiotique|"
            r"treatment|traitement|dose|dosage|posologie|checkup|bilan|diagnos(?:is|tic)|analysis|analyse|sanitaire)\b|"
            + _ar_rx(r"طبيب\s*بيطري|بيطري|لقاح|تطعيم|تحصين|دواء|أدوية|ادوية|مضاد\s*حيوي|علاج|جرعة|جرعه|فحص|تشخيص|تحليل")
        )
        symptoms: list[str] = []
        symptom_cats: set[str] = set()
        for cat, sym_tag, s_pat in symptom_rules:
            if re.search(s_pat, lower, flags=re.IGNORECASE):
                symptoms.append(sym_tag)
                symptom_cats.add(cat)
        has_vet_action = bool(re.search(vet_action_pat, lower, flags=re.IGNORECASE))
        if symptoms:
            entities["symptoms"] = symptoms
            entities["symptom_categories"] = sorted(symptom_cats)
        if has_vet_action:
            entities["has_vet_action"] = True
        specific_symptoms = [s for s in symptoms if s not in {"sick", "symptoms"}]
        entities["has_clinical_symptoms"] = bool(specific_symptoms)
        is_cattle_herd_generic = (
            entities.get("species") in {None, "cows"}
            and not specific_symptoms
            and not has_vet_action
            and not entities.get("animal_tag")
            and not entities.get("cow_id")
            and not entities.get("habitat_name")
            and bool(re.search(
                r"\b(?:cows|vaches|sick\s+cows|vaches\s+malades|which\s+cows|quels?\s+animaux|list|liste|how\s+many|combien)\b|"
                r"أبقار|ابقار|بقر|قائمة|كم\s+بقرة|هل\s+يوجد|ما\s*هي|ما\s*هو",
                lower,
            ))
        )
        entities["has_health_signal"] = bool(
            specific_symptoms
            or has_vet_action
            or (
                symptoms
                and not is_cattle_herd_generic
                and (entities.get("species") or entities.get("animal_tag") or entities.get("habitat_name"))
            )
        )

        # 8. Setting key & setting value extraction (driven by bot_knowledge.json)
        # Guard: clinical fever / temperature symptom queries ("vache a de la fièvre",
        # "my cow has temperature 40.5", "بقرة عندها حرارة") must NOT hijack update_setting
        # unless an explicit setting/threshold cue is present or no animal/clinical context exists.
        has_setting_cue = bool(re.search(
            r"\b(?:set|setting|settings|update|change|configure|threshold|seuil|r[eé]gler|modifier|changer|activer|d[eé]sactiver|enable|disable|turn\s+(?:on|off))\b|"
            r"ضبط|تغيير|تعديل|عتبة|عتبه|تفعيل|تعطيل|تنبيه\s*الحرارة",
            lower,
        ))
        aliases = (self._knowledge.get("config") or {}).get("setting_aliases") or {}
        best_key = None
        best_len = 0
        for s_key, meta in aliases.items():
            for kw in meta.get("keywords") or []:
                kw_norm = normalize_for_nlu(kw)
                if not kw_norm:
                    continue
                if re.search(rf"(?<![\w\u0600-\u06FF]){re.escape(kw_norm)}(?![\w\u0600-\u06FF])", norm):
                    if s_key == "temp_alert_threshold" and not has_setting_cue:
                        # Skip bare fever/temperature symptom words unless numeric setting without clinical species/symptoms
                        if kw_norm in {"fever", "fievre", "سخونة", "سخونه"} or entities.get("species") or entities.get("has_clinical_symptoms") or entities.get("has_vet_action"):
                            continue
                    if s_key == "milking_reminder" and not has_setting_cue:
                        if entities.get("has_health_signal") or entities.get("species") or "reminder" not in lower and "rappel" not in lower and "تذكير" not in lower:
                            continue
                    if len(kw_norm) > best_len:
                        best_key = s_key
                        best_len = len(kw_norm)
        if best_key:
            entities["setting_key"] = best_key
            meta = aliases[best_key]
            if meta.get("type") == "bool":
                if re.search(r"\b(?:enable|activate|on|yes|true|activer|oui)\b|تفعيل|تشغيل|نعم", lower):
                    entities["setting_value"] = 1
                elif re.search(r"\b(?:disable|deactivate|off|no|false|desactiver|désactiver|non)\b|تعطيل|إيقاف|ايقاف|لا", lower):
                    entities["setting_value"] = 0
            else:
                val_match = re.search(
                    r"(?:to|at|à|=|:|على|إلى|الى)\s*(-?\d+(?:\.\d+)?)",
                    digits,
                )
                if val_match:
                    entities["setting_value"] = float(val_match.group(1))
                else:
                    nums = re.findall(r"-?\d+(?:\.\d+)?", digits)
                    if nums:
                        entities["setting_value"] = float(nums[-1])

        # 9. Navigation target extraction (driven by bot_knowledge.json)
        nav_targets = (self._knowledge.get("config") or {}).get("nav_targets") or {}
        best_nav = None
        best_nav_len = 0
        for n_key, spec in nav_targets.items():
            for kw in spec.get("keywords") or []:
                kw_norm = normalize_for_nlu(kw)
                if not kw_norm:
                    continue
                if re.search(rf"(?<![\w\u0600-\u06FF]){re.escape(kw_norm)}(?![\w\u0600-\u06FF])", norm):
                    if len(kw_norm) > best_nav_len:
                        best_nav = n_key
                        best_nav_len = len(kw_norm)
        if best_nav:
            entities["nav_target"] = best_nav

        # 10. Generic numeric threshold
        thresh_match = re.search(
            r"(?:below|under|threshold|seuil|moins de|<|أقل من|اقل من|عتبة|عتبه)\s*(\d+(?:\.\d+)?)",
            digits,
        )
        if thresh_match:
            entities["threshold"] = float(thresh_match.group(1))
        elif "setting_value" in entities and isinstance(entities["setting_value"], (int, float)):
            entities["threshold"] = float(entities["setting_value"])

        return entities


    def _suggestion_group_label(self, context: dict[str, Any] | None, lang: str) -> str:
        """Real group label for suggestion chips, with a localized fallback."""
        fallback = {"fr": "votre groupe", "en": "your group", "ar": "مجموعتكم"}.get(lang, "your group")
        db = (context or {}).get("db")
        if db is None:
            return fallback
        try:
            db.ensure_default_cow_groups()
            groups = db.rows("cow_groups", "id")
        except Exception:  # noqa: BLE001 - suggestions must not break
            return fallback
        if not groups:
            return fallback
        group = None
        try:
            configured = db.settings().get("ration_group")
            if configured not in (None, "", 0):
                group = next((g for g in groups if str(g.get("id")) == str(configured)), None)
        except Exception:  # noqa: BLE001
            group = None
        if group is None:
            group = next(
                (g for g in groups if re.fullmatch(r"[A-Za-z]{1,4}\s*-?\s*\d{1,3}", str(g.get("name") or "").strip())),
                groups[0],
            )
        name = str(group.get("name") or "").strip()
        label = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip() or name
        return label or fallback


    @staticmethod
    def _inject_entities_into_suggestion(q_text: str, q_lang: str, entities: dict[str, Any]) -> str:
        out = str(q_text or "").strip()
        cid = str(entities.get("cow_id") or "").strip()
        gid = str(entities.get("group_id") or "").strip()
        if cid:
            replaced, n = re.subn(
                r"\b(cow|vache|بقرة|بقره|البقرة|البقره)\s*#?\s*\d{1,5}\b",
                rf"\1 {cid}",
                out,
                count=1,
                flags=re.IGNORECASE,
            )
            if n > 0:
                out = replaced
            elif cid not in out and re.search(
                r"(?:lait|milk|حليب|بقر|vache|cow|sant|health|صحة|مريض|malade|sick|yield|rendement)",
                out,
                re.IGNORECASE,
            ):
                suffix = {"ar": f" للبقرة {cid}", "fr": f" vache {cid}", "en": f" cow {cid}"}.get(q_lang, f" {cid}")
                out = f"{out}{suffix}"
        if gid:
            replaced_g, ng = re.subn(
                r"\b(group|groupe|lot|مجموعة|مجموعه|المجموعة|المجموعه)\s*#?\s*(?:[gG]\s*-?\s*\d+|\d+)\b",
                rf"\1 {gid}",
                out,
                count=1,
                flags=re.IGNORECASE,
            )
            if ng > 0:
                out = replaced_g
        return out


    def _lexical_dym_candidates(
        self,
        user_message: str,
        lang: str,
        sig: dict[str, Any],
        frame: dict[str, Any],
        entities: dict[str, Any],
    ) -> list[dict[str, Any]]:
        """Band-2 pure-Python lexical rescue for terse/typoed non-OOD farm queries."""
        synonyms = (self._knowledge.get("config") or {}).get("synonyms") or {}
        q_norm = _norm_text(user_message)
        q_toks = _pure_content_tokens(user_message, synonyms)
        if not q_norm or not q_toks:
            return []
        floor = max(float(self.suggestion_min_threshold), 0.25)
        cap = float(self._jev_router.short_conf_cap) if self._jev_router is not None else 0.57
        best_by_group: dict[str, dict[str, Any]] = {}
        for entry in list(self._questions) + list(self._catalog_questions):
            if dialogue_planner.is_intent_vetoed(entry.intent, frame, entities):
                continue
            if not _has_lexical_overlap(user_message, entry.raw):
                continue
            e_norm = entry.pure_norm or _norm_text(entry.raw)
            e_toks = list(entry.pure_toks) if entry.pure_toks else _pure_content_tokens(entry.raw, synonyms)
            lex_sc = _score_pure_python_entry(q_norm, q_toks, e_norm, e_toks)
            if lex_sc < floor:
                continue
            eff_sc = min(cap, lex_sc)
            grp = str(entry.group)
            prev = best_by_group.get(grp)
            if (
                prev is None
                or eff_sc > float(prev["score"]) + 1e-4
                or (abs(eff_sc - float(prev["score"])) <= 1e-4 and entry.lang == lang and prev["lang"] != lang)
            ):
                best_by_group[grp] = {
                    "intent": entry.intent,
                    "group": grp,
                    "question": entry.raw,
                    "lang": entry.lang,
                    "score": eff_sc,
                    "source": entry.source,
                }
        ranked = sorted(
            best_by_group.values(),
            key=lambda item: (-float(item["score"]), item["lang"] != lang),
        )
        if not ranked:
            return []
        best_conf = float(ranked[0]["score"])
        min_second = max(floor, best_conf * 0.65)
        out = [ranked[0]]
        for item in ranked[1:]:
            if len(out) >= self.max_suggestions:
                break
            if float(item["score"]) >= min_second:
                out.append(item)
        return out


    def _did_you_mean_reply(
        self,
        lang: str,
        candidates: list[dict[str, Any]],
        entities: dict[str, Any],
    ) -> dict[str, Any]:
        """Return localized 'Did you mean ...?' with 1–2 distinct-group question suggestions."""
        cfg = self._knowledge.get("config") or {}
        dym_cfg = cfg.get("did_you_mean") or {}
        top_score = float(candidates[0]["score"]) if candidates else 0.0
        rewritten = [
            {
                **item,
                "question": self._inject_entities_into_suggestion(
                    str(item["question"]),
                    str(item.get("lang") or lang),
                    entities,
                ),
            }
            for item in candidates
        ]
        q1 = str(rewritten[0]["question"])
        if len(rewritten) >= 2:
            q2 = str(rewritten[1]["question"])
            tpl_map = dym_cfg.get("multiple") or {}
            tpl = str(
                tpl_map.get(lang)
                or tpl_map.get("en")
                or 'Did you mean one of these?\n• "{q1}"\n• "{q2}"'
            )
            reply = tpl.format(q1=q1, q2=q2)
        else:
            tpl_map = dym_cfg.get("single") or {}
            tpl = str(
                tpl_map.get(lang)
                or tpl_map.get("en")
                or 'Did you mean: "{q1}"?'
            )
            reply = tpl.format(q1=q1)

        suggestion_details = [
            {
                "question": str(item["question"]),
                "group": str(item["group"]),
                "intent": str(item["intent"]),
                "confidence": round(float(item["score"]), 4),
            }
            for item in rewritten
        ]
        quick_actions = [
            {
                "label": item["question"],
                "kind": "ask",
                "target": item["question"],
                "primary": idx == 0,
            }
            for idx, item in enumerate(suggestion_details)
        ]
        return {
            "reply": reply,
            "action": "did_you_mean",
            "data": {
                "suggestions": [item["question"] for item in suggestion_details],
                "suggestion_details": suggestion_details,
                "quick_actions": quick_actions,
                "entities": entities,
                "lang": lang,
            },
            "confidence": round(top_score, 4),
        }


    def _fallback_reply(
        self,
        lang: str,
        confidence: float,
        entities: dict[str, Any],
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Return localized negative reply when no question reaches suggestion threshold."""
        cfg = self._knowledge.get("config") or {}
        fb_map = cfg.get("fallback") or {}
        tpl = str(
            fb_map.get(lang)
            or fb_map.get("en")
            or fb_map.get("fr")
            or "Sorry, I didn't get your question or I don't have this information."
        )
        pct = round(confidence * 100)
        reply = tpl.format(confidence=pct) if "{confidence}" in tpl else tpl
        return {
            "reply": reply,
            "action": "fallback",
            "data": {"suggestions": [], "entities": entities, "no_match": True, "lang": lang},
            "confidence": round(confidence, 4),
        }


    @staticmethod
    def _pick_loc(mapping: Any, lang: str, default: Any = "") -> Any:
        if isinstance(mapping, dict):
            return mapping.get(lang) or mapping.get("en") or mapping.get("fr") or next(iter(mapping.values()), default)
        return mapping if mapping is not None else default


    def _manual_guide_reply(
        self,
        topic: dict[str, Any],
        match_item: dict[str, Any],
        lang: str,
        entities: dict[str, Any],
    ) -> dict[str, Any]:
        """Build a structured Card reply from a matched manual_catalog.json topic."""
        badge = str(self._pick_loc(topic.get("badge"), lang, "User Manual"))
        title = str(self._pick_loc(topic.get("title"), lang, topic.get("id", "Guide")))
        subtitle = str(self._pick_loc(topic.get("subtitle"), lang, ""))
        summary = str(self._pick_loc(topic.get("summary"), lang, ""))
        steps_raw = self._pick_loc(topic.get("steps"), lang, [])
        steps = [str(s) for s in steps_raw] if isinstance(steps_raw, list) else []
        source_lbl = {"en": "Source: App Manual Catalog", "fr": "Source : Manuel de l'application", "ar": "المصدر: دليل التطبيق"}.get(lang, "Source: App Manual Catalog")

        card = {
            "badge": badge,
            "title": title,
            "subtitle": subtitle,
            "summary": summary,
            "steps": steps,
            "footer": source_lbl,
        }
        quick_actions: list[dict[str, Any]] = []
        nav_target = str(topic.get("nav_target") or "").strip()
        if nav_target:
            nav_label = str(self._pick_loc(topic.get("nav_label"), lang, title))
            quick_actions.append({"label": nav_label, "kind": "nav", "target": nav_target, "primary": True})

        reply_lines = [title]
        if summary:
            reply_lines.append(summary)
        return {
            "reply": "\n".join(reply_lines),
            "action": "manual_guide",
            "data": {
                "status": "ok",
                "topic_id": str(topic.get("id") or ""),
                "group": str(topic.get("group") or topic.get("id") or ""),
                "card": card,
                "quick_actions": quick_actions,
                "entities": entities,
                "lang": lang,
            },
            "confidence": round(float(match_item["score"]), 4),
        }


    def _resolve_followup_entities(self, text: str, entities: dict[str, Any], session_id: str) -> None:
        """Carry over last cow_id/group_id only when the user explicitly uses a follow-up reference."""
        saved = self._session_entities.get(session_id)
        if not saved:
            return
        lower = str(text or "").lower()
        if "cow_id" not in entities and saved.get("cow_id"):
            if re.search(r"\b(?:this cow|that cow|same cow|cette vache|meme vache|même vache)\b|نفس البقرة|هذه البقرة", lower):
                entities["cow_id"] = saved["cow_id"]
        if "group_id" not in entities and saved.get("group_id"):
            if re.search(r"\b(?:this group|that group|same group|ce groupe|ce lot|même groupe)\b|نفس المجموعة|هذه المجموعة", lower):
                entities["group_id"] = saved["group_id"]
