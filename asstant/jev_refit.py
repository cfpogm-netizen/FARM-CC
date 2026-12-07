"""Pure-NumPy auto-refit of the Jev decision head (no sklearn, no network at runtime).

When ``bot_knowledge.json`` / ``manual_catalog.json`` are edited (or a user
correction is recorded), :class:`asstant.farm_bot.FarmAssistant` re-fits the
2-layer MLP decision head and the per-class prototypes from the *current*
knowledge text, reusing the static int8 embedding table + pruned tokenizer that
live inside ``assistant.bin``.  The result is written back into the same bundle
(atomic), so the release stays a single file.

Everything here runs on NumPy only, which is the one third-party dependency the
assistant needs at runtime.
"""
from __future__ import annotations

import hashlib
import json
import random
from typing import Any

try:
    import numpy as np
except ImportError:  # pragma: no cover - stdlib fallback when numpy is absent
    np = None  # type: ignore[assignment]

# Balanced trilingual out-of-domain background pool used to re-teach the head's
# OOD class when it refits on an edited knowledge base.  It mixes general
# off-domain chatter with *farm-adjacent* negatives (market prices, machinery,
# agronomy) so the gate does not confuse "a cow exists" with "what does a cow
# cost at the market".  Kept deliberately conservative so real farm queries are
# not suppressed.
OOD_POOL: list[str] = [
    # English (20)
    "what is the capital of France",
    "who won the world cup in football",
    "what is the weather forecast in London tomorrow",
    "how do I bake a chocolate cake",
    "banana pizza rocket",
    "asdfghjkl qwerty",
    "how tall is mount everest",
    "install python on windows laptop",
    "fix a flat tire on a bicycle",
    "best smartphone camera comparison",
    "recipe for tomato pasta sauce",
    "how to reset wifi router password",
    "currency exchange rate euro to yen",
    "what is the market price of barley",
    "how much does a cow cost at the market",
    "best tractor brand for a small farm",
    "how do I plant wheat",
    "what is the price of milk at the supermarket",
    "how do I fix a tractor engine",
    "translate good evening into spanish",
    # French (20)
    "quel temps fait il demain a paris",
    "quelle est la capitale de l espagne",
    "recette de tarte aux pommes facile",
    "comment reparer un velo creve",
    "quel est le prix d un billet de train pour lyon",
    "combien de planetes dans le systeme solaire",
    "comment cuisiner des pates carbonara",
    "reserver une chambre d hotel a marseille",
    "comment configurer une imprimante bluetooth",
    "symptomes de la grippe saisonniere chez l humain",
    "quel est le prix de l orge au marche",
    "combien coute une vache au marche",
    "quelle est la meilleure marque de tracteur",
    "comment planter du ble",
    "quel est le prix du lait au supermarche",
    "comment reparer un moteur de tracteur",
    "jouer une chanson de jazz a la radio",
    "quelle heure part le train pour berlin",
    "qui a peint la joconde",
    "traduire bonjour en espagnol",
    # Arabic (20)
    "ما هي عاصمة الجزائر",
    "ما هو حالة الطقس غدا في تونس",
    "طريقة تحضير الكسكس التقليدي",
    "من فاز بكأس العالم لكرة القدم",
    "أين يقع برج إيفل",
    "أخبار البورصة وأسعار الذهب اليوم",
    "تذاكر الطيران إلى إسطنبول",
    "كيف أصلح مشكلة الإنترنت في الراوتر",
    "كم عدد سكان قارة أفريقيا",
    "موسيقى كلاسيكية هادئة للنوم",
    "كم سعر الشعير في السوق",
    "كم سعر البقرة في السوق",
    "ما هي أفضل ماركة جرار زراعي",
    "كيف أزرع القمح",
    "ما هو سعر الحليب في السوبر ماركت",
    "كيف أصلح محرك جرار",
    "كم عدد كواكب المجموعة الشمسية",
    "ما هو ارتفاع جبل إفرست",
    "من رسم لوحة الموناليزا",
    "كيف أثبت برنامج بايثون على ويندوز",
]

OOD_CLASS = "__ood__"
_RNG_SEED = 42
# Per-class sample budgets for the refit head: knowledge intents/corrections are
# upsampled (cycling) and catalog topics downsampled, so the user's own questions
# always outweigh the generic manual catalog.
KB_UPSAMPLE_BUDGET = 96
CATALOG_SAMPLE_BUDGET = 8
# Refit training: gentle fine-tune of the warm (build-time) head in pure NumPy.
REFIT_EPOCHS = 50
REFIT_LR = 0.002


