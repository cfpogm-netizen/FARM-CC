"""Multilingual (AR / FR / EN) Structured Slot & Entity Extractor for the Farm Assistant.

Parses user queries (including dialectal Arabic / Darija, French, and English) into
a structured slot dict:
  - domain: milk | health | repro | ration | fodder | finance | herd | alerts | None
  - operation: summary | list | count | top | bottom | trend | compare | detail
  - filters: cow_id, group_id, animal_kind, statuses, limit
  - period: code, days, start_date, end_date, explicit, compare_target
  - is_followup_cue: bool
  - is_farm_query: bool
"""
from __future__ import annotations

import calendar
import re
from datetime import date, timedelta
from typing import Any

try:
    from . import dialogue_planner as dp
except ImportError:  # pragma: no cover - direct script execution fallback
    import dialogue_planner as dp  # type: ignore[no-redef]

DOMAINS = ("soil", "milk", "health", "repro", "ration", "fodder", "finance", "herd", "alerts")

_AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def _norm(text: str) -> str:
    return dp.normalize_text(str(text or "").translate(_AR_DIGITS))


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


def _prev_month_bounds(ref: date) -> tuple[date, date]:
    if ref.month == 1:
        return _month_bounds(ref.year - 1, 12)
    return _month_bounds(ref.year, ref.month - 1)


