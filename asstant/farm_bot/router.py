"""Jev decision router and pure-Python Unigram tokenizer."""
from __future__ import annotations

import hashlib
import io
import json
import re
import unicodedata
import weakref
from pathlib import Path
from typing import Any

from ._common import (
    _ASCII_PUNCT,
    _HAS_NUMPY,
    _clean_for_encoder,
    _norm_text,
    binary_bundle,
    np,
)

class _PureUnigramTokenizer:
    """Pure-Python SentencePiece Unigram Viterbi tokenizer matching pruned tokenizer.json."""

    def __init__(self, tok_json: dict[str, Any]) -> None:
        model = tok_json.get("model") or {}
        vocab = model.get("vocab") or []
        self.unk_id = int(model.get("unk_id", 1))
        self.vocab_map: dict[str, tuple[int, float]] = {
            piece: (idx, float(score)) for idx, (piece, score) in enumerate(vocab)
        }
        len_by_first: dict[str, set[int]] = {}
        for piece in self.vocab_map:
            if piece:
                len_by_first.setdefault(piece[0], set()).add(len(piece))
        self.len_by_first: dict[str, list[int]] = {
            k: sorted(v) for k, v in len_by_first.items()
        }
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


class JevDecisionRouter:
    """Neural decision router loaded from the single ``assistant.bin`` bundle.

    Static payloads (int8 embedding table, scales, tokenizer) are attached
    zero-copy via ``np.memmap``; the mutable MLP head + prototypes live in the
    same file and are re-written in place by the pure-NumPy auto-refit.
    """

    _INSTANCES: "weakref.WeakSet[JevDecisionRouter]" = weakref.WeakSet()

    def __init__(self, bin_path: str | Path) -> None:
        if not _HAS_NUMPY or np is None:
            raise RuntimeError("NumPy is required for JevDecisionRouter.")
        self.bin_path = Path(bin_path)
        JevDecisionRouter._INSTANCES.add(self)
        with self.bin_path.open("rb") as fh:
            data = fh.read()
        specs = binary_bundle.parse_bundle(data, str(self.bin_path))

        # Optional compiled+encrypted knowledge payload (absent in legacy bundles).
        self.dataset_blob: bytes | None = (
            binary_bundle.extract_payload(data, specs, binary_bundle.DATASET_PAYLOAD)
            if binary_bundle.DATASET_PAYLOAD in specs
            else None
        )

        self.meta = json.loads(binary_bundle.extract_payload(data, specs, "router_meta.json"))
        tok_json = json.loads(binary_bundle.extract_payload(data, specs, "tokenizer.json"))
        self.tokenizer = _PureUnigramTokenizer(tok_json)

        dim = int(self.meta.get("embedding_dim", 256))
        # Zero-copy: the int8 table + float32 scales attach straight to the file.
        self._q_emb = binary_bundle.mmap_array(self.bin_path, specs, "embeddings.npy", np.int8).reshape(-1, dim)
        self._scales = binary_bundle.mmap_array(self.bin_path, specs, "emb_scales.npy", np.float32)

        head_bytes = binary_bundle.extract_payload(data, specs, "router_weights.npz")
        with np.load(io.BytesIO(head_bytes)) as head:
            self._apply_head_arrays(head)

        # Fingerprint of the static table (used to key the process-wide embed cache;
        # refits keep the table, so the fingerprint stays valid across refits).
        emb_spec = specs["embeddings.npy"]
        with self.bin_path.open("rb") as fh:
            fh.seek(emb_spec["offset"])
            sample = fh.read(1024)
        self._table_fp = hashlib.sha256(sample + str(self._q_emb.shape).encode("ascii")).hexdigest()[:16]
        self._head_version = 0
        self._last_sig_key: tuple[str, int] | None = None
        self._last_sig: dict[str, Any] | None = None
        self._apply_meta_fields()

    def _apply_head_arrays(self, head: Any) -> None:
        self._W1 = np.array(head["W1"], dtype=np.float32)
        self._b1 = np.array(head["b1"], dtype=np.float32)
        self._W2 = np.array(head["W2"], dtype=np.float32)
        self._b2 = np.array(head["b2"], dtype=np.float32)
        self._proto_vecs = np.array(head["proto_vecs"], dtype=np.float32)
        self._proto_cls_idx = np.array(head["proto_class_idx"], dtype=np.int32)
        self._canon_vecs = np.array(head["canon_vecs"], dtype=np.float32)
        self._canon_cls_idx = np.array(head["canon_class_idx"], dtype=np.int32)

    def _apply_meta_fields(self) -> None:
        m = self.meta
        self.classes: list[str] = list(m.get("classes") or [])
        self.class_sources: dict[str, str] = dict(m.get("class_sources") or {})
        self.ood_index: int = int(m.get("ood_class_index", len(self.classes)))
        self.norm_blend: float = float(m.get("norm_blend_weight", 0.55))
        self.ood_prob_threshold: float = float(m.get("ood_prob_threshold", 0.45))
        self.proto_cos_gate: float = float(m.get("proto_cos_gate", 0.44))
        self.ood_exemplar_threshold: float = float(m.get("ood_exemplar_threshold", 0.52))
        self.short_max_tokens: int = int(m.get("short_query_max_tokens", 1))
        self.short_conf_cap: float = float(m.get("short_query_conf_cap", 0.57))
        self.short_catalog_exec_floor: float = float(m.get("short_catalog_exec_floor", 0.75))
        self.ood_fallback_conf_cap: float = float(m.get("ood_fallback_conf_cap", 0.19))
        self._dim: int = int(m.get("embedding_dim", self._q_emb.shape[1]))

    def apply_head(self, head: dict[str, Any], meta: dict[str, Any]) -> None:
        """Swap in a freshly re-fit decision head + metadata (pure-NumPy refit)."""
        self._apply_head_arrays(head)
        self.meta = meta
        self._apply_meta_fields()
        self._head_version += 1
        self._last_sig_key = None
        self._last_sig = None

    def _detach_mmaps(self) -> None:
        """Close the zero-copy views so the bundle file can be atomically replaced.

        Windows refuses to rename/delete a file that still has an ``np.memmap``
        handle open (NumPy omits ``FILE_SHARE_DELETE``), so the in-place refit
        must drop the views before ``replace_payloads`` and re-attach after.
        """
        self._q_emb = None
        self._scales = None

    @classmethod
    def detach_all_mmaps(cls) -> None:
        """Detach every live router in this process (used before bundle rebuild)."""
        for router in list(cls._INSTANCES):
            try:
                router._detach_mmaps()
            except Exception:  # noqa: BLE001 - best-effort cleanup
                pass

    @classmethod
    def reattach_all_mmaps(cls) -> None:
        """Re-open memmap views for every live router after a bundle rebuild."""
        for router in list(cls._INSTANCES):
            try:
                specs = binary_bundle.parse_bundle(router.bin_path.read_bytes(), str(router.bin_path))
                router._attach_mmaps(specs)
            except Exception:  # noqa: BLE001 - best-effort recovery
                pass

    def _attach_mmaps(self, specs: dict[str, dict[str, int]]) -> None:
        """Re-open the zero-copy views (after an in-place bundle replace)."""
        self._q_emb = binary_bundle.mmap_array(self.bin_path, specs, "embeddings.npy", np.int8).reshape(-1, self._dim)
        self._scales = binary_bundle.mmap_array(self.bin_path, specs, "emb_scales.npy", np.float32)

    def _encode_single(self, text: str) -> Any:
        ids = [tid for tid in self.tokenizer.encode_ids(text) if tid != 0]
        if not ids:
            return np.zeros(self._dim, dtype=np.float32)
        rows = self._q_emb[ids].astype(np.float32) * self._scales[ids, None]
        vec = rows.mean(axis=0)
        norm = float(np.linalg.norm(vec))
        return (vec / norm).astype(np.float32) if norm > 0 else vec.astype(np.float32)

    def embed_query(self, raw_text: str, repaired_norm: str | None = None) -> Any:
        """Query-space vector: clean text + blended collapsed-repeat-normalized variant."""
        v_clean = self._encode_single(_clean_for_encoder(raw_text))
        if repaired_norm is None:
            repaired_norm = _norm_text(raw_text)
        v_norm = self._encode_single(repaired_norm)
        vec = v_clean + self.norm_blend * v_norm
        norm = float(np.linalg.norm(vec))
        return (vec / norm).astype(np.float32) if norm > 0 else vec.astype(np.float32)

    def classify(self, text: str) -> dict[str, Any]:
        """MLP class probabilities + per-class prototype/canon cosine gates."""
        key = (text, self._head_version)
        if self._last_sig_key == key:
            return self._last_sig

        vec = self.embed_query(text)
        h = np.maximum(0.0, vec @ self._W1 + self._b1)
        logits = h @ self._W2 + self._b2
        logits = logits - float(np.max(logits))
        exp_l = np.exp(logits)
        probs = exp_l / float(np.sum(exp_l))

        n_cls = len(self.classes)
        p_ood = float(probs[self.ood_index]) if self.ood_index < len(probs) else 0.0

        p_sims = self._proto_vecs @ vec
        cls_proto = np.full(n_cls, -1.0, dtype=np.float32)
        for sim_val, ci in zip(p_sims, self._proto_cls_idx):
            if sim_val > cls_proto[ci]:
                cls_proto[ci] = sim_val
        max_canon = float(np.max(self._canon_vecs @ vec)) if len(self._canon_vecs) else 0.0

        sig = {
            "vec": vec,
            "class_probs": {cls: float(probs[i]) for i, cls in enumerate(self.classes)},
            "proto_sims": {cls: float(cls_proto[i]) for i, cls in enumerate(self.classes)},
            "p_ood": p_ood,
            "max_proto_cos": float(np.max(cls_proto)) if n_cls else 0.0,
            "max_canon_cos": max_canon,
        }
        self._last_sig_key = key
        self._last_sig = sig
        return sig