def _rand_w(rng, shape: tuple, fan_in: int) -> np.ndarray:
    return (rng.standard_normal(shape) * np.sqrt(2.0 / fan_in)).astype(np.float32)


def corpus_fingerprint(kb_bytes: bytes, cat_bytes: bytes | None = None) -> str:
    """sha256[:16] of the knowledge bytes (+ catalog bytes) — the refit trigger."""
    h = hashlib.sha256(kb_bytes)
    if cat_bytes:
        h.update(cat_bytes)
    return h.hexdigest()[:16]


def augment_typos(text: str, rng: random.Random, count: int = 3) -> list[str]:
    """Deterministic letter swap/drop/duplicate typo variants of a sentence."""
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


def train_mlp(
    X: np.ndarray,
    y: np.ndarray,
    n_out: int,
    n_hidden: int = 128,
    epochs: int = 200,
    lr: float = 0.008,
    l2: float = 0.025,
    seed: int = _RNG_SEED,
    init: dict[str, np.ndarray] | None = None,
) -> tuple[dict[str, np.ndarray], float, float]:
    """Full-batch Adam MLP (128 hidden, ReLU, softmax CE) matching the packed
    head layout (``W1`` (dim, hidden), ``W2`` (hidden, out) — the sklearn
    ``coefs_`` orientation the router consumes).

    ``init`` optionally warm-starts from an existing head (dict with ``W1``/``b1``
    and, when its shapes match, ``W2``/``b2``) so a refit fine-tunes instead of
    retraining from scratch.  Returns
    ``({"W1","b1","W2","b2"}, train_accuracy, final_loss)``.
    """
    rng = np.random.default_rng(seed)
    X = np.ascontiguousarray(X, dtype=np.float32)
    n, dim = X.shape

    if init is not None:
        W1 = np.array(init.get("W1"), dtype=np.float32) if "W1" in init else _rand_w(rng, (dim, n_hidden), dim)
        b1 = np.array(init.get("b1"), dtype=np.float32) if "b1" in init else np.zeros(n_hidden, dtype=np.float32)
        if "W2" in init and np.shape(init["W2"]) == (n_hidden, n_out):
            W2 = np.array(init["W2"], dtype=np.float32)
            b2 = np.array(init.get("b2"), dtype=np.float32) if "b2" in init else np.zeros(n_out, dtype=np.float32)
        else:
            W2 = _rand_w(rng, (n_hidden, n_out), n_hidden)
            b2 = np.zeros(n_out, dtype=np.float32)
    else:
        W1 = _rand_w(rng, (dim, n_hidden), dim)
        b1 = np.zeros(n_hidden, dtype=np.float32)
        W2 = _rand_w(rng, (n_hidden, n_out), n_hidden)
        b2 = np.zeros(n_out, dtype=np.float32)

    mW1, vW1 = np.zeros_like(W1), np.zeros_like(W1)
    mb1, vb1 = np.zeros_like(b1), np.zeros_like(b1)
    mW2, vW2 = np.zeros_like(W2), np.zeros_like(W2)
    mb2, vb2 = np.zeros_like(b2), np.zeros_like(b2)
    beta1, beta2, eps = 0.9, 0.999, 1e-8

    onehot = np.zeros((n, n_out), dtype=np.float32)
    onehot[np.arange(n), y.astype(np.int64)] = 1.0

    def _adam(m, v, p, g, t):
        m = beta1 * m + (1.0 - beta1) * g
        v = beta2 * v + (1.0 - beta2) * (g * g)
        mh = m / (1.0 - beta1**t)
        vh = v / (1.0 - beta2**t)
        return p - lr * mh / (np.sqrt(vh) + eps)

    loss = 0.0
    for t in range(1, epochs + 1):
        pre = X @ W1 + b1
        h = np.where(pre > 0.0, pre, 0.0)
        logits = h @ W2 + b2
        logits = logits - logits.max(axis=1, keepdims=True)
        exp_l = np.exp(logits)
        probs = exp_l / exp_l.sum(axis=1, keepdims=True)
        loss = float(-np.log(probs[np.arange(n), y] + 1e-12).mean())

        l2_eff = l2 / max(1, n)
        dlogits = probs
        dlogits[np.arange(n), y] -= 1.0
        dlogits /= n
        dW2 = h.T @ dlogits + l2_eff * W2
        db2 = dlogits.sum(axis=0)
        dh = dlogits @ W2.T
        dpre = np.where(pre > 0.0, dh, 0.0)
        dW1 = X.T @ dpre + l2_eff * W1
        db1 = dpre.sum(axis=0)

        W1 = _adam(mW1, vW1, W1, dW1, t)
        mW1, vW1 = beta1 * mW1 + (1 - beta1) * dW1, beta2 * vW1 + (1 - beta2) * dW1 * dW1
        b1 = _adam(mb1, vb1, b1, db1, t)
        mb1, vb1 = beta1 * mb1 + (1 - beta1) * db1, beta2 * vb1 + (1 - beta2) * db1 * db1
        W2 = _adam(mW2, vW2, W2, dW2, t)
        mW2, vW2 = beta1 * mW2 + (1 - beta1) * dW2, beta2 * vW2 + (1 - beta2) * dW2 * dW2
        b2 = _adam(mb2, vb2, b2, db2, t)
        mb2, vb2 = beta1 * mb2 + (1 - beta1) * db2, beta2 * vb2 + (1 - beta2) * db2 * db2

    pre = X @ W1 + b1
    h = np.where(pre > 0.0, pre, 0.0)
    train_acc = float((np.argmax(h @ W2 + b2, axis=1) == y).mean())
    return {"W1": W1, "b1": b1, "W2": W2, "b2": b2}, train_acc, loss


