"""Single-file binary bundle for the offline Jev decision router (``assistant.bin``).

Packs the complete set of pure-NumPy router artifacts into one aligned binary so
the release ships **one file** that the runtime can mmap with zero extraction:

  - ``embeddings.npy``   (int8 pruned token embeddings, mmap-friendly)
  - ``emb_scales.npy``   (float32 per-row dequantization scales)
  - ``router_weights.npz`` (2-layer MLP decision head + prototype centroids)
  - ``tokenizer.json``   (pruned ~55k Unigram vocabulary)
  - ``router_meta.json`` (target classes, sources, thresholds, stats)

Layout
------
::

    [ 8 bytes  ]  magic  b"JEVBIN01"
    [ 32 bytes ]  SHA-256 digest of everything that follows (offset 40 -> EOF)
    [ 4 bytes  ]  manifest JSON length M (little-endian u32)
    [ M bytes  ]  manifest JSON (UTF-8): {"names": {name: {"offset": o, "size": s}}}
    [ pad to 64-byte boundary ]
    [ payload 1 ] (64-byte aligned) ...
    [ pad to 64-byte boundary ]
    [ payload 2 ] ...

Every payload starts on a 64-byte boundary so ``np.memmap`` can attach directly
to the int8 embedding table (or any array) without a copy.

Used at **build time** by ``scripts/build_jev_router.py`` to produce the release
artifact and at **runtime** by ``asstant/farm_bot.py`` to load the whole engine
from a single path.  It can also *rewrite* the mutable sections
(``router_weights.npz`` + ``router_meta.json``) in place when the pure-NumPy
auto-refit fires — atomically, by rewriting the file with fresh payloads, while
the static embedding/scales/tokenizer sections are carried over untouched.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import struct
import tempfile
from pathlib import Path
from typing import Any

MAGIC = b"JEVBIN01"
_ALIGN = 64

# Static payloads: produced at build time, never mutated by the runtime refit.
STATIC_PAYLOADS = ("embeddings.npy", "emb_scales.npy", "tokenizer.json")
# Mutable payloads: the fitted decision head + its metadata, rewritable in place.
MUTABLE_PAYLOADS = ("router_weights.npz", "router_meta.json")

REQUIRED_PAYLOADS = STATIC_PAYLOADS + MUTABLE_PAYLOADS

# Optional compiled+encrypted knowledge payload (zlib'd dataset under Fernet,
# see ``asstant/bundle_crypto``); carried verbatim across refits.
try:
    from .bundle_crypto import DATASET_PAYLOAD
except ImportError:  # pragma: no cover - direct script execution fallback
    from bundle_crypto import DATASET_PAYLOAD  # type: ignore

OPTIONAL_PAYLOADS = (DATASET_PAYLOAD,)


def _pad_up(size: int, align: int = _ALIGN) -> int:
    return (size + align - 1) // align * align


def _checksum(data: bytes | bytearray) -> bytes:
    return hashlib.sha256(bytes(data)).digest()


def _layout_payloads(raw: dict[str, bytes], ordered: list[str], manifest_size: int) -> dict[str, int]:
    header_len = len(MAGIC) + 32 + 4 + manifest_size
    aligned_header = _pad_up(header_len)
    offsets: dict[str, int] = {}
    cursor = aligned_header
    for name in ordered:
        offsets[name] = cursor
        cursor += _pad_up(len(raw[name]))
    return offsets


def pack_bundle(payloads: dict[str, bytes | bytearray | Path], out_path: str | Path) -> None:
    """Write ``out_path`` from raw payload bytes (build time).

    All REQUIRED_PAYLOADS must be present; values may be ``bytes`` or a ``Path``.
    """
    raw: dict[str, bytes] = {}
    for name in REQUIRED_PAYLOADS:
        if name not in payloads:
            raise ValueError(f"pack_bundle: missing payload '{name}'")
        value = payloads[name]
        raw[name] = value.read_bytes() if isinstance(value, Path) else bytes(value)
    for name in OPTIONAL_PAYLOADS:
        if name in payloads:
            value = payloads[name]
            raw[name] = value.read_bytes() if isinstance(value, Path) else bytes(value)

    ordered = [n for n in REQUIRED_PAYLOADS if n in STATIC_PAYLOADS] + [
        n for n in REQUIRED_PAYLOADS if n in MUTABLE_PAYLOADS
    ] + [n for n in OPTIONAL_PAYLOADS if n in raw]

    # Iteratively fix the manifest size: the manifest encodes payload offsets that
    # in turn depend on the manifest length, so converge by re-estimating until
    # the emitted JSON size is stable (it settles within one or two passes).
    manifest: bytes = b""
    for _ in range(4):
        probe = json.dumps(
            {"names": {n: {"offset": 0, "size": len(raw[n])} for n in ordered}},
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        offsets = _layout_payloads(raw, ordered, len(probe))
        candidate = json.dumps(
            {"names": {n: {"offset": offsets[n], "size": len(raw[n])} for n in ordered}},
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        if len(candidate) == len(manifest):
            manifest = candidate
            break
        manifest = candidate
    final_offsets = _layout_payloads(raw, ordered, len(manifest))

    out = bytearray()
    out += MAGIC
    out += b"\x00" * 32  # checksum placeholder, patched below
    out += struct.pack("<I", len(manifest))
    out += manifest
    while len(out) < _pad_up(len(MAGIC) + 32 + 4 + len(manifest)):
        out += b"\x00"
    for name in ordered:
        out += raw[name]
        while len(out) - final_offsets[name] < _pad_up(len(raw[name])):
            out += b"\x00"

    out[8:40] = _checksum(out[40:])
    _atomic_write(out_path, bytes(out))


def parse_bundle(data: bytes, source: str = "<memory>") -> dict[str, dict[str, int]]:
    """Parse the bundle header from an in-memory copy and verify the SHA-256.

    Returns the payload specs ``{name: {"offset", "size"}}``.  Offsets are
    absolute file offsets (the header is 40 bytes, payloads start after the
    64-byte-aligned header block).
    """
    if len(data) < len(MAGIC) + 32 + 4:
        raise ValueError(f"{source} too small to be a JEVBIN01 bundle")
    magic = data[: len(MAGIC)]
    if magic != MAGIC:
        raise ValueError(f"{source} is not a JEVBIN01 bundle (bad magic {magic!r})")
    stored_checksum = data[8:40]
    (manifest_len,) = struct.unpack("<I", data[40:44])
    if manifest_len > len(data) - 44:
        raise ValueError(f"{source} manifest length exceeds file size")
    manifest = json.loads(data[44 : 44 + manifest_len].decode("utf-8"))
    names = manifest["names"]
    missing = set(REQUIRED_PAYLOADS) - set(names)
    if missing:
        raise ValueError(f"{source} manifest is missing payloads: {sorted(missing)}")
    extras = set(names) - set(REQUIRED_PAYLOADS) - set(OPTIONAL_PAYLOADS)
    if extras:
        raise ValueError(f"{source} manifest has unknown payloads: {sorted(extras)}")
    body = data[40:]
    if _checksum(body) != stored_checksum:
        raise ValueError(f"{source} checksum mismatch (bundle is corrupt)")
    return names


def read_manifest(path: str | Path) -> dict[str, dict[str, int]]:
    """Parse the bundle header, verify the SHA-256 checksum, return payload specs."""
    p = Path(path)
    with p.open("rb") as fh:
        data = fh.read()
    return parse_bundle(data, str(p))


def extract_payload(data: bytes, specs: dict[str, dict[str, int]], name: str) -> bytes:
    """Slice one payload out of an in-memory bundle copy (offsets are absolute)."""
    if name not in specs:
        raise KeyError(f"payload '{name}' not found in bundle")
    spec = specs[name]
    return bytes(data[spec["offset"] : spec["offset"] + spec["size"]])


def mmap_array(path: str | Path, specs: dict[str, dict[str, int]], name: str, dtype) -> Any:
    """Zero-copy read-only ``np.memmap`` view of a 64-byte-aligned payload.

    ``specs`` must come from ``parse_bundle`` / ``read_manifest`` so the
    checksum is verified exactly once; the payload bytes themselves are
    attached without extraction (runtime hot path, ~0 bytes of own RAM).
    """
    import numpy as np

    spec = specs[name]
    array = np.memmap(str(path), dtype=dtype, mode="r", offset=spec["offset"])
    return array[: spec["size"] // np.dtype(dtype).itemsize]


def read_payload(path: str | Path, name: str) -> bytes:
    """Read a named payload out of the bundle."""
    specs = read_manifest(path)
    if name not in specs:
        raise KeyError(f"payload '{name}' not found in bundle")
    spec = specs[name]
    with open(path, "rb") as fh:
        fh.seek(spec["offset"])
        return fh.read(spec["size"])


def load_arrays(path: str | Path) -> dict[str, Any]:
    """Load every payload in-memory (build/tests only, not the runtime hot path)."""
    import numpy as np

    out: dict[str, Any] = {
        "embeddings": np.frombuffer(read_payload(path, "embeddings.npy"), dtype=np.int8),
        "scales": np.frombuffer(read_payload(path, "emb_scales.npy"), dtype=np.float32),
        "tokenizer": json.loads(read_payload(path, "tokenizer.json").decode("utf-8")),
        "meta": json.loads(read_payload(path, "router_meta.json").decode("utf-8")),
    }
    with np.load(io.BytesIO(read_payload(path, "router_weights.npz"))) as head:
        out["weights"] = {k: np.array(head[k]) for k in head.files}
    return out


def replace_payloads(
    path: str | Path,
    replacements: dict[str, bytes | bytearray],
    *,
    allow_optional: bool = False,
) -> None:
    """Atomically replace mutable payloads inside an existing bundle (runtime refit).

    Carries the immutable static payloads across, splices in the new bytes for
    the mutable payloads, recomputes the manifest + SHA-256, and writes the file
    atomically.  The large static embedding table is never re-quantized here.

    ``allow_optional=True`` additionally permits replacing an optional payload
    such as ``dataset.enc`` (used by the Step-3 dataset rebuild).  Static
    payloads remain immutable in every case.
    """
    p = Path(path)
    with p.open("rb") as fh:
        data = fh.read()
    specs = parse_bundle(data, str(p))
    static = {n: extract_payload(data, specs, n) for n in STATIC_PAYLOADS}
    # Carry the current mutable head across too; a dataset-only rebuild must not
    # require the caller to re-supply router_weights.npz / router_meta.json.
    for name in MUTABLE_PAYLOADS:
        if name in specs:
            static[name] = extract_payload(data, specs, name)
    # Carry the optional encrypted knowledge payload across, untouched.
    for name in OPTIONAL_PAYLOADS:
        if name in specs:
            static[name] = extract_payload(data, specs, name)
    for name, value in replacements.items():
        if name not in MUTABLE_PAYLOADS and not (allow_optional and name in OPTIONAL_PAYLOADS):
            raise ValueError(f"replace_payloads: '{name}' is not a mutable payload")
        static[name] = bytes(value)
    pack_bundle(static, p)


def _atomic_write(out_path: str | Path, data: bytes) -> None:
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(p.parent), prefix=f".{p.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, p)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
