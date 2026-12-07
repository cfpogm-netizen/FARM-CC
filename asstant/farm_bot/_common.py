"""Shared constants, normalization, tokenization and lightweight scoring helpers."""
from __future__ import annotations


import base64
import difflib
import hashlib
import io
import json
import re
import threading
import unicodedata
import weakref
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

try:
    import numpy as np
    _HAS_NUMPY = True
except ImportError:  # pragma: no cover - stdlib fallback if numpy is absent
    np = None  # type: ignore[assignment]
    _HAS_NUMPY = False

try:
    from .. import (
        binary_bundle,
        bundle_crypto,
        dataset_loader,
        dialogue_planner,
        farm_actions,
        farm_query_engine,
        jev_refit,
        slot_extractor,
    )
except ImportError:  # pragma: no cover - direct script execution fallback
    import binary_bundle  # type: ignore[no-redef]
    import bundle_crypto  # type: ignore[no-redef]
    import dataset_loader  # type: ignore[no-redef]
    import dialogue_planner  # type: ignore[no-redef]
    import farm_actions  # type: ignore[no-redef]
    import farm_query_engine  # type: ignore[no-redef]
    import jev_refit  # type: ignore[no-redef]
    import slot_extractor  # type: ignore[no-redef]

DEFAULT_KNOWLEDGE_PATH = Path(__file__).resolve().parent.parent / "dataset" / "bot_knowledge.json"


DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent.parent / "dataset" / "manual_catalog.json"


DEFAULT_DATASET_DIR = Path(__file__).resolve().parent.parent / "dataset"


DEFAULT_BIN_PATH = Path(__file__).resolve().parent.parent / "assistant.bin"


_ARABIC_CHAR_RE = re.compile(r"[؀-ۿ]")


_ARABIC_DIACRITICS_RE = re.compile(r"[ً-ٰٟۖ-ۭـ]")


_ARABIC_DIGIT_TRANS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


_EN_MARKERS = {
    "cow", "cows", "herd", "milk", "average", "avg", "feed", "cost", "weekly",
    "daily", "monthly", "report", "sick", "pregnant", "yield", "alert", "alerts",
    "set", "setting", "threshold", "temperature", "enable", "disable", "reminder",
    "reminders", "milking", "help", "hello", "hi", "check", "days", "day",
    "graph", "chart", "plot", "draw", "print", "printable", "open", "show",
    "calculate", "compute", "best", "optimal", "optimize", "optimise", "ration",
    "mix", "food", "feeds", "needs", "need", "requirement", "requirements",
    "stock", "shortage", "shortages", "runout", "forecast", "conception",
    "calving", "interval", "pregnancy", "growth", "gain", "gmq", "weight",
    "costs", "margin", "litre", "liter", "total", "production", "composition",
    "size", "dry", "delivered", "buy", "purchase", "what", "who", "when",
    "where", "why", "how", "capital", "please", "sorry",
    # Health, symptoms, vet & multi-species English markers
    "illness", "symptom", "symptoms", "fever", "infection", "inflammation",
    "pain", "swelling", "wound", "injury", "weakness", "fatigue", "isolation",
    "quarantine", "appetite", "eating", "bloating", "diarrhea", "constipation",
    "vomiting", "dehydration", "rumination", "cough", "coughing", "sneezing",
    "nasal", "discharge", "breathing", "difficulty", "limping", "lameness",
    "paralyzed", "stand", "mastitis", "udder", "blood", "eggs", "drop", "skin",
    "rash", "hair", "feather", "feathers", "parasites", "ticks", "lice",
    "floating", "fin", "rot", "gill", "gills", "vet", "veterinarian",
    "vaccine", "vaccination", "medicine", "antibiotic", "treatment", "dose",
    "checkup", "diagnosis", "analysis", "sheep", "lamb", "ewe", "chicken",
    "chickens", "hen", "poultry", "camel", "camels", "turkey", "turkeys",
    "pigeon", "pigeons", "fish", "pond", "pen", "coop", "enclosure", "barn",
    "health", "healthy", "stopped", "loss", "not", "has", "have", "my",
}