# Domain keyword patterns (norm-normalized: Arabic alef/ta marbuta/ya unified, lowercase ASCII without accents)
_DOMAIN_PATTERNS: dict[str, tuple[tuple[str, int], ...]] = {
    "soil": (
        (r"\b(?:soil|soils|sol|sols|terroir|pedolog\w*|npk|nitrogen|azote|phosphor\w*|potassium|ph|salinit\w*|ec|tds|vwc|matric\s+potential|potentiel\s+matriciel|water\s+tension|tension\s+hydrique|soil\s+temp\w*|temperature\s+du\s+sol|amendment|amendement|lora|sensor\w*|capteur\w*|detect\w*\s+materiel|detect\w*\s+material|modbus|rs485)\b", 4),
        (r"(?:تربه|التربه|تحليل التربه|تحاليل التربه|فحص التربه|تقرير التربه|مخبر التربه|نيتروجين|ازوت|فوسفور|فسفور|بوتاسيوم|حموضه التربه|قلويه|ملوحه التربه|الموصليه|رطوبه التربه|شد الرطوبه|جهد مصفوفي|حراره التربه|تسميد التربه|صلاحيه التربه|حساسات|حساس|لورا|كشف العتاد|كشف الحساسات)", 4),
    ),
    "milk": (
        (r"\b(?:milk|milking|yield|dairy|liters?|litres?|lactation|lait|laitiere|traite|rendement)\b", 3),
        (r"(?:حليب|الحليب|حلب|الحلب|ادرار|الادرار|لتر|لترات)", 3),
        (r"\b(?:cow_milk|ccs|scc|fat|protein)\b|(?:نسبه الدهن|البروتين)", 2),
        (r"\b(?:production)\b|(?:انتاج|الانتاج)", 1),
    ),
    "health": (
        (r"\b(?:sick|ill|illness|disease|diseases|health|healthy|mastitis|fever|symptoms?|infection|inflammation|pain|swelling|wound|injury|weakness|fatigue|quarantine|isolation|appetite|bloating|diarrhea|constipation|vomiting|dehydration|rumination|cough(?:ing)?|sneezing|nasal|breathing|limping|lameness|paralyzed|udder|parasites?|ticks?|lice|floating|fin\s+rot|gills?|treatment|treatments|withdrawal|withdrawals|vaccine|vaccines|vaccination|vaccinations|vet|veterinary|veterinarian|antibiotic|medicine|dose|checkup|diagnosis|analysis|scc)\b", 3),
        (r"\b(?:malade|malades|maladie|maladies|sante|sanitaire|mammite|mammites|fievre|symptomes?|infection|inflammation|douleur|gonflement|enflure|blessure|plaie|faiblesse|fatigue|amaigrissement|isolement|quarantaine|appetit|ballonnement|meteorisation|diarrhee|constipation|vomissement|deshydratation|rumination|toux|tousse|eternuement|ecoulement|respiratoire|dyspnee|boiterie|boite|paralysie|pis|ponte|eruption|poils|plumes|parasites?|tiques?|poux|flotte|pourriture|nageoires|branchies|traitement|traitements|delai d attente|vaccin|vaccins|vaccination|veterinaire|medicament|antibiotique|dose|bilan|diagnostic|analyse|cellules)\b", 3),
        (r"(?<![\w\u0600-\u06FF])(?:[وبفلك]?(?:ال)?)?(?:مريض|مريضه|مريضات|مرضي|مرض|امراض|اعراض|حمي|سخانه|سخونه|حراره|عدوي|التهاب|الم|انتفاخ|ورم|تورم|جرح|اصابه|ضعف|خمول|هزال|عزل|حجر صحي|شهيه|ياكلش|ماياكلش|تخمه|اسهال|امساك|قيء|جفاف|اجترار|سعال|كحه|عطس|سيلان الانف|تنفس|عرج|يعرج|شلل|ضرع|طفح جلدي|ريش|طفيليات|قراد|قمل|يطفو|طفو|زعانف|خياشيم|علاج|دواء|مضاد حيوي|تطعيم|تطعيمات|لقاح|تحصين|بيطري|تشخيص|فحص|تحليل|خلايا)(?![\w\u0600-\u06FF])", 3),
    ),
    "repro": (
        (r"\b(?:repro|reproduction|insemination|ia|calving|calvings|heat|pregnant|pregnancy|gestation|dry|drying|conception|fertility|ivv|ivc1|vi1|vif|dg|breeding)\b", 3),
        (r"\b(?:velage|velages|chaleur|gestante|gestantes|diagnostic|tarie|taries|tarissement|fertilite|ouverte|ouvertes)\b", 3),
        (r"(?:تكاثر|التكاثر|تلقيح|التلقيح|ولاده|الولاده|ولادات|شبق|الشبق|حامل|حوامل|الحوامل|عشار|تجفيف|التجفيف|جافه|جافات|مفتوحه|فارغه|اخصاب|الاخصاب|خصوبه|تشخيص الحمل)", 3),
    ),
    "ration": (
        (r"\b(?:ration|rations|rationnement|nutrition|nutritional|nutrient|nutrients|diet|feed mix|food mix|best mix|intake|inra|ufl|pdin|pdie)\b", 3),
        (r"\b(?:melange|besoins nutritionnels|alimentaire|formule|formula|food)\b", 3),
        (r"(?:عليقه|العليقه|علائق|تغذيه|التغذيه|خلطه|الخلطه|احتياجات غذائيه|الاحتياجات الغذائيه|علفيه|علفية|خطة|خطه)", 3),
    ),
    "fodder": (
        (r"\b(?:fodder|forage|fourrage|fourrages|feed stock|stock|stocks|remaining days|days left|days remaining|reserve|plots?|parcelle|parcelles|harvest|recolte|supplier|suppliers|fournisseur|fournisseurs|silage|ensilage|hay|foin|straw|paille|concentrate|concentre)\b", 3),
        (r"(?:مخزون|المخزون|يكفي|متبق|متبقي|الاعلاف|اعلاف|علف|سيلاج|دريس|تبن|فصه|قطعه ارضيه|قطع ارضيه|مورد|موردين|حصاد)", 3),
    ),
    "finance": (
        (r"\b(?:cost|costs|expense|expenses|profit|profits|margin|revenue|income|finance|financial|payment|payments|price|iofc|budget)\b", 3),
        (r"\b(?:cout|couts|depense|depenses|benefice|benefices|marge|recette|recettes|revenu|revenus|financier|financiere|paiement|paiements|rentabilite|prix|da|dzd)\b", 3),
        (r"(?:تكلفه|التكلفه|تكاليف|التكاليف|ربح|ارباح|الارباح|هامش|الهامش|مصاريف|المصاريف|مصروف|مداخيل|المداخيل|ايراد|ايرادات|مالي|ماليه|الماليه|دفعه|دفعات|ثمن|سعر|خساره|دج|دينار)", 3),
    ),
    "herd": (
        (r"\b(?:herd|troupeau|effectif|cheptel|cow|cows|vache|vaches|heifer|heifers|genisse|genisses|calf|calves|veau|veaux|growth|croissance|weight|weights|poids|adg|gmq|pen|pens|parc|parcs|group|groups|groupe|groupes|composition|breed|race)\b", 2),
        (r"(?:قطيع|القطيع|بقره|بقر|ابقار|الابقار|البقر|عجله|عجلات|عجل|عجول|نمو|النمو|وزن|اوزان|حظيره|حظائر|مجموعه|مجموعات|تركيبه|سلاله)", 2),
    ),
    "alerts": (
        (r"\b(?:alert|alerts|alerte|alertes|urgent|urgente|urgentes|task|tasks|tache|taches|overdue|retard|reminder|rappel)\b", 3),
        (r"(?:تنبيه|تنبيهات|التنبيهات|انذار|عاجل|عاجله|حرجه|مهمه|مهام|المهام|متاخره|تذكير)", 3),
    ),
}