def build_refit_arrays(
    router: Any,
    examples: list[tuple[str, str, str]],
    corrections: dict[str, list[dict[str, Any]]],
    new_meta: dict[str, Any],
) -> tuple[dict[str, np.ndarray], dict[str, bytes]]:
    """Re-fit the head on *current* knowledge texts + recorded corrections.

    ``examples`` is a list of ``(text, label, lang)`` (label = intent name or
    catalog topic id); ``corrections`` maps intent -> [{"text", ...}].  Returns
    the new head arrays (same npz keys as the build) plus the serialized
    ``router_weights.npz`` / ``router_meta.json`` payload bytes.
    """
    classes: list[str] = list(new_meta["classes"])
    ood_class = str(new_meta.get("ood_class") or OOD_CLASS)
    all_classes = classes + [ood_class]
    c2i = {c: i for i, c in enumerate(all_classes)}
    dim = int(router._q_emb.shape[1])
    n_out = len(all_classes)

    rng = random.Random(_RNG_SEED)
    lang_idx = {"en": 0, "fr": 1, "ar": 2}

    # 1) Canonical texts (knowledge examples + user corrections): embed once each.
    canon_records: list[tuple[int, int, np.ndarray]] = []  # (class_idx, lang_idx, vec)
    fix_texts: list[tuple[str, int]] = []                 # (text, class_idx) + typo variants

    def _canon(text: str, label: str, lang: str) -> None:
        if label in c2i:
            canon_records.append((c2i[label], lang_idx.get(lang, 0), router.embed_query(text)))

    for text, label, lang in examples:
        _canon(text, label, lang)
    for label, fixes in (corrections or {}).items():
        for fix in fixes:
            t = str(fix.get("text") or "").strip()
            if t:
                _canon(t, label, str(fix.get("lang") or "en"))
    for ood_text in OOD_POOL:
        fix_texts.append((ood_text, c2i[ood_class]))
        for aug in augment_typos(ood_text, rng, count=2):
            fix_texts.append((aug, c2i[ood_class]))

    # 2) Training matrix: canon vectors + typo variants of canon texts + OOD pool.
    #    Knowledge classes are upsampled and catalog classes downsampled so a small
    #    user KB (or a recorded correction) still dominates the refit head; the
    #    generic catalog must not drown it.
    sources = new_meta.get("class_sources") or router.class_sources or {}
    by_label: dict[str, list[tuple[str, str]]] = {}
    for text, label, lang in examples:
        by_label.setdefault(label, []).append((text, lang))
    for label, fixes in (corrections or {}).items():
        for fix in fixes:
            t = str(fix.get("text") or "").strip()
            if t:
                by_label.setdefault(label, []).append((t, str(fix.get("lang") or "en")))
    for _label in by_label:
        seen: set[str] = set()
        uniq: list[tuple[str, str]] = []
        for t, lg in by_label[_label]:
            if t not in seen:
                seen.add(t)
                uniq.append((t, lg))
        by_label[_label] = uniq

    X_list: list[np.ndarray] = [vec for _ci, _li, vec in canon_records]
    y_list: list[int] = [ci for ci, _li, _v in canon_records]
    sel_rng = random.Random(_RNG_SEED)
    for label, pairs in by_label.items():
        yi = c2i.get(label)
        if yi is None:
            continue
        if sources.get(label) == "catalog" and len(pairs) > CATALOG_SAMPLE_BUDGET:
            pairs = sel_rng.sample(pairs, CATALOG_SAMPLE_BUDGET)
        elif sources.get(label) != "catalog" and len(pairs) < KB_UPSAMPLE_BUDGET:
            pairs = [pairs[i % len(pairs)] for i in range(KB_UPSAMPLE_BUDGET)]
        for text, lang in pairs:
            for aug in augment_typos(text, rng, count=3):
                X_list.append(router.embed_query(aug))
                y_list.append(yi)
    for ood_text, yi in fix_texts:
        X_list.append(router.embed_query(ood_text))
        y_list.append(yi)
    X = np.vstack(X_list).astype(np.float32)
    y = np.array(y_list, dtype=np.int64)

    canon_vecs = [vec for _ci, _li, vec in canon_records]
    canon_cls_idx = [ci for ci, _li, _v in canon_records]
    canon_mat = np.vstack(canon_vecs).astype(np.float16) if canon_vecs else np.zeros((0, dim), dtype=np.float16)
    canon_cls_arr = np.array(canon_cls_idx, dtype=np.int32)
    canon_lang_arr = np.array([li for _ci, li, _v in canon_records], dtype=np.int32)

    # Warm-start from the running head so a refit fine-tunes (the feature layer
    # transfers even when the class set changed; the output layer re-randomizes).
    head, train_acc, _loss = train_mlp(
        X, y, n_out,
        epochs=REFIT_EPOCHS,
        lr=REFIT_LR,
        init={
            "W1": router._W1,
            "b1": router._b1,
            "W2": router._W2,
            "b2": router._b2,
        },
    )

    # Per-class centroids + per-(class, lang) prototypes from canonical vectors
    canon_f32 = canon_mat.astype(np.float32)
    class_centroids = np.zeros((len(classes), dim), dtype=np.float32)
    for ci in range(len(classes)):
        mask = canon_cls_arr == ci
        if mask.any():
            v = canon_f32[mask].mean(axis=0)
            nrm = float(np.linalg.norm(v))
            class_centroids[ci] = v / nrm if nrm > 0 else v

    proto_vecs: list[np.ndarray] = []
    proto_cls_idx: list[int] = []
    for ci in range(len(classes)):
        for li in range(3):
            rows = np.where((canon_cls_arr == ci) & (canon_lang_arr == li))[0]
            if len(rows):
                v = canon_f32[rows].mean(axis=0)
                nrm = float(np.linalg.norm(v))
                if nrm > 0:
                    proto_vecs.append((v / nrm).astype(np.float32))
                    proto_cls_idx.append(ci)
    proto_mat = np.vstack(proto_vecs).astype(np.float32) if proto_vecs else np.zeros((0, dim), dtype=np.float32)
    proto_cls_arr = np.array(proto_cls_idx, dtype=np.int32)

    new_meta["ood_class"] = ood_class
    new_meta["ood_class_index"] = int(c2i[ood_class])
    new_meta["train_accuracy_refit"] = round(train_acc, 4)
    new_meta["refit_samples"] = int(len(X))
    new_meta["ood_pool_size"] = len(OOD_POOL)
    new_meta["ood_pool_languages"] = {"en": 20, "fr": 20, "ar": 20}
    new_meta["kb_upsample_budget"] = KB_UPSAMPLE_BUDGET
    new_meta["catalog_sample_budget"] = CATALOG_SAMPLE_BUDGET
    new_meta["exact_match_shortcut"] = True
    new_meta["classes"] = classes
    new_meta["corrections"] = {k: [dict(f) for f in v] for k, v in (corrections or {}).items()}

    out: dict[str, np.ndarray] = dict(head)
    out.update(
        class_centroids=class_centroids,
        proto_vecs=proto_mat,
        proto_class_idx=proto_cls_arr,
        canon_vecs=canon_mat,
        canon_class_idx=canon_cls_arr,
    )

    import io

    buf = io.BytesIO()
    np.savez_compressed(buf, **out)
    head_bytes = buf.getvalue()
    meta_bytes = json.dumps(new_meta, ensure_ascii=False, indent=2).encode("utf-8")
    return out, {"router_weights.npz": head_bytes, "router_meta.json": meta_bytes}