_FR_MARKERS = {
    "vache", "vaches", "troupeau", "lait", "moyenne", "laitiere", "cout",
    "alimentation", "aliments", "semaine", "jour", "jours", "rapport",
    "ferme", "gestante", "gestantes", "malade", "malades", "rendement",
    "seuil", "temperature", "activer", "desactiver", "rappel", "rappels",
    "traite", "regler", "prix", "bonjour", "salut", "aide", "fiche",
    "graphique", "graphe", "courbe", "tracer", "imprimer", "imprimable",
    "hebdomadaire", "mensuel", "journalier", "ouvrir", "aller", "stock",
    "calcule", "calculer", "meilleur", "meilleure", "optimal", "optimale",
    "optimiser", "ration", "melange", "besoin", "besoins", "penurie",
    "prevision", "conception", "velage", "intervalle", "gestation",
    "croissance", "gain", "poids", "marge", "litre", "total", "production",
    "composition", "taille", "tarie", "taries", "livre", "aliment",
    "fourrage", "fourrages", "acheter", "couts", "quel", "quelle", "quels",
    "quelles", "comment", "pourquoi", "quand", "combien",
    # Health, symptoms, vet & multi-species French markers
    "maladie", "symptome", "symptomes", "fievre", "infection", "inflammation",
    "douleur", "gonflement", "enflure", "blessure", "plaie", "faiblesse",
    "fatigue", "amaigrissement", "isolement", "quarantaine", "perte", "appetit",
    "mange", "ballonnement", "meteorisation", "diarrhee", "constipation",
    "vomissement", "deshydratation", "rumination", "arret", "toux", "tousse",
    "eternuement", "ecoulement", "nasal", "respiratoire", "dyspnee", "boiterie",
    "boite", "paralysie", "lever", "mammite", "pis", "sang", "ponte", "baisse",
    "eruption", "cutanee", "poils", "plumes", "parasites", "tiques", "poux",
    "poisson", "flotte", "pourriture", "nageoires", "branchies", "veterinaire",
    "medicament", "antibiotique", "traitement", "dose", "bilan", "diagnostic",
    "analyse", "vaccin", "vaccination", "mouton", "brebis", "agneau", "poulet",
    "poule", "volaille", "chameau", "chamelle", "dromadaire", "dinde", "pigeon",
    "bassin", "etang", "poulailler", "bergerie", "enclos", "sante", "sanitaire",
}


_STOPWORDS = {
    # English grammar words (normalized)
    "what", "which", "who", "when", "where", "why", "how", "is", "are", "was",
    "were", "do", "does", "did", "can", "could", "will", "would", "should",
    "the", "a", "an", "of", "for", "to", "in", "on", "at", "by", "from",
    "with", "over", "this", "that", "these", "those", "my", "our", "we", "i",
    "me", "us", "you", "your", "any", "and", "or", "be", "have", "has",
    # French grammar words (normalized)
    "quel", "quelle", "quels", "quelles", "est", "sont", "et", "ou", "le",
    "la", "les", "l", "un", "une", "des", "du", "de", "d", "au", "aux",
    "pour", "par", "sur", "dans", "en", "ce", "cet", "cette", "ces", "notre",
    "nos", "mon", "ma", "mes", "nous", "vous", "je", "tu", "il", "elle", "y",
    "avons", "avez", "moi", "que", "qui", "quoi",
    # Arabic grammar words (normalized)
    "ما", "هي", "هو", "هم", "هل", "كم", "كيف", "اين", "متي", "من", "في",
    "علي", "الي", "عن", "مع", "و", "او", "هذا", "هذه", "تلك", "ذلك",
    "لدينا", "لنا", "لي", "اي", "ان",
}


_PLACEHOLDERS = {"numtoken", "datetoken", "grouptoken"}


