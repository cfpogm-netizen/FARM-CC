"""Encryption of the compiled assistant dataset payload inside ``assistant.bin``.

The build (``scripts/build_jev_router.py``) compiles ``dataset/`` (config, tools,
responds, reports — active languages only) into one JSON document, zlib-compresses
it, and Fernet-encrypts it under the app key below.  The blob is stored as the
optional ``dataset.enc`` payload of the JEVBIN01 bundle; at runtime
``asstant/farm_bot.py`` decrypts it back into the in-memory knowledge structure,
so the release carries **no plain-text knowledge files**.

The key is embedded in the app (Notepad-hardening of the dataset, not a
per-user DRM): anyone who extracts the key from the binary can decrypt the
payload — the point is that end users cannot read or re-edit the dataset in
place and re-pack a valid SHA-256 checksummed bundle.

If ``cryptography`` is unavailable (dev environments without it installed),
the payload degrades to a zlib-only "ADSV1" blob: still compiled & compressed,
but unencrypted — flagged by :func:`is_encrypted`.
"""
from __future__ import annotations

import json
import zlib
from typing import Any

#: Fernet application key for the assistant dataset payload.
APP_KEY = b"px4qGqLKFRGGsLgGjOjDnDRzvepy-UZgMAIJx-XYQzA="

#: Magic prefix of the pre-encryption payload stream.
_STREAM_MAGIC = b"ADSV1"

#: Bundle payload name holding the encrypted dataset.
DATASET_PAYLOAD = "dataset.enc"


def _fernet():
    from cryptography.fernet import Fernet

    return Fernet(APP_KEY)


def encrypt_dataset(data: dict[str, Any]) -> bytes:
    """Compile -> zlib -> Fernet.  Returns the raw ``dataset.enc`` payload bytes."""
    stream = _STREAM_MAGIC + zlib.compress(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), 6
    )
    try:
        return _fernet().encrypt(stream)
    except ImportError:  # pragma: no cover - dev fallback without cryptography
        return stream


def decrypt_dataset(blob: bytes) -> dict[str, Any]:
    """Inverse of :func:`encrypt_dataset` (accepts encrypted and dev-fallback blobs)."""
    if blob[: len(_STREAM_MAGIC)] == _STREAM_MAGIC:  # unencrypted dev fallback
        plain = bytes(blob)
    else:
        plain = _fernet().decrypt(bytes(blob))
    if plain[: len(_STREAM_MAGIC)] != _STREAM_MAGIC:
        raise ValueError("dataset.enc payload has an unknown format")
    return json.loads(zlib.decompress(plain[len(_STREAM_MAGIC) :]).decode("utf-8"))


def is_encrypted(blob: bytes) -> bool:
    """True when the blob is a Fernet token (not the unencrypted dev fallback)."""
    return blob[: len(_STREAM_MAGIC)] != _STREAM_MAGIC
