"""Shared normalization, templating and localization helpers."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Callable
import html as _html
import re
import sys

# Make the repo root importable (for ``logic``) in both package and
# standalone (``import <module>``) execution modes.
_ROOT_DIR = str(Path(__file__).resolve().parent.parent.parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from backend.core import logic as L

_AR_DIACRITICS_RE = re.compile(r"[\u064B-\u065F\u0670\u0640]")


_AR_DIGITS_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


_LATIN_TRANS = str.maketrans({
    "à": "a", "â": "a", "ä": "a",
    "ç": "c",
    "é": "e", "è": "e", "ê": "e", "ë": "e",
    "î": "i", "ï": "i",
    "ô": "o", "ö": "o",
    "ù": "u", "û": "u", "ü": "u",
    "ÿ": "y",
    "œ": "oe", "æ": "ae",
})


def _loc(lang: str, ar: str, fr: str, en: str) -> str:
    if lang == "ar":
        return ar
    if lang == "fr":
        return fr
    return en


def _esc(val: Any) -> str:
    return _html.escape(str("" if val is None else val), quote=True)


def _html_table(columns: list[str], rows: list[list[Any]], empty_text: str = "—") -> str:
    head = "".join(f"<th>{_esc(c)}</th>" for c in columns)
    if rows:
        body = "".join(
            "<tr>" + "".join(f"<td>{_esc('—' if cell is None else cell)}</td>" for cell in row) + "</tr>"
            for row in rows
        )
    else:
        body = f'<tr><td colspan="{max(1, len(columns))}">{_esc(empty_text)}</td></tr>'
    return f'<div class="table-wrap"><table class="t"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def normalize_text(text: str) -> str:
    """Normalize AR/FR/EN text for resilient matching without corrupting root words."""
    s = str(text or "").strip().translate(_AR_DIGITS_TRANS).lower().translate(_LATIN_TRANS)
    s = _AR_DIACRITICS_RE.sub("", s)
    s = (
        s.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ى", "ي")
        .replace("ة", "ه")
        .replace("ؤ", "و")
        .replace("ئ", "ي")
    )
    # Normalize compound Arabic question words often typed without spaces
    s = s.replace("ماهي", "ما هي").replace("ماهو", "ما هو")
    s = s.replace("واشهي", "واش هي").replace("شنوهي", "شنو هي")
    s = re.sub(r"[\u060C\u061B\u061F\u0640]+", " ", s)
    s = re.sub(r"[^\w\u0600-\u06FF]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


_TOKEN_SYNONYMS: dict[str, str] = {
    # Cows
    "بقره": "cow", "بقرات": "cow", "بقر": "cow", "ابقار": "cow", "البقر": "cow",
    "الابقار": "cow", "البقره": "cow", "البقرات": "cow", "بقرت": "cow",
    "للبقره": "cow", "للبقر": "cow", "للابف": "cow", "للابف": "cow", "للابفار": "cow", "للالبقار": "cow", "للبقرات": "cow",
    "vache": "cow", "vaches": "cow", "cow": "cow", "cows": "cow",
    # Heifers
    "عجله": "heifer", "عجلات": "heifer", "العجله": "heifer", "العجلات": "heifer",
    "genisse": "heifer", "genisses": "heifer", "heifer": "heifer", "heifers": "heifer",
    # Calves
    "عجل": "calf", "عجول": "calf", "العجل": "calf", "العجول": "calf",
    "veau": "calf", "veaux": "calf", "calf": "calf", "calves": "calf",
    # Bulls (adult intact males — tracked separately so missing/0 bulls is answered directly)
    "ثور": "bull", "ثورا": "bull", "ثيران": "bull", "الثيران": "bull", "الثور": "bull",
    "فحل": "bull", "فحول": "bull", "الفحول": "bull", "الفحل": "bull",
    "taureau": "bull", "taureaux": "bull", "boeuf": "bull", "boeufs": "bull",
    "bull": "bull", "bulls": "bull", "ox": "bull", "oxen": "bull",
    # Additional farm & non-cattle species
    "غنم": "sheep", "غنمه": "sheep", "اغنام": "sheep", "الاغنام": "sheep", "خروف": "sheep", "خرفان": "sheep", "خرافي": "sheep",
    "كبش": "sheep", "كباش": "sheep", "نعجه": "sheep", "نعاج": "sheep",
    "mouton": "sheep", "moutons": "sheep", "brebis": "sheep", "agneau": "sheep", "agneaux": "sheep",
    "belier": "sheep", "sheep": "sheep", "lamb": "sheep", "lambs": "sheep", "ewe": "sheep", "ewes": "sheep", "ram": "sheep",
    "ماعز": "goat", "عنزه": "goat", "معزه": "goat", "جدي": "goat", "تيوس": "goat",
    "chevre": "goat", "chevres": "goat", "bouc": "goat", "goat": "goat", "goats": "goat",
    "جمل": "camel", "جمال": "camel", "ابل": "camel", "الابل": "camel", "ناقه": "camel", "الناقه": "camel",
    "chameau": "camel", "chameaux": "camel", "chamelle": "camel", "dromadaire": "camel", "camel": "camel", "camels": "camel",
    "حصان": "horse", "خيل": "horse", "خيول": "horse", "فرس": "horse", "cheval": "horse", "chevaux": "horse", "horse": "horse", "horses": "horse",
    "دجاج": "poultry", "دجاجه": "poultry", "دواجن": "poultry", "الدجاج": "poultry", "طيور": "poultry",
    "poule": "poultry", "poules": "poultry", "poulet": "poultry", "poulets": "poultry", "volaille": "poultry",
    "chicken": "poultry", "chickens": "poultry", "poultry": "poultry", "hen": "poultry", "hens": "poultry",
    "داندو": "turkey", "الداندو": "turkey", "رومي": "turkey", "dinde": "turkey", "dindes": "turkey", "dindon": "turkey", "turkey": "turkey", "turkeys": "turkey",
    "حمام": "pigeon", "حمامه": "pigeon", "الحمام": "pigeon", "pigeon": "pigeon", "pigeons": "pigeon",
    "سمك": "fish", "اسماك": "fish", "السمك": "fish", "سمكه": "fish", "حوت": "fish", "الحوت": "fish", "poisson": "fish", "poissons": "fish", "fish": "fish",
    # Herd
    "قطيع": "herd", "القطيع": "herd", "تسيير": "herd",
    "troupeau": "herd", "effectif": "herd", "cheptel": "herd", "herd": "herd",
    # Sick / clinical health / symptoms / vet
    "مريض": "sick", "مريضه": "sick", "مريضات": "sick", "مرضي": "sick",
    "مرض": "sick", "المريض": "sick", "المريضه": "sick", "المريضات": "sick",
    "المرضي": "sick", "تعبان": "sick", "تعبانه": "sick", "مصاب": "sick", "مصابه": "sick",
    "علاج": "treatment", "العلاج": "treatment", "دواء": "treatment", "ادويه": "treatment", "مضاد": "treatment",
    "التهاب": "mastitis", "ضرع": "mastitis", "الضرع": "mastitis", "سخونه": "fever", "سخانه": "fever", "حمي": "fever", "حراره": "fever",
    "malade": "sick", "malades": "sick", "maladie": "sick", "maladies": "sick",
    "souffrant": "sick", "souffrante": "sick", "souffrants": "sick", "souffrantes": "sick",
    "mammite": "mastitis", "mammites": "mastitis", "fievre": "fever",
    "traitement": "treatment", "traitements": "treatment", "sanitaire": "health", "sante": "health", "صحه": "health", "الصحه": "health",
    "sick": "sick", "ill": "sick", "illness": "sick", "diseased": "sick", "mastitis": "mastitis", "fever": "fever",
    "treatment": "treatment", "treatments": "treatment", "health": "health",
    "اعراض": "symptom", "symptome": "symptom", "symptomes": "symptom", "symptom": "symptom", "symptoms": "symptom",
    "اسهال": "symptom", "انتفاخ": "symptom", "تخمه": "symptom", "سعال": "symptom", "كحه": "symptom", "عرج": "symptom",
    "يعرج": "symptom", "جرح": "symptom", "شلل": "symptom", "عطس": "symptom", "جفاف": "symptom", "طفح": "symptom",
    "طفيليات": "symptom", "قراد": "symptom", "قمل": "symptom", "يطفو": "symptom", "زعانف": "symptom", "خياشيم": "symptom",
    "diarrhea": "symptom", "diarrhee": "symptom", "bloating": "symptom", "ballonnement": "symptom", "meteorisation": "symptom",
    "cough": "symptom", "coughing": "symptom", "toux": "symptom", "tousse": "symptom", "lameness": "symptom", "limping": "symptom", "boiterie": "symptom", "boite": "symptom",
    "floating": "symptom", "flotte": "symptom", "nageoires": "symptom", "branchies": "symptom", "gill": "symptom", "gills": "symptom",
    "appetite": "symptom", "appetit": "symptom", "ياكلش": "symptom", "ماياكلش": "symptom", "شهيه": "symptom",
    "بيطري": "vet", "veterinaire": "vet", "vet": "vet", "veterinarian": "vet", "antibiotic": "treatment", "antibiotique": "treatment",
    # Withdrawals
    "انتظار": "withdrawal", "سحب": "withdrawal", "الانتظار": "withdrawal",
    "delai": "withdrawal", "attente": "withdrawal", "withdrawal": "withdrawal", "withdrawals": "withdrawal",
    # Vaccines
    "تطعيم": "vaccine", "تطعيمات": "vaccine", "التطعيم": "vaccine", "التطعيمات": "vaccine",
    "لقاح": "vaccine", "اللقاح": "vaccine", "تحصين": "vaccine",
    "vaccin": "vaccine", "vaccins": "vaccine", "vaccination": "vaccine", "vaccinations": "vaccine", "vaccine": "vaccine", "vaccines": "vaccine",
    # Events
    "حدث": "event", "احداث": "event", "الحدث": "event", "الاحداث": "event", "وقائع": "event",
    "evenement": "event", "evenements": "event", "incident": "event", "incidents": "event",
    "event": "event", "events": "event", "logged": "event",
    # Alerts
    "تنبيه": "alert", "تنبيهات": "alert", "التنبيهات": "alert", "التنبيه": "alert",
    "انذار": "alert", "انذارات": "alert", "عاجل": "urgent", "عاجله": "urgent", "العاجله": "urgent",
    "حرج": "urgent", "حرجه": "urgent", "الحرجه": "urgent",
    "alerte": "alert", "alertes": "alert", "urgent": "urgent", "urgente": "urgent", "urgentes": "urgent",
    "alert": "alert", "alerts": "alert",
    # Tasks
    "مهمه": "task", "مهام": "task", "المهام": "task", "المهمه": "task",
    "tache": "task", "taches": "task", "task": "task", "tasks": "task",
    # Table / list
    "جدول": "table", "جداول": "table", "بجدول": "table", "الجدول": "table",
    "قائمه": "list", "القائمه": "list", "لائحه": "list", "اللائحه": "list",
    "ارقام": "ids", "اسماء": "names", "اعرض": "show", "اعرضهم": "show", "اظهر": "show", "اعطني": "give", "اعطيني": "give", "هات": "give",
    "tableau": "table", "liste": "list", "afficher": "show", "affiche": "show", "montre": "show", "montrer": "show",
    "donne": "give", "donner": "give", "table": "table", "list": "list", "show": "show", "give": "give", "rows": "table",
    # Repro filters
    "حامل": "pregnant", "حوامل": "pregnant", "الحامل": "pregnant", "الحوامل": "pregnant", "عشار": "pregnant",
    "gestante": "pregnant", "gestantes": "pregnant", "pregnant": "pregnant",
    "جافه": "dry", "جافات": "dry", "الجافه": "dry", "الجافات": "dry",
    "tarie": "dry", "taries": "dry", "dry": "dry",
    "مفتوحه": "open", "فارغه": "open", "ouverte": "open", "ouvertes": "open", "open": "open",
    "حلوب": "lactating", "الحلوب": "lactating", "حلوبه": "lactating", "lactante": "lactating", "lactantes": "lactating", "lactating": "lactating",
    # Low milk filter
    "منخفض": "low", "منخفضه": "low", "ضعيف": "low", "ضعيفه": "low", "قليل": "low", "قليله": "low",
    "faible": "low", "basse": "low", "low": "low",
    # Time
    "اليوم": "today", "يوم": "day", "aujourd": "today", "hui": "today", "today": "today",
    "اسبوع": "week", "الاسبوع": "week", "اسبوعي": "weekly", "الاسبوعي": "weekly", "semaine": "week", "hebdomadaire": "weekly", "week": "week", "weekly": "weekly",
    "شهر": "month", "الشهر": "month", "شهري": "monthly", "الشهري": "monthly", "mois": "month", "mensuel": "monthly", "month": "month", "monthly": "monthly",
    # Finance terms
    "ربح": "finance", "ارباح": "finance", "هامش": "finance", "الهامش": "finance", "مكسب": "finance", "خساره": "finance",
    "تكلفه": "finance", "تكاليف": "finance", "التكلفه": "finance", "التكاليف": "finance", "مصاريف": "finance", "المصاريف": "finance",
    "مصروف": "finance", "سعر": "finance", "ثمن": "finance", "مداخيل": "finance", "المداخيل": "finance", "ايراد": "finance", "ايرادات": "finance",
    "profit": "finance", "profits": "finance", "marge": "finance", "marges": "finance", "cout": "finance", "couts": "finance",
    "depense": "finance", "depenses": "finance", "recette": "finance", "recettes": "finance", "revenu": "finance",
    "rentabilite": "finance", "benefice": "finance", "margin": "finance", "cost": "finance", "costs": "finance",
    "revenue": "finance", "expense": "finance", "expenses": "finance", "income": "finance", "iofc": "finance", "price": "finance",
    # Feed / Ration terms
    "علف": "feed", "اعلاف": "feed", "الاعلاف": "feed", "العلف": "feed", "عليقه": "feed", "العليقه": "feed", "علائق": "feed",
    "علفيه": "feed", "علفية": "feed", "علفي": "feed",
    "خلطه": "feed", "الخلطه": "feed", "مخزون": "feed_stock", "المخزون": "feed_stock", "سيلاج": "feed", "دريس": "feed", "تبن": "feed", "فصه": "feed",
    "ration": "feed", "rations": "feed", "aliment": "feed", "aliments": "feed", "alimentation": "feed", "dalimentation": "feed", "fourrage": "feed", "fourrages": "feed",
    "stock": "feed_stock", "ensilage": "feed", "foin": "feed", "concentre": "feed", "feed": "feed", "feeds": "feed", "forage": "feed", "hay": "feed", "silage": "feed",
    # Milk terms
    "حليب": "milk", "الحليب": "milk", "ادرار": "milk", "الادرار": "milk", "حلب": "milk", "الحلب": "milk",
    "lait": "milk", "laitiere": "milk", "milk": "milk", "yield": "milk", "production": "production", "انتاج": "production", "الانتاج": "production",
    # Report terms
    "تقرير": "report", "التقرير": "report", "تقارير": "report", "التقارير": "report",
    "rapport": "report", "rapports": "report", "report": "report", "reports": "report", "bilan": "report", "ملخص": "summary", "synthese": "summary", "summary": "summary",
}


def _strip_ar_affix(tok: str) -> str:
    """Safely normalize Arabic definite article 'ال' or preposition 'و'/'ل' + 'ال'."""
    if tok in _TOKEN_SYNONYMS:
        return _TOKEN_SYNONYMS[tok]
    if len(tok) >= 5 and tok.startswith("وال") and tok[1:] in _TOKEN_SYNONYMS:
        return _TOKEN_SYNONYMS[tok[1:]]
    if len(tok) >= 5 and tok.startswith("لل") and tok[2:] in _TOKEN_SYNONYMS:
        return _TOKEN_SYNONYMS[tok[2:]]
    if len(tok) >= 5 and tok.startswith("ال"):
        inner = tok[2:]
        if inner in _TOKEN_SYNONYMS:
            return _TOKEN_SYNONYMS[inner]
    return _TOKEN_SYNONYMS.get(tok, tok)


def semantic_tokens(text: str) -> list[str]:
    norm = normalize_text(text)
    if not norm:
        return []
    return [_strip_ar_affix(t) for t in norm.split() if t]


def _has_phrase(norm: str, patterns: tuple[str, ...]) -> bool:
    for p in patterns:
        if re.search(rf"(?:^| ){re.escape(p)}(?: |$)", norm):
            return True
    return False