_DAY_WORDS = sorted(
    {
        "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30, "forty": 40,
        "fifty": 50, "sixty": 60, "ninety": 90, "one hundred": 100,
        "dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "quarante": 40,
        "cinquante": 50, "soixante": 60, "quatre-vingt-dix": 90, "cent": 100,
        "عشرة": 10, "خمسة عشر": 15, "عشرين": 20, "ثلاثين": 30, "أربعين": 40,
        "اربعين": 40, "خمسين": 50, "ستين": 60, "سبعين": 70, "ثمانين": 80,
        "تسعين": 90, "مئة": 100, "مائة": 100,
    }.items(),
    key=lambda item: -len(item[0]),
)


CATALOG_LEAD_MARGIN = 0.05


_ENTRY_EMB_CACHE: dict[tuple[str, str], Any] = {}


def normalize_for_nlu(text: str) -> str:
    """Normalize multilingual text (EN/FR/AR), Arabic letter variants, and concrete numbers."""
    s = str(text or "").strip().lower()
    s = s.translate(_ARABIC_DIGIT_TRANS)
    s = unicodedata.normalize("NFKD", s)
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = _ARABIC_DIACRITICS_RE.sub("", s)
    # Arabic character unification (e.g. ا / أ / إ / آ / ٱ, ى / ي / ئ, ة / ه, ؤ / و, ك / ک)
    s = (
        s.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ى", "ي")
        .replace("ی", "ي")
        .replace("ئ", "ي")
        .replace("ة", "ه")
        .replace("ە", "ه")
        .replace("ؤ", "و")
        .replace("ک", "ك")
    )
    # Abstract explicit dates and standalone numbers so unseen values generalize cleanly
    s = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " datetoken ", s)
    s = re.sub(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", " datetoken ", s)
    s = re.sub(r"\b\d+(?:[.,]\d+)?\b", " numtoken ", s)
    s = re.sub(r"[^\w\s؀-ۿ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _collapse_repeats(word: str) -> str:
    """Collapse consecutive duplicate letters (e.g., 'miiiilk' -> 'milk', 'حليييب' -> 'حليب')."""
    if len(word) <= 2:
        return word
    return re.sub(r"(.)\1+", r"\1", word)


def _norm_text(text: str) -> str:
    """The normalize-for-NLU + collapse-repeats recipe used for query embeddings."""
    return " ".join(_collapse_repeats(t) for t in normalize_for_nlu(text).split())


def _content_words(text: str) -> list[str]:
    """Content words of the NLU-normalized text (stopwords/placeholders dropped)."""
    return [
        t for t in _norm_text(text).split()
        if t not in _STOPWORDS and t not in _PLACEHOLDERS and len(t) > 1
    ]


_ARABIC_PREFIXES = ("وال", "بال", "ال", "لل", "و")


def _light_stem(token: str) -> str:
    """Very light Arabic/French/English stemmer used only for overlap checks."""
    t = str(token or "").strip()
    if not t:
        return ""
    if _ARABIC_CHAR_RE.search(t):
        for prefix in _ARABIC_PREFIXES:
            if t.startswith(prefix) and len(t) > len(prefix) + 2:
                t = t[len(prefix):]
                break
        if len(t) > 4 and t.endswith("ات"):
            t = t[:-2]
        elif len(t) > 4 and t.endswith("ون"):
            t = t[:-2]
        elif len(t) > 4 and t.endswith("يه"):
            t = t[:-2]
        if t == "اعلاف":
            t = "علف"
        return t
    # French elided prefix like "dalimentation" -> "alimentation"
    if t.startswith("d") and len(t) >= 8 and t[1] in "aeiouy":
        t = t[1:]
    for suf in ("ieres", "iers", "iere", "ier", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            t = t[: -len(suf)]
            break
    return t


def _meaningful_tokens(text: str) -> list[str]:
    """Content tokens reduced to light stems, long enough to carry meaning."""
    out: list[str] = []
    for tok in normalize_for_nlu(text).split():
        if len(tok) < 3 or tok in _STOPWORDS or tok in _PLACEHOLDERS or tok.isdigit():
            continue
        stem = _light_stem(tok)
        if len(stem) >= 3:
            out.append(stem)
    return out


def _char_trigrams(text: str) -> set[str]:
    s = re.sub(r"\s+", "", normalize_for_nlu(text))
    if len(s) < 3:
        return set()
    return {s[i:i + 3] for i in range(len(s) - 2)}


def _has_lexical_overlap(query: str, candidate: str) -> bool:
    """True when query and candidate share meaningful tokens or character trigrams.

    This is deliberately conservative: it prevents the static embedding router
    from suggesting an unrelated veterinary/manual topic for a short query that
    only shares a generic word such as "المخطط" or "rappport".
    """
    q_norm = normalize_for_nlu(query)
    c_norm = normalize_for_nlu(candidate)
    if not q_norm or not c_norm:
        return False
    if q_norm == c_norm:
        return True
    q_toks = _meaningful_tokens(query)
    c_toks = _meaningful_tokens(candidate)
    if q_toks and c_toks:
        c_set = set(c_toks)
        for qt in q_toks:
            if qt in c_set:
                return True
            qt_ar = bool(_ARABIC_CHAR_RE.search(qt))
            for ct in c_toks:
                ct_ar = bool(_ARABIC_CHAR_RE.search(ct))
                if qt_ar != ct_ar:
                    continue
                if min(len(qt), len(ct)) >= 4 and (qt.startswith(ct) or ct.startswith(qt)):
                    return True
                if len(qt) >= 4 and len(ct) >= 4 and difflib.SequenceMatcher(None, qt, ct).ratio() >= 0.78:
                    return True
    q_tri = _char_trigrams(query)
    c_tri = _char_trigrams(candidate)
    if q_tri and c_tri:
        union = q_tri | c_tri
        if union and len(q_tri & c_tri) / len(union) >= 0.34:
            return True
    return False


def detect_message_language(text: str, default_lang: str = "fr") -> str:
    """Infer user message language (ar / en / fr), falling back to default_lang."""
    if _ARABIC_CHAR_RE.search(text or ""):
        return "ar"
    norm = normalize_for_nlu(text)
    words = set(norm.split())
    en_hits = len(words & _EN_MARKERS)
    fr_hits = len(words & _FR_MARKERS)
    if en_hits > fr_hits:
        return "en"
    if fr_hits > en_hits:
        return "fr"
    return default_lang if default_lang in ("en", "fr", "ar") else "fr"


@dataclass
class _QuestionEntry:
    intent: str
    group: str
    raw: str
    norm: str
    lang: str
    source: str = "knowledge"
    emb: Any = None  # lazily computed query-space embedding (numpy array)
    pure_norm: str = ""
    pure_toks: tuple[str, ...] = ()


_ASCII_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")


def _clean_for_encoder(text: str) -> str:
    """Clean text while keeping French accents and unifying Arabic/digits for static embeddings."""
    s = str(text or "").strip().lower().translate(_ARABIC_DIGIT_TRANS)
    s = _ARABIC_DIACRITICS_RE.sub("", s)
    s = (
        s.replace("أ", "ا")
        .replace("إ", "ا")
        .replace("آ", "ا")
        .replace("ٱ", "ا")
        .replace("ى", "ي")
        .replace("ی", "ي")
        .replace("ئ", "ي")
        .replace("ة", "ه")
        .replace("ە", "ه")
        .replace("ؤ", "و")
        .replace("ک", "ك")
    )
    s = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " datetoken ", s)
    s = re.sub(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", " datetoken ", s)
    s = re.sub(r"\b\d+(?:[.,]\d+)?\b", " numtoken ", s)
    return re.sub(r"\s+", " ", s).strip()


_EXTRA_PURE_SYNONYMS: dict[str, str] = {
    "software": "app",
    "application": "app",
    "program": "app",
    "programme": "app",
    "logiciel": "app",
    "البرنامج": "التطبيق",
    "تطبيق": "التطبيق",
    "creator": "developer",
    "maker": "developer",
    "built": "developer",
    "wrote": "developer",
    "montre": "affiche",
    "montrer": "affiche",
    "consulter": "affiche",
    "ملخص": "summary",
    "معدل": "متوسط",
    "moyen": "moyenne",
    "stck": "stock",
    "dalimentation": "alimentation",
    "aliments": "alimentation",
    "aliment": "alimentation",
    "laitiere": "lait",
    "laitier": "lait",
    "prod": "production",
    "اعلاف": "علف",
    "علفيه": "علف",
    "علف": "علف",
    # Health, symptom, vet & species normalization (EN / FR / AR / Darija)
    "سخانه": "حمي",
    "سخونه": "حمي",
    "السخانه": "حمي",
    "السخونه": "حمي",
    "حراره": "حمي",
    "ياكلش": "شهيه",
    "ماياكلش": "شهيه",
    "مياكلش": "شهيه",
    "تخمه": "انتفاخ",
    "كحه": "سعال",
    "الكحه": "سعال",
    "تكح": "سعال",
    "يكح": "سعال",
    "يعرج": "عرج",
    "تعرج": "عرج",
    "تعبان": "ضعف",
    "تعبانه": "ضعف",
    "خمول": "ضعف",
    "هزال": "ضعف",
    "ورم": "انتفاخ",
    "تورم": "انتفاخ",
    "ضرع": "التهاب الضرع",
    "طفو": "يطفو",
    "تطفو": "يطفو",
    "الزعانف": "زعانف",
    "داندو": "رومي",
    "الداندو": "رومي",
    "نعجه": "غنم",
    "خروف": "غنم",
    "خرفان": "غنم",
    "ناقه": "جمل",
    "ابل": "جمل",
    "حوت": "سمك",
    "دواء": "علاج",
    "ادويه": "علاج",
    "تحصين": "لقاح",
    "تطعيم": "لقاح",
    "بيطري": "طبيب بيطري",
    "enflure": "gonflement",
    "meteorisation": "ballonnement",
    "dyspnee": "respiratoire",
    "boite": "boiterie",
    "boitent": "boiterie",
    "tousse": "toux",
    "toussent": "toux",
    "brebis": "mouton",
    "agneau": "mouton",
    "poule": "poulet",
    "poules": "poulet",
    "volaille": "poulet",
    "chamelle": "chameau",
    "dromadaire": "chameau",
    "dindon": "dinde",
    "ewe": "sheep",
    "lamb": "sheep",
    "hen": "chicken",
    "poultry": "chicken",
    "limping": "lameness",
    "coughing": "cough",
    "checkup": "analysis",
    "veterinarian": "vet",
}


_AR_KNOWN_THREE_LETTER_ROOTS = {
    "بقر", "حلب", "علف", "وزن", "نمو", "ربح", "شهر", "يوم", "سعر", "مرض", "حمل", "جاف",
    "غنم", "سمك", "حوت", "طير", "جمل", "تيس", "بطن", "جلد", "ريش", "حمي", "عرج", "سعل",
    "جرح", "ورم", "قمل", "بيض", "حوض", "عزل", "علاج", "لقح", "دوا",
}


def _strip_ar_light(tok: str) -> str:
    if len(tok) <= 3 or not _ARABIC_CHAR_RE.search(tok):
        return tok
    for pref in ("وال", "بال", "كال", "فال", "ال"):
        if tok.startswith(pref) and len(tok) - len(pref) >= 3:
            t = tok[len(pref):]
            if len(t) > 4 and t.endswith("يه"):
                t = t[:-2]
            return "علف" if t == "اعلاف" else t
    for pref in ("ل", "ب", "و"):
        if tok.startswith(pref) and len(tok) - 1 >= 3:
            cand = tok[1:]
            if cand.startswith("ال") and len(cand) - 2 >= 3:
                t = cand[2:]
                if len(t) > 4 and t.endswith("يه"):
                    t = t[:-2]
                return "علف" if t == "اعلاف" else t
            if cand in _AR_KNOWN_THREE_LETTER_ROOTS or len(cand) >= 4:
                return "علف" if cand == "اعلاف" else cand
    if len(tok) > 4 and tok.endswith("يه"):
        return tok[:-2]
    return "علف" if tok == "اعلاف" else tok


def _pure_content_tokens(text: str, synonyms: dict[str, str] | None = None) -> list[str]:
    norm = _norm_text(text)
    if not norm:
        return []
    syn = synonyms or {}
    out: list[str] = []
    for raw_t in norm.split():
        if raw_t in _STOPWORDS or raw_t in _PLACEHOLDERS or len(raw_t) <= 1:
            continue
        if re.fullmatch(r"g\d+", raw_t):
            continue
        t = _strip_ar_light(raw_t)
        if t in _STOPWORDS or len(t) <= 1:
            continue
        mapped = syn.get(raw_t) or syn.get(t) or _EXTRA_PURE_SYNONYMS.get(raw_t) or _EXTRA_PURE_SYNONYMS.get(t) or t
        for part in str(mapped).split():
            p = _strip_ar_light(_collapse_repeats(part))
            if p and p not in _STOPWORDS and p not in _PLACEHOLDERS and len(p) > 1 and not re.fullmatch(r"g\d+", p):
                if len(p) > 4 and p.endswith("s") and p.isascii():
                    p = p[:-1]
                out.append(p)
    return out


def _token_sim(a: str, b: str) -> float:
    if a == b:
        return 1.0
    if len(a) < 3 or len(b) < 3:
        return 0.0
    # Avoid cross-script comparisons when only one has Arabic letters
    a_ar = bool(_ARABIC_CHAR_RE.search(a))
    b_ar = bool(_ARABIC_CHAR_RE.search(b))
    if a_ar != b_ar:
        return 0.0
    ratio = difflib.SequenceMatcher(None, a, b).ratio()
    return ratio if ratio >= 0.72 else 0.0


def _score_pure_python_entry(
    q_norm: str,
    q_toks: list[str],
    e_norm: str,
    e_toks: list[str],
) -> float:
    if not q_norm or not e_norm:
        return 0.0
    if q_norm == e_norm:
        return 1.0
    if not q_toks or not e_toks:
        return 0.0

    # Symmetric soft content-token F1
    q_best: list[float] = []
    exact_hits = 0
    for qt in q_toks:
        best = max((_token_sim(qt, et) for et in e_toks), default=0.0)
        q_best.append(best)
        if best >= 0.99:
            exact_hits += 1
    e_best: list[float] = [
        max((_token_sim(et, qt) for qt in q_toks), default=0.0)
        for et in e_toks
    ]

    matched_q = sum(1 for x in q_best if x > 0.0)
    if matched_q == 0:
        return 0.0

    prec = sum(q_best) / len(q_toks)
    rec = sum(e_best) / len(e_toks)
    if prec + rec <= 0.0:
        return 0.0
    f1 = (2.0 * prec * rec) / (prec + rec)

    # Guard against accidental 1-word partial collisions on multi-word OOD prompts
    # (e.g. "عاصمة الجزائر" colliding with a 7-word advisory question mentioning "الجزائر").
    if len(q_toks) >= 2 and matched_q == 1 and len(e_toks) >= 4:
        return min(0.18, f1 * 0.65)
    if len(q_toks) >= 3 and prec < 0.45:
        return min(0.22, f1 * 0.70)

    # Exact content-token cover bonus when all non-placeholder tokens align cleanly
    if prec >= 0.99 and rec >= 0.99:
        return 0.98
    if len(q_toks) == 1:
        return min(0.57, max(0.32, f1))
    return min(0.95, f1)