_COMPARE_RE = re.compile(
    r"(?:قارن|مقارنه|مقارنة|مقابل|عن الشهر الماضي|عن الاسبوع الماضي|"
    r"\bcompar\w*\b|\bpar rapport\b|\bversus\b|\bvs\b|\bcompared to\b|\bdiff(?:erence)?\b)",
    re.IGNORECASE,
)
_TREND_RE = re.compile(
    r"(?:مخطط|منحني|منحنى|رسم بياني|رسم|تطور|اتجاه|"
    r"\bchart\b|\bgraph(?:ique|e)?\b|\bplot\b|\bcourbe\b|\btrend\b|\bevolution\b|\btendance\b)",
    re.IGNORECASE,
)
_TOP_RE = re.compile(
    r"(?:اعلي|أعلى|اكثر|أكثر|افضل|أفضل|احسن|أحسن|اكبر|أكبر|متصدر|"
    r"\btop\b|\bbest\b|\bhighest\b|\bmost\b|\bmax(?:imum)?\b|\bmeilleur\w*\b|\bplus haut\w*\b|\bplus grand\w*\b)",
    re.IGNORECASE,
)
_BOTTOM_RE = re.compile(
    r"(?:اقل|أقل|ادني|أدنى|اضعف|أضعف|اسوا|أسوأ|اصغر|أصغر|منخفض|منخفضه|"
    r"\bbottom\b|\bworst\b|\blowest\b|\bleast\b|\bmin(?:imum)?\b|\bmoins\b|\bpire\w*\b|\bplus bas\w*\b|\bfaible\w*\b)",
    re.IGNORECASE,
)
_COUNT_RE = re.compile(
    r"(?:كم عدد|كم\b|شحال|قداش|\bcombien\b|\bnombre de\b|\bhow many\b|\bcount\b|\bnumber of\b)",
    re.IGNORECASE,
)
_LIST_RE = re.compile(
    r"(?:جدول|قائمه|لائحه|اعرض|اظهر|جميع|كل ال|"
    r"\btableau\b|\bliste\b|\bafficher?\b|\bmontrer?\b|\blist\b|\btable\b|\bshow all\b|\bquels sont\b|\bquelles sont\b)",
    re.IGNORECASE,
)
_DETAIL_RE = re.compile(
    r"(?:تفاصيل|التفاصيل|تفصيل|ملف|بطاقه|معلومات عن|للبقره|عن البقره|عن|"
    r"\bdetails?\b|\bfiche\b|\bprofile\b|\binfo\b|\babout\b)",
    re.IGNORECASE,
)
_SUMMARY_RE = re.compile(
    r"(?:كيف حال|حاله|وضع|وضعيه|ملخص|خلاصه|تقرير|بيلان|"
    r"\bcomment va\b|\betat\b|\bsituation\b|\bsynthese\b|\bbilan\b|\brapport\b|\bsummary\b|\bstatus\b|\boverview\b|\breport\b|\bhow is\b)",
    re.IGNORECASE,
)
_FOLLOWUP_PREFIX_RE = re.compile(
    r"^(?:و\s+|وال|et\s+|and\s+|what about\s+|how about\s+|qu en est il\s+|ماذا عن\s+|وماذا عن\s+)",
    re.IGNORECASE,
)
_FOLLOWUP_CUE_RE = re.compile(
    r"^(?:و\s+|et\s+|and\s+|what about\s+|how about\s+|qu en est il\s+|ماذا عن\s+|وماذا عن\s+)"
    r"|(?:التفاصيل|المخطط|المنحني|قارن|مقارنه|هذا الشهر|الشهر الماضي|الاسبوع الماضي|نفس|"
    r"\b(?:details?|chart|graph|graphique|compare|comparer|this month|last month|ce mois|mois dernier|same|pour la)\b)",
    re.IGNORECASE,
)
_AVERAGE_RE = re.compile(
    r"\b(?:moyenne|average|avg|mean)\b|(?:متوسط|المتوسط|معدل|المعدل)",
    re.IGNORECASE,
)
_GROWTH_RE = re.compile(
    r"\b(?:growth|croissance|gmq|adg|weight|weights|poids)\b|(?:نمو|النمو|وزن|اوزان|الوزن|الاوزان)",
    re.IGNORECASE,
)
_MISSING_SPECIES_RE = re.compile(
    r"(?:ثور|ثورا|ثيران|الثور|الثيران|فحل|فحول|غنم|غنمه|اغنام|الاغنام|خروف|خرفان|كبش|نعجه|"
    r"ماعز|عنزه|جمل|ابل|حصان|خيل|دجاج|دواجن|"
    r"\b(?:bull|bulls|taureau|taureaux|boeuf|boeufs|sheep|mouton|moutons|brebis|agneau|"
    r"goat|goats|chevre|chevres|camel|chameau|horse|cheval|chevaux|chicken|poultry|poule|poules)\b)",
    re.IGNORECASE,
)
_MANUAL_GUIDE_RE = re.compile(
    r"(?:كيف\s+(?:اضيف|اسجل|استعمل|استخدم|اطبع|اصدر|اعمل)|خطوات|شرح استخدام|"
    r"\bcomment\s+(?:ajouter|enregistrer|utiliser|importer|exporter|imprimer|configurer)\b|"
    r"\bhow\s+(?:to|do i)\s+(?:add|record|use|import|export|print|configure|scan)\b)",
    re.IGNORECASE,
)


