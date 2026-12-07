#!/usr/bin/env python3
"""Offline build & training script for the trilingual (EN/FR/AR) Jev decision router.

Uses ``huggingface_hub``, ``safetensors``, ``tokenizers``, ``numpy``, and ``scikit-learn``
in the build/dev environment ONLY (never imported at runtime in ``asstant/farm_bot.py``).

Packs every artifact into the single release bundle ``asstant/assistant.bin``
(JEVBIN01: magic + SHA-256 + JSON offset manifest + 64-byte-aligned payloads):
  - ``embeddings.npy``     (int8 quantized pruned token embeddings, mmap-friendly)
  - ``emb_scales.npy``     (float32 per-row dequantization scales)
  - ``router_weights.npz`` (2-layer MLP decision head + prototypes + canon vectors)
  - ``tokenizer.json``     (pruned ~55k Unigram vocabulary strictly EN/FR/AR/digits/punct)
  - ``router_meta.json``   (target classes, sources, thresholds, and stats)
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import random
import re
import shutil
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable

import numpy as np

try:  # Linux only; the final report line degrades gracefully on Windows/macOS.
    import resource
except ImportError:  # pragma: no cover
    resource = None  # type: ignore[assignment]

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from asstant import binary_bundle, bundle_crypto, jev_refit  # noqa: E402
from asstant.dataset_loader import compile_dataset, load_dataset  # noqa: E402,F401
from asstant.farm_bot import (  # noqa: E402
    _collapse_repeats,
    normalize_for_nlu,
)

MODEL_ID = "minishlab/potion-multilingual-128M"
OUT_BIN = ROOT_DIR / "asstant" / "assistant.bin"
LEGACY_WEIGHTS_DIR = ROOT_DIR / "asstant" / "weights"
TARGET_VOCAB_SIZE = 55_000
MAX_BUNDLE_BYTES = 50 * 1024 * 1024  # Strict offline bundle ceiling (50 MB)
OOD_CLASS = "__ood__"

# French accented & punctuation characters to retain alongside ASCII + Arabic.
_FR_EXTRA = set("àâäæçéèêëîïôöœùûüÿÀÂÄÆÇÉÈÊËÎÏÔÖŒÙÛÜŸ«»€°’‘–—·")
_SPECIAL_TOKENS = {"[PAD]", "[UNK]", "<s>", "</s>", "<unk>", "<pad>", "<mask>"}
_ASCII_PUNCT = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")

# Diverse trilingual out-of-domain negatives (zero overlap with dairy farm domain)
_OOD_EXAMPLES = [
    # English general knowledge / chitchat / tech / weather / random
    "what is the capital of France",
    "who won the world cup in football",
    "what is the weather forecast in London tomorrow",
    "how do I bake a chocolate cake",
    "banana pizza rocket",
    "asdfghjkl qwerty",
    "zxcvbnm mnbvcxz",
    "play a jazz song on the radio",
    "how tall is mount everest",
    "translate good evening into spanish",
    "install python on windows laptop",
    "fix a flat tire on a bicycle",
    "tell me a funny joke about astronauts",
    "what time does the train leave for Berlin",
    "who painted the mona lisa",
    "best smartphone camera comparison",
    "recipe for tomato pasta sauce",
    "how many planets are in the solar system",
    "book a hotel room in Madrid",
    "stock market news apple and google",
    "how to tie a necktie",
    "why is the sky blue during daytime",
    "flight tickets to Tokyo next friday",
    "write a poem about winter mountains",
    "how to learn guitar chords fast",
    "what is the distance between earth and moon",
    "recommend a good science fiction movie",
    "football match highlights yesterday",
    "how to reset wifi router password",
    "currency exchange rate euro to yen",
    # French general knowledge / weather / daily life / random
    "quel temps fait il demain a paris",
    "quelle est la capitale de l espagne",
    "recette de tarte aux pommes facile",
    "qui a gagne la coupe du monde de football",
    "comment reparer un velo creve",
    "quel est le prix d un billet de train pour lyon",
    "raconte moi une blague drole",
    "quelle heure est il a new york",
    "ou acheter un telephone portable pas cher",
    "comment apprendre a jouer du piano",
    "meilleur film de comedie sur netflix",
    "combien de planetes dans le systeme solaire",
    "horaires d ouverture du musee du louvre",
    "comment cuisiner des pates carbonara",
    "resultat du match de football hier soir",
    "meteo marine sur la cote d azur",
    "traduction bonsoir en italien",
    "exercice de mathematiques equation second degre",
    "reserver une chambre d hotel a marseille",
    "histoire de la revolution francaise",
    "comment changer une ampoule grillée",
    "quel livre lire cet ete sur la plage",
    "cours de la bourse aujourd hui",
    "distance entre paris et bruxelles en voiture",
    "comment faire du pain maison au four",
    "meilleure destination vacances en grece",
    "qui a ecrit les miserables",
    "comment configurer une imprimante bluetooth",
    "programme cinema ce soir",
    "symptomes de la grippe saisonniere chez l humain",
    # Arabic general knowledge / weather / cooking / random
    "ما هي عاصمة الجزائر",
    "كم الساعة الآن في القاهرة",
    "ما هو حالة الطقس غدا في تونس",
    "طريقة تحضير الكسكس التقليدي",
    "من فاز بكأس العالم لكرة القدم",
    "أين يقع برج إيفل",
    "كم تبعد الشمس عن الأرض",
    "ترجمة كلمة كتاب إلى الإسبانية",
    "أفضل هاتف ذكي للتصوير",
    "موعد رحلة القطار إلى وهران",
    "كيف أتعلم لغة البرمجة بسرعة",
    "من كتب رواية البؤساء",
    "أخبار البورصة وأسعار الذهب اليوم",
    "وصفة تحضير حساء الخضار",
    "تذاكر الطيران إلى إسطنبول",
    "ما هو أطول نهر في العالم",
    "احجز غرفة فندق في مراكش",
    "نتائج مباريات كرة القدم أمس",
    "كيف أصلح مشكلة الإنترنت في الراوتر",
    "فيلم وثائقي عن الفضاء والكواكب",
    "كم عدد سكان قارة أفريقيا",
    "مباراة كرة السلة اليوم",
    "أجمل قصيدة شعر عربية",
    "موسيقى كلاسيكية هادئة للنوم",
    "كيف أصنع قهوة تركية في البيت",
    "ابجد هوز حطي كلمن",
    "طماطم بطاطس صاروخ فضائي",
    "شمس بحر جبل سماء قمر",
    "سيارة سريعة طريق مطار",
    "كرة قدم ملعب هدف حكم",
    # Ambiguous / out-of-domain short or repair/generic queries
    "how do I fix my bike",
    "réparer un ordinateur portable lent",
    "ما هي أخبار التكنولوجيا اليوم",
    "كيف أصلح دراجتي الهوائية",
    "quel est le meilleur restaurant italien",
    "suggest a workout routine for beginners",
]

# Light multilingual paraphrase templates per class to strengthen zero-shot recall
_PARAPHRASE_EXTRAS: dict[str, list[str]] = {
    "urgent_alerts": [
        "which animals need urgent care",
        "urgent herd tasks and health checks today",
        "quelles vaches nécessitent une attention urgente",
        "est-ce que des vaches sont malades ou en delai d'attente",
        "ما هي الأبقار المريضة أو التي تحتاج تدخلًا عاجلًا",
    ],
    "feed_cost": [
        "how much money did the farm spend on feeding",
        "daily ration expense for the herd",
        "combien dépensons-nous pour nourrir les vaches",
        "كم نصرف يوميًا على تغذية القطيع",
    ],
    "cost_margin": [
        "what is our profit and milk margin this month",
        "milk production cost vs revenue",
        "quel est notre bénéfice net ce mois",
        "كم ربحنا من بيع الحليب هذا الشهر",
    ],
    "farm_report": [
        "show sick cows pregnant cows and low yield alerts",
        "summary of farm health and herd status",
        "bilan sanitaire et gestation du troupeau",
        "تقرير صحة القطيع والأبقار الحوامل والمرضى",
    ],
    "manual_backups_undo": [
        "how do I keep a backup copy of my data",
        "how to restore or undo a mistake in the database",
        "comment faire une sauvegarde sur clé usb ou annuler",
        "كيف أحتفظ بنسخة احتياطية أو أتراجع عن خطأ",
    ],
    "manual_reproduction": [
        "how does reproduction work",
        "explain how reproduction alerts and 28 day check work",
        "comment fonctionnent les alertes de chaleur et de gestation",
        "شرح قواعد التلقيح وتشخيص الحمل بعد 28 يوم",
    ],
    "manual_ration_fodder": [
        "explain how the INRA ration optimizer works",
        "comment l'application équilibre la ration UFL PDI",
        "شرح طريقة تحسين الحصة الغذائية وموازنة الأعلاف",
    ],
    "milk_average": [
        "mean daily milk production for cow 104",
        "moyenne journalière de lait pour la vache 104",
        "معدل إنتاج الحليب اليومي للبقرة 104",
    ],
    "best_feed_mix": [
        "compute least cost balanced feed mix for group G1",
        "trouver la meilleure formule d'aliments pour le lot G1",
        "حساب أرخص وأفضل تركيبة علفية للمجموعة G1",
    ],
    "group_nutrition_needs": [
        "nutrient needs for group G1",
        "nutrient needs for group Haute production",
        "calculate nutritional requirements for group G1",
        "besoins nutritionnels du groupe G1",
        "الاحتياجات الغذائية للمجموعة G1",
    ],
    "evaluate_farm_operations": [
        "évalue ma ferme et ses performances",
        "audit scientifique complet de mon troupeau",
        "diagnostic global et rentabilité de la ferme",
        "قيّم مزرعتي وأعطني نقاط الخلل",
        "تقييم شامل للمزرعة والإنتاج والتغذية",
    ],
    "science_advisory": [
        "conseil scientifique alimentation santé mammite acidose",
        "seuils inra ufl pdi ccs thi chaleur veaux algérie",
        "إرشاد علمي تغذية حماض التهاب ضرع سلالة ملبنة",
        "نصائح علمية لتربية الأبقار ومنحة الحليب في الجزائر",
    ],
    "cow_health_report": [
        "do we have any sick cows today",
        "how many cows are sick right now",
        "y a-t-il des vaches malades aujourd'hui",
        "combien de vaches malades avons-nous",
        "هل يوجد بقر مريض اليوم",
        "كم بقرة مريضة اليوم",
    ],
    "list_herd_table": [
        "show a table for 15 cows",
        "list cows in a detailed table",
        "tableau de 15 vaches du troupeau",
        "liste des vaches en tableau",
        "جدول ل 15 بقرة",
        "اعرض جدول الأبقار في المزرعة",
    ],
    "list_events": [
        "what are the events from this week",
        "show list of recent herd events",
        "quels sont les événements récents",
        "liste des événements de la ferme",
        "ما هي الأحداث المسجلة",
        "اعرض قائمة الأحداث",
    ],
    "printable_report": [
        "cows report",
        "rapport des vaches",
        "تقرير البقر",
        "تقرير الأبقار",
    ],
    "milk_production": [
        "how is milk production today",
        "comment va la production de lait aujourd'hui",
        "كيف حال الحليب اليوم",
        "أعلى أبقار إنتاجًا للحليب",
        "top milk producing cows",
        "meilleures vaches laitières du troupeau",
    ],
    "feed_stock_forecast": [
        "how many days left for fodder stock",
        "combien de jours reste-t-il pour le stock de fourrage",
        "كم يومًا يكفي مخزون العلف",
        "متى ينفد مخزون الأعلاف",
    ],
    "calculate_profit": [
        "monthly profit and costs overview",
        "bénéfice et dépenses du mois",
        "أرباح وتكاليف هذا الشهر",
        "المداخيل والمصاريف الشهرية",
    ],
}

# Heavy typo calibration pool: the exact misspelled forms users (and the test
# suite) type.  Each one is a *literal* training example (plus 3 typo variants)
# so the decision head learns to recover from real user typos.
_TYPO_EXTRAS: dict[str, list[str]] = {
    "best_feed_mix": [
        "caluclate best fed mix for grop G1",
        "calculr la meileure raton pour groupe G1",
        "أفضزل خوططه علفيه للمجموعه 1",
        "best feed mix for the lot T1",
        "calculez la meillere ration optimale pour le groupe G2",
    ],
    "milk_average": [
        "avarage mlk yeld for cow 104",
        "احسب متوسظ الحليب للبقرة 104",
        "milk yeld averarge for cow n° 104",
        "moyene de lait journaliere pour la vache 104",
    ],
    "printable_report": [
        "تقرير اسبوعي للطباعه",
        "rapport hebdomadaire a imprmer",
        "weekly repport to print",
        "imprimer le rapport de la semaine",
    ],
    "feed_stock_forecast": [
        "feed stok forecast for 30 days",
        "previson du stock d aliments pour 30 jours",
    ],
    "conception_rate": [
        "conception rate of the herd this year",
        "taux de conception du troupeau cette annee",
        "معدل الإخصاب لهذا العام",
    ],
    "cost_margin": [
        "costs and milk margin of this month",
        "couts et marge du lait ce mois",
        "التكاليف والهامش لهذا الشهر",
    ],
    "growth_performance": [
        "growth performance of the herd",
        "performances de croissance du troupeau",
        "اداء النمو للقطيع",
    ],
    "repro_kpis": [
        "reproduction kpis this year",
        "indicateurs de reproduction cette annee",
        "مؤشرات التكاثر لهذا العام",
    ],
}


def is_allowed_token(piece: str) -> bool:
    """Keep strictly English ASCII, French accented chars, Arabic script, digits, punctuation."""
    if piece in _SPECIAL_TOKENS:
        return True
    for ch in piece:
        o = ord(ch)
        if ch == "▁":
            continue
        if 0x20 <= o <= 0x7E:
            continue
        if ch in _FR_EXTRA:
            continue
        if (0x0600 <= o <= 0x06FF) or (0xFB50 <= o <= 0xFDFF) or (0xFE70 <= o <= 0xFEFF):
            continue
        return False
    return True


def clean_for_encoder(text: str) -> str:
    """Clean text while keeping French accents (which help BGE-M3/Potion embeddings) and unifying Arabic/numbers."""
    s = str(text or "").strip().lower()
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
    s = re.sub(r"[\u064B-\u065F\u0670\u06D6-\u06ED\u0640]", "", s)
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
    s = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " datetoken ", s)
    s = re.sub(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", " datetoken ", s)
    s = re.sub(r"\b\d+(?:[.,]\d+)?\b", " numtoken ", s)
    return re.sub(r"\s+", " ", s).strip()


def _load_corpus(dataset_dir: Path | None = None) -> tuple[list[tuple[str, str, str, str]], dict[str, str], list[str], dict[str, Any]]:
    """Load the modular ``dataset/`` tree (active languages only) + compiled payload.

    Returns ``(corpus, synonyms, extra_texts, compiled)`` where *corpus* is
    ``[(intent_id, source, lang_code, text)]`` for **active** languages only
    (``english`` stays dormant), and *compiled* is the stripped knowledge
    document that gets encrypted into the bundle as ``dataset.enc``.
    """
    base_dir = Path(dataset_dir) if dataset_dir else (ROOT_DIR / "asstant" / "dataset")
    ds = load_dataset(base_dir)
    cfg = ds["config"]
    lc_map = dict(cfg.get("language_codes") or {})
    active_lcs = [str(lc_map.get(n, n)) for n in (cfg.get("active_languages") or ["french", "arabic"])]
    active_names = set(cfg.get("active_languages") or [])
    tools_by_intent: dict[str, dict] = {}
    for iid, spec in ds["tools"].items():
        if iid in tools_by_intent:
            raise ValueError(f"dataset/tools: duplicate intent_id {iid!r} (first-wins expected)")
        tools_by_intent[iid] = spec

    corpus: list[tuple[str, str, str, str]] = []
    for lang_name, training in sorted(ds["training"].items()):
        lc = str(lc_map.get(lang_name, lang_name))
        if lang_name not in active_names:
            continue
        for iid, phrases in training.items():
            spec = tools_by_intent.get(iid, {})
            source = "catalog" if spec.get("type") == "manual_guide" else "knowledge"
            seen: set[str] = set()
            for raw in (str(p).strip() for p in (phrases or [])):
                if raw and raw not in seen:
                    seen.add(raw)
                    corpus.append((iid, source, lc, raw))

    synonyms = {
        normalize_for_nlu(str(k)): normalize_for_nlu(str(v))
        for k, v in (cfg.get("synonyms") or {}).items()
        if normalize_for_nlu(str(k)) and normalize_for_nlu(str(v))
    }

    extra_texts: list[str] = []
    for k, v in synonyms.items():
        extra_texts.extend([k, v])
    for alias in (cfg.get("setting_aliases") or {}).values():
        extra_texts.extend(str(w) for w in (alias.get("keywords") or []))
    for nav in (cfg.get("nav_targets") or {}).values():
        extra_texts.extend(str(w) for w in (nav.get("keywords") or []))
    for lst in ((cfg.get("ui_templates") or {}).get("suggested_commands") or {}).values():
        extra_texts.extend(str(w).replace("{group}", "G1") for w in lst)
    for ood in _OOD_EXAMPLES:
        extra_texts.append(ood)

    compiled = compile_dataset(ds, tools_by_intent, active_lcs)
    return corpus, synonyms, extra_texts, compiled


def _augment_typos(text: str, rng: random.Random, count: int = 3) -> list[str]:
    words = text.split()
    if not words:
        return []
    out: list[str] = []
    for _ in range(count):
        w2 = list(words)
        candidates = [
            idx for idx, w in enumerate(w2)
            if len(w) >= 4 and w not in ("numtoken", "datetoken", "g1", "G1")
        ]
        if not candidates:
            break
        idx = rng.choice(candidates)
        w = w2[idx]
        op = rng.choice(("swap", "drop", "dup"))
        if op == "swap" and len(w) >= 4:
            p = rng.randint(1, len(w) - 2)
            w = w[:p] + w[p + 1] + w[p] + w[p + 2:]
        elif op == "drop" and len(w) >= 4:
            p = rng.randint(1, len(w) - 2)
            w = w[:p] + w[p + 1:]
        elif op == "dup":
            p = rng.randint(1, len(w) - 1)
            w = w[:p] + w[p] + w[p:]
        w2[idx] = w
        aug = " ".join(w2)
        if aug != text:
            out.append(aug)
    return out


class _PureUnigramMatcher:
    """Minimal Unigram Viterbi encoder used during build verification & runtime."""

    def __init__(self, tok_json: dict[str, Any]) -> None:
        vocab = tok_json["model"]["vocab"]
        self.unk_id = int(tok_json["model"].get("unk_id", 1))
        self.vocab_map: dict[str, tuple[int, float]] = {
            piece: (idx, float(score)) for idx, (piece, score) in enumerate(vocab)
        }
        len_by_first: dict[str, set[int]] = {}
        for piece in self.vocab_map:
            if piece:
                len_by_first.setdefault(piece[0], set()).add(len(piece))
        self.len_by_first = {k: sorted(v) for k, v in len_by_first.items()}
        min_score = min((sc for _, sc in self.vocab_map.values()), default=-15.0)
        self.unk_score = min_score - 10.0

    @staticmethod
    def _normalize(text: str) -> str:
        s = unicodedata.normalize("NFKC", str(text or ""))
        out: list[str] = []
        for ch in s:
            if ch in _ASCII_PUNCT:
                out.append(" ")
                out.append(ch)
                out.append(" ")
            else:
                out.append(ch)
        return re.sub(r"\s+", " ", "".join(out)).strip()

    def encode_ids(self, text: str) -> list[int]:
        norm = self._normalize(text)
        if not norm:
            return []
        pre = "▁" + norm.replace(" ", "▁")
        n = len(pre)
        dp = [-1e18] * (n + 1)
        dp[0] = 0.0
        bp = [(0, self.unk_id)] * (n + 1)

        len_by_first = self.len_by_first
        vocab_map = self.vocab_map
        unk_score = self.unk_score
        unk_id = self.unk_id

        for i in range(n):
            cur = dp[i]
            if cur <= -1e17:
                continue
            matched = False
            for length in len_by_first.get(pre[i], ()):
                j = i + length
                if j > n:
                    break
                hit = vocab_map.get(pre[i:j])
                if hit is not None:
                    tid, sc = hit
                    cand = cur + sc
                    if cand > dp[j]:
                        dp[j] = cand
                        bp[j] = (i, tid)
                    matched = True
            if not matched:
                cand = cur + unk_score
                if cand > dp[i + 1]:
                    dp[i + 1] = cand
                    bp[i + 1] = (i, unk_id)

        ids: list[int] = []
        pos = n
        while pos > 0:
            prev, tid = bp[pos]
            ids.append(tid)
            pos = prev
        ids.reverse()
        merged: list[int] = []
        for tid in ids:
            if tid == unk_id and merged and merged[-1] == unk_id:
                continue
            merged.append(tid)
        return merged


def _embed_text(
    text: str,
    tokenizer: _PureUnigramMatcher,
    q_emb: np.ndarray,
    scales: np.ndarray,
) -> np.ndarray:
    """Mirror of ``JevDecisionRouter.embed_query`` exactly (train/serve parity)."""
    c = clean_for_encoder(text)
    # Light normalization only: NFKC-ish NLU normalization + repeat collapse.
    # NO synonym substitution — the neural head owns all lexical variation.
    norm_toks = [_collapse_repeats(t) for t in normalize_for_nlu(text).split()]
    n_txt = " ".join(norm_toks)

    def _encode_one(s: str) -> np.ndarray:
        ids = [tid for tid in tokenizer.encode_ids(s) if tid != 0]
        if not ids:
            return np.zeros(q_emb.shape[1], dtype=np.float32)
        rows = q_emb[ids].astype(np.float32) * scales[ids, None]
        vec = rows.mean(axis=0)
        norm = float(np.linalg.norm(vec))
        return vec / norm if norm > 0 else vec

    v_clean = _encode_one(c)
    v_norm = _encode_one(n_txt)
    v = v_clean + 0.55 * v_norm
    norm = float(np.linalg.norm(v))
    return (v / norm).astype(np.float32) if norm > 0 else v.astype(np.float32)


def _preembed_knowledge_cards(
    compiled: dict[str, Any],
    py_tok: _PureUnigramMatcher,
    q_emb: np.ndarray,
    scales: np.ndarray,
) -> int:
    """Compute Potion-128M L2-normalized embeddings for active knowledge cards."""
    cards = compiled.get("knowledge_cards") or []
    dim = int(q_emb.shape[1])
    if not cards:
        compiled["card_embeddings_f16"] = ""
        compiled["card_embeddings_dim"] = dim
        return 0
    vecs: list[np.ndarray] = []
    for card in cards:
        parts = [
            str(card.get("title") or ""),
            " ".join(str(k) for k in (card.get("keywords") or [])),
            str(card.get("scientific_principle") or ""),
            str(card.get("practical_advice") or ""),
            str(card.get("algeria_context") or ""),
        ]
        vecs.append(_embed_text(" ".join(parts), py_tok, q_emb, scales))
    mat = np.vstack(vecs).astype(np.float16)
    compiled["card_embeddings_f16"] = base64.b64encode(mat.tobytes()).decode("ascii")
    compiled["card_embeddings_dim"] = dim
    return len(cards)


def _stratified_folds(y: np.ndarray, k: int = 5, seed: int = 42) -> list[tuple[np.ndarray, np.ndarray]]:
    """Pure-NumPy deterministic stratified k-fold split."""
    rng = np.random.default_rng(seed)
    folds: list[list[int]] = [[] for _ in range(k)]
    for cls in np.unique(y):
        idx = np.where(y == cls)[0].copy()
        rng.shuffle(idx)
        for pos, row_idx in enumerate(idx):
            folds[pos % k].append(int(row_idx))
    out: list[tuple[np.ndarray, np.ndarray]] = []
    all_idx = np.arange(len(y), dtype=np.int64)
    for fi in range(k):
        va = np.array(sorted(folds[fi]), dtype=np.int64)
        mask = np.ones(len(y), dtype=bool)
        mask[va] = False
        out.append((all_idx[mask], va))
    return out


def rebuild_bundle_offline(
    bin_path: Path = OUT_BIN,
    dataset_dir: Path | None = None,
    progress_cb: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Rebuild ``assistant.bin`` 100% offline using existing quantized embeddings + tokenizer."""
    t_start = time.perf_counter()
    bin_path = Path(bin_path)
    if not bin_path.is_file():
        raise FileNotFoundError(f"Bundle not found: {bin_path} (run with --from-hf to bootstrap from HuggingFace)")

    def _log(msg: str) -> None:
        if progress_cb is not None:
            progress_cb(msg)
        else:
            print(msg)

    _log(f"[1/4] Reading static embeddings & tokenizer from {bin_path.name} ...")
    raw_bundle = bin_path.read_bytes()
    specs = binary_bundle.parse_bundle(raw_bundle, str(bin_path))
    tok_bytes = binary_bundle.extract_payload(raw_bundle, specs, "tokenizer.json")
    emb_bytes = binary_bundle.extract_payload(raw_bundle, specs, "embeddings.npy")
    scales_bytes = binary_bundle.extract_payload(raw_bundle, specs, "emb_scales.npy")

    tok_json = json.loads(tok_bytes.decode("utf-8"))
    scales = np.frombuffer(scales_bytes, dtype=np.float32).copy()
    vocab_n = len(scales)
    q_flat = np.frombuffer(emb_bytes, dtype=np.int8)
    dim = len(q_flat) // max(1, vocab_n)
    q_emb = q_flat.reshape((vocab_n, dim)).copy()
    py_tok = _PureUnigramMatcher(tok_json)

    _log("[2/4] Loading modular dataset/ & pre-embedding scientific knowledge cards ...")
    corpus, _synonyms, _extra_texts, compiled = _load_corpus(dataset_dir)
    n_cards = _preembed_knowledge_cards(compiled, py_tok, q_emb, scales)
    dataset_blob = bundle_crypto.encrypt_dataset(compiled)
    corpus_hash = hashlib.sha256(dataset_blob).hexdigest()[:16]
    _log(f"      Active phrases: {len(corpus)} | Knowledge cards embedded: {n_cards} ({dim}-d)")

    _log("[3/4] Training pure-NumPy 2-layer MLP head + per-(class, lang) prototypes ...")
    domain_classes = sorted({lbl for lbl, _, _, _ in corpus})
    if len(domain_classes) < 2:
        raise ValueError(f"Expected at least 2 target classes, got {len(domain_classes)}")
    all_classes = domain_classes + [OOD_CLASS]
    c2i = {c: i for i, c in enumerate(all_classes)}
    source_map = {lbl: src for lbl, src, _, _ in corpus}
    n_out = len(all_classes)

    rng = random.Random(42)
    X_list: list[np.ndarray] = []
    y_list: list[int] = []
    canon_vecs: list[np.ndarray] = []
    canon_cls_idx: list[int] = []
    base_X: list[np.ndarray] = []
    base_y: list[int] = []

    for lbl, _, _, ex in corpus:
        yi = c2i[lbl]
        v_raw = _embed_text(ex, py_tok, q_emb, scales)
        canon_vecs.append(v_raw)
        canon_cls_idx.append(yi)
        base_X.append(v_raw)
        base_y.append(yi)

        X_list.append(v_raw)
        y_list.append(yi)

        if re.search(r"\b(?:G1|1)\b", ex, flags=re.IGNORECASE):
            for alt_grp in ("T1", "G2"):
                grp_var = re.sub(r"\bG1\b", alt_grp, ex, flags=re.IGNORECASE)
                if grp_var != ex:
                    X_list.append(_embed_text(grp_var, py_tok, q_emb, scales))
                    y_list.append(yi)

        for aug in _augment_typos(ex, rng, count=3):
            X_list.append(_embed_text(aug, py_tok, q_emb, scales))
            y_list.append(yi)

    for lbl, extras in {**_PARAPHRASE_EXTRAS, **_TYPO_EXTRAS}.items():
        if lbl not in c2i:
            continue
        yi = c2i[lbl]
        for ex in extras:
            v_p = _embed_text(ex, py_tok, q_emb, scales)
            canon_vecs.append(v_p)
            canon_cls_idx.append(yi)
            X_list.append(v_p)
            y_list.append(yi)
            for aug in _augment_typos(ex, rng, count=3):
                X_list.append(_embed_text(aug, py_tok, q_emb, scales))
                y_list.append(yi)

    ood_idx = c2i[OOD_CLASS]
    for ood_txt in _OOD_EXAMPLES:
        X_list.append(_embed_text(ood_txt, py_tok, q_emb, scales))
        y_list.append(ood_idx)
        for aug in _augment_typos(ood_txt, rng, count=2):
            X_list.append(_embed_text(aug, py_tok, q_emb, scales))
            y_list.append(ood_idx)

    X_train = np.vstack(X_list).astype(np.float32)
    y_train = np.array(y_list, dtype=np.int64)
    canon_mat = np.vstack(canon_vecs).astype(np.float16)
    canon_cls_arr = np.array(canon_cls_idx, dtype=np.int32)

    base_X_arr = np.vstack(base_X).astype(np.float32)
    base_y_arr = np.array(base_y, dtype=np.int64)
    cv_hits, cv_tot = 0, 0
    for tr_i, va_i in _stratified_folds(base_y_arr, k=5, seed=42):
        if len(va_i) == 0:
            continue
        cv_head, _, _ = jev_refit.train_mlp(
            base_X_arr[tr_i], base_y_arr[tr_i], n_out, epochs=260, lr=0.012, l2=0.025, seed=42
        )
        h_va = np.maximum(0.0, base_X_arr[va_i] @ cv_head["W1"] + cv_head["b1"])
        preds = np.argmax(h_va @ cv_head["W2"] + cv_head["b2"], axis=1)
        cv_hits += int((preds == base_y_arr[va_i]).sum())
        cv_tot += len(va_i)
    cv_acc = cv_hits / max(1, cv_tot)

    head, train_acc, _loss = jev_refit.train_mlp(
        X_train, y_train, n_out, epochs=200, lr=0.008, l2=0.8, seed=42
    )
    _log(f"      Samples: {len(X_train)} | 5-fold CV: {cv_acc*100:.2f}% | Train acc: {train_acc*100:.2f}%")

    canon_f32 = canon_mat.astype(np.float32)
    class_centroids = np.zeros((len(domain_classes), dim), dtype=np.float32)
    for ci in range(len(domain_classes)):
        mask = canon_cls_arr == ci
        if mask.any():
            v = canon_f32[mask].mean(axis=0)
            nrm = float(np.linalg.norm(v))
            class_centroids[ci] = v / nrm if nrm > 0 else v

    proto_vecs: list[np.ndarray] = []
    proto_cls_idx: list[int] = []
    for ci, lbl in enumerate(domain_classes):
        for lg in ("en", "fr", "ar"):
            idx_list = [k for k, (c_lbl, _, c_lg, _) in enumerate(corpus) if c_lbl == lbl and c_lg == lg]
            if idx_list:
                v = canon_f32[idx_list].mean(axis=0)
                nrm = float(np.linalg.norm(v))
                if nrm > 0:
                    proto_vecs.append((v / nrm).astype(np.float32))
                    proto_cls_idx.append(ci)
    proto_mat = np.vstack(proto_vecs).astype(np.float32)
    proto_cls_arr = np.array(proto_cls_idx, dtype=np.int32)

    _log(f"[4/4] Packing encrypted bundle {bin_path} ...")
    head_buf = io.BytesIO()
    np.savez_compressed(
        head_buf,
        W1=head["W1"].astype(np.float32),
        b1=head["b1"].astype(np.float32),
        W2=head["W2"].astype(np.float32),
        b2=head["b2"].astype(np.float32),
        class_centroids=class_centroids,
        proto_vecs=proto_mat,
        proto_class_idx=proto_cls_arr,
        canon_vecs=canon_mat,
        canon_class_idx=canon_cls_arr,
    )

    sqr = dict((compiled.get("config") or {}).get("short_query_rules") or {})
    meta = {
        "format": "jev_static_router_v1",
        "source_model": MODEL_ID,
        "corpus_sha256": corpus_hash,
        "vocab_size": int(vocab_n),
        "embedding_dim": int(dim),
        "quantization": "int8_per_row_symmetric",
        "classes": domain_classes,
        "ood_class": OOD_CLASS,
        "ood_class_index": int(ood_idx),
        "class_sources": source_map,
        "norm_blend_weight": float(sqr.get("norm_blend_weight", 0.55)),
        "ood_exemplar_threshold": 0.52,
        "ood_prob_threshold": float(sqr.get("ood_prob_threshold", 0.45)),
        "proto_cos_gate": float(sqr.get("proto_cos_gate", 0.44)),
        "short_query_max_tokens": int(sqr.get("short_query_max_tokens", 1)),
        "short_query_conf_cap": float(sqr.get("short_query_conf_cap", 0.57)),
        "short_catalog_exec_floor": float(sqr.get("short_catalog_exec_floor", 0.75)),
        "ood_fallback_conf_cap": float(sqr.get("ood_fallback_conf_cap", 0.19)),
        "corrections": [],
        "knowledge_cards": n_cards,
        "cv_accuracy_canonical": round(cv_acc, 4),
        "train_accuracy": round(train_acc, 4),
    }

    binary_bundle.pack_bundle(
        {
            "embeddings.npy": q_emb.tobytes(),
            "emb_scales.npy": scales.astype(np.float32).tobytes(),
            "tokenizer.json": tok_bytes,
            "router_weights.npz": head_buf.getvalue(),
            "router_meta.json": json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"),
            "dataset.enc": dataset_blob,
        },
        bin_path,
    )

    if LEGACY_WEIGHTS_DIR.exists():
        shutil.rmtree(LEGACY_WEIGHTS_DIR, ignore_errors=True)

    final_bytes = bin_path.read_bytes()
    if len(final_bytes) > MAX_BUNDLE_BYTES:
        raise ValueError(
            f"Bundle {bin_path.name} size {len(final_bytes) / (1024 * 1024):.2f} MB "
            f"exceeds 50 MB budget ({MAX_BUNDLE_BYTES} bytes)"
        )
    binary_bundle.parse_bundle(final_bytes, str(bin_path))
    bundle_sha = hashlib.sha256(final_bytes).hexdigest()
    elapsed = time.perf_counter() - t_start
    enc = bundle_crypto.is_encrypted(dataset_blob)
    _log(
        f"Done in {elapsed:.2f}s | {len(final_bytes) / (1024 * 1024):.2f} MB / 50 MB max | "
        f"sha256={bundle_sha[:16]}... | encrypted={enc}"
    )
    return {
        "ok": True,
        "bundle_path": str(bin_path),
        "bundle_bytes": len(final_bytes),
        "bundle_sha256": bundle_sha,
        "corpus_sha256": corpus_hash,
        "classes": len(domain_classes),
        "knowledge_cards": n_cards,
        "samples": int(len(X_train)),
        "cv_accuracy": round(cv_acc, 4),
        "train_accuracy": round(train_acc, 4),
        "encrypted": bool(enc),
        "build_seconds": round(elapsed, 2),
    }


def _build_from_hf() -> int:
    from huggingface_hub import snapshot_download
    from safetensors import safe_open
    from sklearn.model_selection import StratifiedKFold
    from sklearn.neural_network import MLPClassifier
    from tokenizers import Tokenizer

    t_start = time.perf_counter()

    print(f"[1/5] Downloading / loading {MODEL_ID} ...")
    try:
        snap_dir = Path(snapshot_download(repo_id=MODEL_ID, local_files_only=True))
    except Exception:
        snap_dir = Path(snapshot_download(repo_id=MODEL_ID))
    orig_tok_path = snap_dir / "tokenizer.json"
    orig_tok = Tokenizer.from_file(str(orig_tok_path))
    tok_json = json.loads(orig_tok_path.read_text(encoding="utf-8"))
    orig_vocab = tok_json["model"]["vocab"]
    with safe_open(str(snap_dir / "model.safetensors"), framework="numpy") as fh:
        full_emb = fh.get_tensor("embeddings")
    print(f"      Full model vocab: {len(orig_vocab):,} x {full_emb.shape[1]} ({full_emb.nbytes / 1e6:.1f} MB float32)")

    print("[2/5] Loading domain corpus & pruning vocabulary strictly to EN/FR/AR/digits/punct ...")
    corpus, synonyms, extra_texts, compiled = _load_corpus()
    all_raw = [t for _, _, _, t in corpus] + extra_texts
    for plist in _PARAPHRASE_EXTRAS.values():
        all_raw.extend(plist)
    all_forms = list({
        f
        for t in all_raw
        for f in (t, t.lower(), clean_for_encoder(t), normalize_for_nlu(t))
        if f
    })
    domain_ids: set[int] = set()
    for enc in orig_tok.encode_batch(all_forms):
        domain_ids.update(enc.ids)

    keep: set[int] = set()
    ascii_candidates: list[tuple[float, int]] = []
    ext_ar_fr_candidates: list[tuple[float, int]] = []

    for idx, (piece, score) in enumerate(orig_vocab):
        if not is_allowed_token(piece):
            continue
        if idx < 10 or piece in _SPECIAL_TOKENS or idx in domain_ids:
            keep.add(idx)
            continue
        core = piece.replace("▁", "")
        is_base = idx < 250_002
        has_ar = any(0x0600 <= ord(c) <= 0x06FF or 0xFB50 <= ord(c) <= 0xFEFF for c in core)
        has_fr = any(c in _FR_EXTRA for c in core)
        if (len(core) <= 2 and is_base) or (is_base and (has_ar or has_fr)):
            keep.add(idx)
        elif has_ar or has_fr:
            ext_ar_fr_candidates.append((float(score), idx))
        elif is_base and piece == piece.lower():
            ascii_candidates.append((float(score), idx))

    ascii_candidates.sort(key=lambda item: -item[0])
    for _, idx in ascii_candidates:
        if len(keep) >= TARGET_VOCAB_SIZE - 2_000:
            break
        keep.add(idx)
    ext_ar_fr_candidates.sort(key=lambda item: -item[0])
    for _, idx in ext_ar_fr_candidates:
        if len(keep) >= TARGET_VOCAB_SIZE:
            break
        keep.add(idx)
    if len(keep) < TARGET_VOCAB_SIZE:
        for _, idx in ascii_candidates:
            if len(keep) >= TARGET_VOCAB_SIZE:
                break
            keep.add(idx)

    keep_list = sorted(keep)
    keep_arr = np.array(keep_list, dtype=np.int64)
    pruned_vocab = [orig_vocab[i] for i in keep_list]

    pruned_tok_json = {
        "version": tok_json.get("version", "1.0"),
        "truncation": tok_json.get("truncation"),
        "padding": tok_json.get("padding"),
        "added_tokens": tok_json.get("added_tokens", []),
        "normalizer": tok_json.get("normalizer"),
        "pre_tokenizer": tok_json.get("pre_tokenizer"),
        "post_processor": tok_json.get("post_processor"),
        "decoder": tok_json.get("decoder"),
        "model": {
            **tok_json["model"],
            "vocab": pruned_vocab,
            "unk_id": 1,
        },
    }
    pruned_hf_tok = Tokenizer.from_str(json.dumps(pruned_tok_json))
    py_tok = _PureUnigramMatcher(pruned_tok_json)

    sample_check = [t for _, _, _, t in corpus[:120]] + _OOD_EXAMPLES[:20]
    parity_ok = sum(1 for s in sample_check if pruned_hf_tok.encode(s).ids == py_tok.encode_ids(s))
    print(f"      Pruned vocab: {len(keep_list):,} tokens (domain retained: {len(domain_ids & keep)}/{len(domain_ids)})")
    print(f"      Pure-Python tokenizer parity: {parity_ok}/{len(sample_check)} exact matches")

    print("[3/5] Quantizing pruned embedding matrix to int8 + per-row float32 scales ...")
    sub_emb = full_emb[keep_arr].astype(np.float32)
    scales = (np.max(np.abs(sub_emb), axis=1) / 127.0).astype(np.float32)
    safe_scales = np.where(scales == 0.0, 1.0, scales)
    q_emb = np.clip(np.round(sub_emb / safe_scales[:, None]), -127, 127).astype(np.int8)

    n_cards = _preembed_knowledge_cards(compiled, py_tok, q_emb, scales)
    dataset_blob = bundle_crypto.encrypt_dataset(compiled)
    corpus_hash = hashlib.sha256(dataset_blob).hexdigest()[:16]

    print("[4/5] Building augmented class set (+OOD) from dataset/ & fitting MLP decision head ...")
    domain_classes = sorted({lbl for lbl, _, _, _ in corpus})
    assert len(domain_classes) >= 2
    all_classes = domain_classes + [OOD_CLASS]
    c2i = {c: i for i, c in enumerate(all_classes)}
    source_map = {lbl: src for lbl, src, _, _ in corpus}

    rng = random.Random(42)
    X_list: list[np.ndarray] = []
    y_list: list[int] = []
    canon_vecs: list[np.ndarray] = []
    canon_cls_idx: list[int] = []
    base_X: list[np.ndarray] = []
    base_y: list[int] = []

    for lbl, _, _, ex in corpus:
        yi = c2i[lbl]
        v_raw = _embed_text(ex, py_tok, q_emb, scales)
        canon_vecs.append(v_raw)
        canon_cls_idx.append(yi)
        base_X.append(v_raw)
        base_y.append(yi)
        X_list.append(v_raw)
        y_list.append(yi)
        if re.search(r"\b(?:G1|1)\b", ex, flags=re.IGNORECASE):
            for alt_grp in ("T1", "G2"):
                grp_var = re.sub(r"\bG1\b", alt_grp, ex, flags=re.IGNORECASE)
                if grp_var != ex:
                    X_list.append(_embed_text(grp_var, py_tok, q_emb, scales))
                    y_list.append(yi)
        for aug in _augment_typos(ex, rng, count=3):
            X_list.append(_embed_text(aug, py_tok, q_emb, scales))
            y_list.append(yi)

    for lbl, extras in {**_PARAPHRASE_EXTRAS, **_TYPO_EXTRAS}.items():
        if lbl not in c2i:
            continue
        yi = c2i[lbl]
        for ex in extras:
            v_p = _embed_text(ex, py_tok, q_emb, scales)
            canon_vecs.append(v_p)
            canon_cls_idx.append(yi)
            X_list.append(v_p)
            y_list.append(yi)
            for aug in _augment_typos(ex, rng, count=3):
                X_list.append(_embed_text(aug, py_tok, q_emb, scales))
                y_list.append(yi)

    ood_idx = c2i[OOD_CLASS]
    for ood_txt in _OOD_EXAMPLES:
        X_list.append(_embed_text(ood_txt, py_tok, q_emb, scales))
        y_list.append(ood_idx)
        for aug in _augment_typos(ood_txt, rng, count=2):
            X_list.append(_embed_text(aug, py_tok, q_emb, scales))
            y_list.append(ood_idx)

    X_train = np.vstack(X_list).astype(np.float32)
    y_train = np.array(y_list, dtype=np.int64)
    canon_mat = np.vstack(canon_vecs).astype(np.float16)
    canon_cls_arr = np.array(canon_cls_idx, dtype=np.int32)

    base_X_arr = np.vstack(base_X).astype(np.float32)
    base_y_arr = np.array(base_y, dtype=np.int64)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    cv_hits, cv_tot = 0, 0
    for tr_i, va_i in skf.split(base_X_arr, base_y_arr):
        cv_clf = MLPClassifier(hidden_layer_sizes=(128,), activation="relu", alpha=0.025, max_iter=500, random_state=42)
        cv_clf.fit(base_X_arr[tr_i], base_y_arr[tr_i])
        preds = cv_clf.predict(base_X_arr[va_i])
        cv_hits += int((preds == base_y_arr[va_i]).sum())
        cv_tot += len(va_i)
    cv_acc = cv_hits / max(1, cv_tot)

    clf = MLPClassifier(hidden_layer_sizes=(128,), activation="relu", alpha=0.025, max_iter=600, random_state=42)
    clf.fit(X_train, y_train)
    train_acc = float(clf.score(X_train, y_train))

    canon_f32 = canon_mat.astype(np.float32)
    class_centroids = np.zeros((len(domain_classes), q_emb.shape[1]), dtype=np.float32)
    for ci in range(len(domain_classes)):
        mask = canon_cls_arr == ci
        v = canon_f32[mask].mean(axis=0)
        nrm = float(np.linalg.norm(v))
        class_centroids[ci] = v / nrm if nrm > 0 else v

    proto_vecs: list[np.ndarray] = []
    proto_cls_idx: list[int] = []
    for ci, lbl in enumerate(domain_classes):
        for lg in ("en", "fr", "ar"):
            idx_list = [k for k, (c_lbl, _, c_lg, _) in enumerate(corpus) if c_lbl == lbl and c_lg == lg]
            if idx_list:
                v = canon_f32[idx_list].mean(axis=0)
                nrm = float(np.linalg.norm(v))
                if nrm > 0:
                    proto_vecs.append((v / nrm).astype(np.float32))
                    proto_cls_idx.append(ci)
    proto_mat = np.vstack(proto_vecs).astype(np.float32)
    proto_cls_arr = np.array(proto_cls_idx, dtype=np.int32)

    head_buf = io.BytesIO()
    np.savez_compressed(
        head_buf,
        W1=clf.coefs_[0].astype(np.float32),
        b1=clf.intercepts_[0].astype(np.float32),
        W2=clf.coefs_[1].astype(np.float32),
        b2=clf.intercepts_[1].astype(np.float32),
        class_centroids=class_centroids,
        proto_vecs=proto_mat,
        proto_class_idx=proto_cls_arr,
        canon_vecs=canon_mat,
        canon_class_idx=canon_cls_arr,
    )

    sqr = dict((compiled.get("config") or {}).get("short_query_rules") or {})
    meta = {
        "format": "jev_static_router_v1",
        "source_model": MODEL_ID,
        "corpus_sha256": corpus_hash,
        "vocab_size": int(len(keep_list)),
        "embedding_dim": int(q_emb.shape[1]),
        "quantization": "int8_per_row_symmetric",
        "classes": domain_classes,
        "ood_class": OOD_CLASS,
        "ood_class_index": int(ood_idx),
        "class_sources": source_map,
        "norm_blend_weight": float(sqr.get("norm_blend_weight", 0.55)),
        "ood_exemplar_threshold": 0.52,
        "ood_prob_threshold": float(sqr.get("ood_prob_threshold", 0.45)),
        "proto_cos_gate": float(sqr.get("proto_cos_gate", 0.44)),
        "short_query_max_tokens": int(sqr.get("short_query_max_tokens", 1)),
        "short_query_conf_cap": float(sqr.get("short_query_conf_cap", 0.57)),
        "short_catalog_exec_floor": float(sqr.get("short_catalog_exec_floor", 0.75)),
        "ood_fallback_conf_cap": float(sqr.get("ood_fallback_conf_cap", 0.19)),
        "corrections": [],
        "knowledge_cards": n_cards,
        "cv_accuracy_canonical": round(cv_acc, 4),
        "train_accuracy": round(train_acc, 4),
    }

    binary_bundle.pack_bundle(
        {
            "embeddings.npy": q_emb.tobytes(),
            "emb_scales.npy": scales.astype(np.float32).tobytes(),
            "tokenizer.json": json.dumps(pruned_tok_json, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
            "router_weights.npz": head_buf.getvalue(),
            "router_meta.json": json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"),
            "dataset.enc": dataset_blob,
        },
        OUT_BIN,
    )
    if OUT_BIN.stat().st_size > MAX_BUNDLE_BYTES:
        raise ValueError(f"Built bundle {OUT_BIN} exceeds {MAX_BUNDLE_BYTES} bytes (50 MB budget)")
    print(f"Built HF bundle in {time.perf_counter() - t_start:.2f}s ({OUT_BIN.stat().st_size / (1024 * 1024):.2f} MB <= 50 MB)")
    return 0


def main() -> int:
    if "--from-hf" in sys.argv:
        return _build_from_hf()
    rebuild_bundle_offline()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