def extract_slots(
    text: str,
    entities: dict[str, Any] | None = None,
    today: date | None = None,
    lang: str = "fr",
) -> dict[str, Any]:
    """Extract structured domain, operation, filters, and period from user text."""
    raw = str(text or "").strip()
    norm = _norm(raw)
    ref_today = today if isinstance(today, date) else date.today()
    ents = dict(entities or {})

    # 1. Domain scoring
    scores: dict[str, int] = {d: 0 for d in DOMAINS}
    for domain, patterns in _DOMAIN_PATTERNS.items():
        for pat, weight in patterns:
            if re.search(pat, norm, re.IGNORECASE):
                scores[domain] += weight

    # Disambiguate fodder vs ration vs finance
    if scores["fodder"] > 0 and re.search(
        r"(?:مخزون|يكفي|متبق|مورد|حصاد|قطع ارضيه|\b(?:stock|stocks|remaining|days left|fodder|fourrage|plots?|parcelle|supplier|fournisseur|harvest)\b)",
        norm,
    ):
        scores["fodder"] += 3
    if scores["ration"] > 0 and re.search(
        r"(?:خلطه|عليقه|احتياجات غذائيه|\b(?:best mix|feed mix|ration|nutrient|needs|inra|ufl|pdin)\b)",
        norm,
    ):
        scores["ration"] += 3
    if scores["finance"] > 0 and re.search(
        r"(?:ربح|ارباح|هامش|تكلفه|تكاليف|مصاريف|مداخيل|ايراد|دفعه|\b(?:profit|margin|cost|costs|expense|revenue|income|payment|benefice|marge|cout|depense|recette)\b)",
        norm,
    ):
        scores["finance"] += 3

    # Specific cow without explicit domain defaults to None (so cow lookup / context can decide),
    # unless milk/health/repro/explicit-herd keywords are also present.
    top_domain: str | None = None
    top_score = 0
    for d in DOMAINS:
        if scores[d] > top_score:
            top_score = scores[d]
            top_domain = d
    if top_score <= 0:
        top_domain = None

    # Market / supermarket prices are off-domain even when they use farm words
    # ("prix du lait au supermarché", "كم سعر الشعير في السوق").  Do not let the
    # finance domain or the query-engine rescue turn them into a farm answer.
    if re.search(
        r"(?:\bmarket\b|\bsupermarket\b|\bau marche\b|\bau supermarche\b|\bbourse\b|"
        r"سوق|سوبر ماركت|السوق)",
        norm,
        re.IGNORECASE,
    ) and not re.search(
        r"(?:\bmy farm\b|\bour farm\b|\bnotre ferme\b|\bma ferme\b|"
        r"مزرعتي|مزرعتنا|القطيع|our herd|notre troupeau)",
        norm,
        re.IGNORECASE,
    ):
        top_domain = None

    # Prefer milk over herd if milk is mentioned alongside "cows" (e.g. "top 5 milk cows", "أعلى أبقار حليب")
    if scores["milk"] >= 3 and top_domain == "herd" and scores["milk"] >= scores["herd"]:
        top_domain = "milk"
    # Prefer health over herd for "sick cows" / "أبقار مريضة"
    if scores["health"] >= 3 and top_domain == "herd":
        top_domain = "health"
    # Prefer repro over herd for "pregnant cows" / "أبقار حامل" / "vaches gestantes"
    if scores["repro"] >= 3 and top_domain == "herd":
        top_domain = "repro"
    # Prefer ration over herd for "best food mix for group G1" / "besoins nutritionnels du groupe"
    if scores["ration"] >= 3 and top_domain == "herd":
        top_domain = "ration"

    # 2. Cow ID / Animal kind / Group / Status filters
    cow_id = ents.get("cow_id")
    if not cow_id:
        m_cow = re.search(
            r"(?:بقره|البقره|vache|cow|pour la|عن البقره|رقم)\s*#?\s*([a-zA-Z]*\d+[a-zA-Z0-9_-]*)",
            norm,
        )
        if m_cow:
            cand = m_cow.group(1)
            # Avoid capturing count ("15 بقرة") or days ("7 jours")
            if not re.search(rf"\b{re.escape(cand)}\s+(?:بقره|بقر|ابقار|vache|vaches|cow|cows|يوم|ايام|jours?|days?)\b", norm):
                cow_id = cand

    explicit_herd_kw = bool(
        re.search(
            r"\b(?:herd|troupeau|effectif|cheptel|growth|croissance|weight|weights|poids|adg|gmq|pen|pens|parc|parcs|composition|breed|race)\b|"
            r"(?:قطيع|القطيع|نمو|النمو|وزن|اوزان|حظيره|حظائر|تركيبه|سلاله|عدد البقر|كم بقره)",
            norm,
        )
    )
    if cow_id and top_domain == "herd" and not explicit_herd_kw:
        top_domain = None

    group_id = ents.get("group_id")
    animal_kind: str | None = None
    if re.search(r"\b(?:heifer|heifers|genisse|genisses)\b|(?:عجله|عجلات|العجلات)", norm):
        animal_kind = "heifer"
    elif re.search(r"\b(?:calf|calves|veau|veaux)\b|(?:عجل|عجول|العجول)", norm):
        animal_kind = "calf"
    elif re.search(r"\b(?:cow|cows|vache|vaches)\b|(?:بقره|بقر|ابقار|الابقار|البقر)", norm):
        animal_kind = "cow"

    statuses: list[str] = []
    if re.search(r"(?:مريض|مريضه|مريضات|مرضي|\bsick\b|\bmalade\w*\b|\bill\b)", norm):
        statuses.append("sick")
    if re.search(r"(?:حامل|حوامل|عشار|\bpregnant\b|\bgestante\w*\b)", norm):
        statuses.append("pregnant")
    if re.search(r"(?:جافه|جافات|\bdry\b|\btarie\w*\b)", norm):
        statuses.append("dry")
    if re.search(r"(?:حلوب|\blactating\b|\blactante\w*\b)", norm):
        statuses.append("lactating")
    if re.search(r"(?:مفتوحه|فارغه|\bopen\b|\bouverte\w*\b)", norm):
        statuses.append("open")
    if re.search(r"(?:منخفض|ضعيف|\blow\b|\bfaible\w*\b|\bbasse\b)", norm) and (top_domain == "milk" or scores["milk"] > 0):
        statuses.append("low_milk")

    # 3. Limit extraction ("top 5", "أعلى 5", "15 بقرة")
    limit: int | None = None
    m_top_lim = re.search(
        r"(?:اعلي|أعلى|افضل|أفضل|اقل|أقل|اول|أول|\btop\b|\bbottom\b|\bfirst\b|\bpremiers?\b|\bmeilleur\w*\b)\s*(\d{1,3})\b",
        norm,
    )
    if m_top_lim:
        limit = max(1, min(100, int(m_top_lim.group(1))))
    elif ents.get("cow_count"):
        limit = int(ents["cow_count"])

    # 4. Operation detection
    has_compare = bool(_COMPARE_RE.search(norm))
    has_trend = bool(_TREND_RE.search(norm))
    has_top = bool(_TOP_RE.search(norm))
    has_bottom = bool(_BOTTOM_RE.search(norm))
    has_count = bool(_COUNT_RE.search(norm))
    has_list = bool(_LIST_RE.search(norm))
    has_detail = bool(_DETAIL_RE.search(norm))

    if has_compare:
        operation = "compare"
    elif has_trend:
        operation = "trend"
    elif has_top and (animal_kind or top_domain in {"milk", "herd", "finance", "fodder"}):
        operation = "top"
    elif has_bottom and (animal_kind or top_domain in {"milk", "herd", "finance", "fodder"}):
        operation = "bottom"
    elif has_count:
        operation = "count"
    elif has_list:
        operation = "list"
    elif has_detail or cow_id:
        operation = "detail"
    elif _SUMMARY_RE.search(norm) or top_domain is not None:
        operation = "summary"
    else:
        operation = "summary"

    # 5. Period & compare_target extraction
    compare_target: str | None = None
    if has_compare:
        if re.search(r"(?:الشهر الماضي|شهر الماضي|mois dernier|mois precedent|last month|previous month)", norm):
            compare_target = "last_month"
        elif re.search(r"(?:الاسبوع الماضي|اسبوع الماضي|semaine derniere|semaine precedente|last week|previous week)", norm):
            compare_target = "last_week"
        elif re.search(r"(?:امس|البارحه|\bhier\b|\byesterday\b)", norm):
            compare_target = "yesterday"
        else:
            compare_target = "previous_period"

    period_code: str | None = None
    period_days: int | None = None
    start_date: str | None = None
    end_date: str | None = None
    period_explicit = False

    if ents.get("target_date"):
        td = str(ents["target_date"])
        start_date = td
        end_date = td
        period_days = 1
        period_code = "yesterday" if td == (ref_today - timedelta(days=1)).isoformat() else (
            "today" if td == ref_today.isoformat() else "custom"
        )
        period_explicit = True
    elif ents.get("days") and not (has_compare and compare_target in {"last_month", "last_week"}):
        d = max(1, min(365, int(ents["days"])))
        period_days = d
        end_date = ref_today.isoformat()
        start_date = (ref_today - timedelta(days=d - 1)).isoformat()
        if d == 1:
            period_code = "today"
        elif d == 7:
            period_code = "7d"
        elif d == 30:
            period_code = "30d"
        else:
            period_code = f"{d}d"
        period_explicit = True

    if re.search(r"(?:هذا الشهر|الشهر الحالي|\bce mois\b|\bthis month\b|\bmonthly\b|شهري)", norm) and not has_compare:
        s_d = ref_today.replace(day=1)
        period_code = "this_month"
        period_days = (ref_today - s_d).days + 1
        start_date = s_d.isoformat()
        end_date = ref_today.isoformat()
        period_explicit = True
    elif re.search(r"(?:هذا الشهر|الشهر الحالي|\bce mois\b|\bthis month\b)", norm) and has_compare:
        s_d = ref_today.replace(day=1)
        period_code = "this_month"
        period_days = (ref_today - s_d).days + 1
        start_date = s_d.isoformat()
        end_date = ref_today.isoformat()
        period_explicit = True
    elif re.search(r"(?:الشهر الماضي|شهر الماضي|mois dernier|last month)", norm) and not has_compare:
        s_d, e_d = _prev_month_bounds(ref_today)
        period_code = "last_month"
        period_days = (e_d - s_d).days + 1
        start_date = s_d.isoformat()
        end_date = e_d.isoformat()
        period_explicit = True
    elif re.search(r"(?:هذا الاسبوع|\bcette semaine\b|\bthis week\b)", norm):
        s_d = ref_today - timedelta(days=6)
        period_code = "7d"
        period_days = 7
        start_date = s_d.isoformat()
        end_date = ref_today.isoformat()
        period_explicit = True
    elif re.search(r"(?:الاسبوع الماضي|semaine derniere|last week)", norm) and not has_compare:
        e_d = ref_today - timedelta(days=7)
        s_d = e_d - timedelta(days=6)
        period_code = "last_week"
        period_days = 7
        start_date = s_d.isoformat()
        end_date = e_d.isoformat()
        period_explicit = True
    elif re.search(r"(?:اليوم|\baujourd hui\b|\btoday\b)", norm) and not period_explicit:
        period_code = "today"
        period_days = 1
        start_date = ref_today.isoformat()
        end_date = ref_today.isoformat()
        period_explicit = True

    if period_code is None:
        # Default fallback window (non-explicit so session memory can override)
        period_code = "7d" if operation in {"trend", "top", "bottom"} else "today"
        period_days = 7 if period_code == "7d" else 1
        end_date = ref_today.isoformat()
        start_date = (ref_today - timedelta(days=period_days - 1)).isoformat()

    has_followup_prefix = bool(_FOLLOWUP_PREFIX_RE.search(norm))
    is_followup_cue = bool(_FOLLOWUP_CUE_RE.search(norm)) and top_domain is None
    if top_domain is None and re.search(
        r"^(?:و\s+|وال|ولل|et\s+|and\s+|what about\s+|how about\s+|ماذا عن\s+|وماذا عن\s+|pour la\s+|pour le\s+)",
        norm,
    ):
        is_followup_cue = True

    subtopic: str | None = None
    if _GROWTH_RE.search(norm):
        subtopic = "growth"
    elif _AVERAGE_RE.search(norm):
        subtopic = "average"

    has_health_signal = bool(ents.get("has_health_signal")) or bool(ents.get("symptoms")) or scores["health"] > 0
    missing_species = bool(_MISSING_SPECIES_RE.search(norm)) and not has_health_signal

    is_manual_howto = bool(_MANUAL_GUIDE_RE.search(norm))
    is_farm_query = (
        not is_manual_howto
        and not ents.get("setting_key")
        and not missing_species
        and (top_domain is not None or bool(cow_id) or bool(group_id) or bool(statuses) or bool(ents.get("animal_tag")))
    )

    # Determine if query should prefer the universal query engine over narrow legacy intents
    prefer_query_engine = False
    if top_domain == "soil":
        prefer_query_engine = True
    elif has_health_signal and not (operation in {"compare", "count", "list"} and not ents.get("has_clinical_symptoms") and not ents.get("species") in {"sheep", "chicken", "camels", "turkey", "pigeons", "fish"}):
        prefer_query_engine = False
    elif is_farm_query and top_domain != "ration" and operation in {"top", "bottom", "compare"}:
        prefer_query_engine = True
    elif top_domain == "fodder" and re.search(
        r"(?:يكفي|متبق|ايام|\bremaining\b|\bdays left\b|\breste\b|\bjours restants\b|\bautonomie\b|\bplots?\b|\bparcelle|\bsupplier|\bfournisseur)",
        norm,
    ):
        prefer_query_engine = True
    elif top_domain == "milk" and re.search(
        r"(?:كيف حال|وضع|\bstatus\b|\boverview\b|\bsummary\b|اليوم|\btoday\b|\baujourd)",
        norm,
    ) and not ents.get("wants_print"):
        prefer_query_engine = True
    elif top_domain == "finance" and re.search(
        r"(?:ارباح|مداخيل|ايراد|دفعات|\bprofit\b|\brevenue\b|\bpayments?\b|\bbenefice\b|\brecette|\bpaiement)",
        norm,
    ) and not ents.get("wants_print"):
        prefer_query_engine = True

    return {
        "raw": raw,
        "norm": norm,
        "lang": lang,
        "domain": top_domain,
        "subtopic": subtopic,
        "domain_scores": scores,
        "operation": operation,
        "filters": {
            "cow_id": cow_id,
            "group_id": group_id,
            "animal_kind": animal_kind,
            "statuses": statuses,
            "limit": limit,
        },
        "period": {
            "code": period_code,
            "days": period_days,
            "start_date": start_date,
            "end_date": end_date,
            "explicit": period_explicit,
            "compare_target": compare_target,
        },
        "has_followup_prefix": has_followup_prefix,
        "is_followup_cue": is_followup_cue,
        "is_manual_howto": is_manual_howto,
        "is_farm_query": is_farm_query,
        "prefer_query_engine": prefer_query_engine,
    }
