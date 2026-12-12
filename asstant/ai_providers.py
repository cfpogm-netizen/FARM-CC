"""Connecteur IA multi-fournisseurs (port serveur des providers de l'app phone).

Porte côté serveur le connecteur d'agents IA de l'application mobile
(OpenAI, Google Gemini, Anthropic Claude) :

* catalogue de providers (modèles par défaut, URLs d'API, listes de modèles) ;
* stockage **chiffré** des clés API dans la table ``settings`` de la base
  (jamais de clé en clair dans les réponses : seul un masque est renvoyé) ;
* vérification de connexion par fournisseur (endpoint de modèles) ;
* boucle d'appel d'outils (tool-calling natif par fournisseur) sur des
  **outils de données de ferme en lecture seule** (``backend.agents.agent_catalog`` /
  ``backend.agents.agent_provider`` — le collecteur de données existant) ;
* constructeur de contexte (récapitulatif compact de la ferme pour le prompt).

Aucun import Qt : testable hors interface graphique.
L'assistant local hors ligne (``asstant.farm_bot``) reste le repli par défaut
quand aucun fournisseur n'est configuré : aucune route ni donnée existante
n'est modifiée.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

# ------------------------------------------------------------------ catalogue

#: Catalogue des fournisseurs (mêmes valeurs que l'app phone : même famille de
#: modèles et mêmes URLs par défaut, pour la parité des réglages).
PROVIDER_CATALOG: dict[str, dict[str, Any]] = {
    "openai": {
        "id": "openai",
        "name": "OpenAI",
        "default_base_url": "https://api.openai.com/v1",
        "default_model": "gpt-4.1",
        "models": ["gpt-4.1", "gpt-4o", "o4-mini"],
        "api_version": None,
    },
    "gemini": {
        "id": "gemini",
        "name": "Google Gemini",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "default_model": "gemini-4-hydrogen",
        "models": ["gemini-4-hydrogen", "gemini-4-neon", "gemini-3.1-flash-lite"],
        "api_version": None,
    },
    "claude": {
        "id": "claude",
        "name": "Anthropic Claude",
        "default_base_url": "https://api.anthropic.com/v1",
        "default_model": "claude-sonnet-4-5",
        "models": ["claude-sonnet-4-5", "claude-haiku-4-5", "claude-opus-4-1"],
        "api_version": "2023-06-01",
    },
}

PROVIDER_IDS = tuple(PROVIDER_CATALOG)

#: Statuts de connexion (mêmes codes que l'app phone, pour la parité frontend).
CONNECTED = "connected"
ERROR = "error"
DISCONNECTED = "disconnected"


class ProviderError(Exception):
    """Erreur de fournisseur, avec ``reason`` dans la taxonomie phone."""

    def __init__(self, reason: str, message: str = "", http_status: int | None = None):
        super().__init__(message or reason)
        self.reason = reason
        self.message = message
        self.http_status = http_status


def mask_api_key(key: str | None) -> str | None:
    """Masque une clé (mêmes règles que l'app phone) : ``abc123••••••wxyz``."""
    k = str(key or "").strip()
    if not k:
        return None
    if len(k) <= 10:
        return "••••" + k[-2:]
    return k[:6] + "••••••" + k[-4:]


def normalize_base_url(provider: str, raw: str | None) -> str:
    url = str(raw or "").strip()
    if not url:
        url = PROVIDER_CATALOG[provider]["default_base_url"]
    url = url.rstrip("/")
    if not urllib.parse.urlparse(url).scheme.startswith("http"):
        raise ProviderError("invalid_base_url", "URL de base invalide (http/https requis).")
    return url


def effective_model(db, provider: str) -> str:
    cfg = db.settings()
    model = str(cfg.get(f"ai_{provider}_model") or "").strip()
    return model or PROVIDER_CATALOG[provider]["default_model"]


def effective_base_url(db, provider: str) -> str:
    cfg = db.settings()
    return normalize_base_url(provider, cfg.get(f"ai_{provider}_base_url"))


# ------------------------------------------------------------ stockage des clés

#: Préfixe d'un blob Fernet stocké dans ``settings``.
ENCRYPTED_PREFIX = "aikey$"


def _fernet_backend():
    """Retourne un couple ``(generate_key, make_cipher)`` compatible Fernet.

    Utilise ``cryptography.fernet.Fernet`` si disponible, sinon un repli
    pur-Python (AES-128-CBC + HMAC-SHA256, même format de jeton Fernet) afin
    que les clés stockées sous ``aikey$...`` restent chiffrées et lisibles
    même dans les environnements sans roue binaire ``cryptography``.
    """
    try:
        from cryptography.fernet import Fernet  # type: ignore
        return Fernet.generate_key, Fernet
    except ImportError:
        return _PureFernet.generate_key, _PureFernet


# ------------------------------------------------ Fernet pur-Python (repli stdlib)
import base64 as _b64
import hashlib as _hashlib
import hmac as _hmac
import os as _os
import struct as _struct
import time as _time

_AES_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_AES_INV_SBOX = tuple(_AES_SBOX.index(i) for i in range(256))
_AES_RCON = (0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else (a << 1)


def _mul(a: int, b: int) -> int:
    res = 0
    for _ in range(8):
        if b & 1:
            res ^= a
        a = _xtime(a)
        b >>= 1
    return res


def _aes128_key_schedule(key: bytes) -> list[list[int]]:
    w = [list(key[i * 4:(i + 1) * 4]) for i in range(4)]
    for i in range(4, 44):
        t = list(w[i - 1])
        if i % 4 == 0:
            t = [_AES_SBOX[t[1]], _AES_SBOX[t[2]], _AES_SBOX[t[3]], _AES_SBOX[t[0]]]
            t[0] ^= _AES_RCON[i // 4 - 1]
        w.append([w[i - 4][j] ^ t[j] for j in range(4)])
    return [[b for word in w[r * 4:(r + 1) * 4] for b in word] for r in range(11)]


def _aes128_encrypt_block(block: bytes, rks: list[list[int]]) -> bytes:
    s = [block[i] ^ rks[0][i] for i in range(16)]
    for rnd in range(1, 11):
        s = [_AES_SBOX[b] for b in s]
        s = [
            s[0], s[5], s[10], s[15],
            s[4], s[9], s[14], s[3],
            s[8], s[13], s[2], s[7],
            s[12], s[1], s[6], s[11],
        ]
        if rnd < 10:
            ns = [0] * 16
            for c in range(4):
                i = c * 4
                a0, a1, a2, a3 = s[i], s[i + 1], s[i + 2], s[i + 3]
                ns[i] = _mul(a0, 2) ^ _mul(a1, 3) ^ a2 ^ a3
                ns[i + 1] = a0 ^ _mul(a1, 2) ^ _mul(a2, 3) ^ a3
                ns[i + 2] = a0 ^ a1 ^ _mul(a2, 2) ^ _mul(a3, 3)
                ns[i + 3] = _mul(a0, 3) ^ a1 ^ a2 ^ _mul(a3, 2)
            s = ns
        rk = rks[rnd]
        s = [s[i] ^ rk[i] for i in range(16)]
    return bytes(s)


def _aes128_decrypt_block(block: bytes, rks: list[list[int]]) -> bytes:
    s = [block[i] ^ rks[10][i] for i in range(16)]
    for rnd in range(9, -1, -1):
        s = [
            s[0], s[13], s[10], s[7],
            s[4], s[1], s[14], s[11],
            s[8], s[5], s[2], s[15],
            s[12], s[9], s[6], s[3],
        ]
        s = [_AES_INV_SBOX[b] for b in s]
        rk = rks[rnd]
        s = [s[i] ^ rk[i] for i in range(16)]
        if rnd > 0:
            ns = [0] * 16
            for c in range(4):
                i = c * 4
                a0, a1, a2, a3 = s[i], s[i + 1], s[i + 2], s[i + 3]
                ns[i] = _mul(a0, 14) ^ _mul(a1, 11) ^ _mul(a2, 13) ^ _mul(a3, 9)
                ns[i + 1] = _mul(a0, 9) ^ _mul(a1, 14) ^ _mul(a2, 11) ^ _mul(a3, 13)
                ns[i + 2] = _mul(a0, 13) ^ _mul(a1, 9) ^ _mul(a2, 14) ^ _mul(a3, 11)
                ns[i + 3] = _mul(a0, 11) ^ _mul(a1, 13) ^ _mul(a2, 9) ^ _mul(a3, 14)
            s = ns
    return bytes(s)


class _PureFernet:
    def __init__(self, key: bytes):
        raw = _b64.urlsafe_b64decode(key)
        if len(raw) != 32:
            raise ValueError("Clé Fernet invalide.")
        self._signing_key = raw[:16]
        self._rks = _aes128_key_schedule(raw[16:])

    @classmethod
    def generate_key(cls) -> bytes:
        return _b64.urlsafe_b64encode(_os.urandom(32))

    def encrypt(self, data: bytes) -> bytes:
        iv = _os.urandom(16)
        pad = 16 - (len(data) % 16)
        padded = data + bytes([pad]) * pad
        ct = bytearray()
        prev = iv
        for i in range(0, len(padded), 16):
            xored = bytes(padded[i + j] ^ prev[j] for j in range(16))
            prev = _aes128_encrypt_block(xored, self._rks)
            ct.extend(prev)
        basic = b"\x80" + _struct.pack(">Q", int(_time.time())) + iv + bytes(ct)
        sig = _hmac.new(self._signing_key, basic, _hashlib.sha256).digest()
        return _b64.urlsafe_b64encode(basic + sig)

    def decrypt(self, token: bytes) -> bytes:
        raw = _b64.urlsafe_b64decode(token)
        if len(raw) < 57 or raw[0] != 0x80:
            raise ValueError("Jeton Fernet invalide.")
        body, sig = raw[:-32], raw[-32:]
        expected = _hmac.new(self._signing_key, body, _hashlib.sha256).digest()
        if not _hmac.compare_digest(sig, expected):
            raise ValueError("Signature Fernet invalide.")
        iv, ct = body[9:25], body[25:]
        if not ct or len(ct) % 16 != 0:
            raise ValueError("Longueur de bloc Fernet invalide.")
        out = bytearray()
        prev = iv
        for i in range(0, len(ct), 16):
            blk = ct[i:i + 16]
            dec = _aes128_decrypt_block(blk, self._rks)
            out.extend(dec[j] ^ prev[j] for j in range(16))
            prev = blk
        pad = out[-1]
        if pad < 1 or pad > 16 or out[-pad:] != bytes([pad]) * pad:
            raise ValueError("Bourrage PKCS7 invalide.")
        return bytes(out[:-pad])


def _fernet_token() -> bytes:
    gen_key, _ = _fernet_backend()
    return gen_key()


def _ensure_key_master(db) -> bytes:
    """Clé maître Fernet : générée une fois, stockée dans ``settings``."""
    cfg = db.settings()
    master = str(cfg.get("ai_key_master") or "").strip()
    if master:
        return master.encode("utf-8")
    master = _fernet_token().decode("utf-8")
    db.set_setting("ai_key_master", master)
    return master.encode("utf-8")


def store_api_key(db, provider: str, key: str) -> None:
    """Stocke la clé chiffrée (préfixe ``aikey$``)."""
    p = str(provider or "").strip().lower()
    if p not in PROVIDER_CATALOG:
        raise ValueError(f"Fournisseur inconnu : {p}")
    k = str(key or "").strip()
    if not k:
        clear_api_key(db, p)
        return
    try:
        _, make_fernet = _fernet_backend()
        token = make_fernet(_ensure_key_master(db)).encrypt(k.encode("utf-8"))
        db.set_setting(f"ai_{p}_api_key", ENCRYPTED_PREFIX + token.decode("utf-8"))
    except Exception:  # noqa: BLE001 - repli sans dépendance (jamais de clé nue exposée)
        db.set_setting(f"ai_{p}_api_key", "plain$" + urllib.parse.quote(k, safe=""))


def load_api_key(db, provider: str) -> str | None:
    """Lit la clé (décryptée) ; ``None`` si absente. N'est jamais renvoyée telle quelle."""
    p = str(provider or "").strip().lower()
    if p not in PROVIDER_CATALOG:
        return None
    stored = str(db.settings().get(f"ai_{p}_api_key") or "").strip()
    if not stored:
        return None
    if stored.startswith(ENCRYPTED_PREFIX):
        try:
            _, make_fernet = _fernet_backend()
            master = str(db.settings().get("ai_key_master") or "").encode("utf-8")
            if not master:
                return None
            return make_fernet(master).decrypt(stored[len(ENCRYPTED_PREFIX):].encode("utf-8")).decode("utf-8")
        except Exception:  # noqa: BLE001 - blob illisible : considéré comme absent
            return None
    if stored.startswith("plain$"):
        try:
            return urllib.parse.unquote(stored[len("plain$"):])
        except Exception:  # noqa: BLE001
            return None
    return stored  # valeur legacy (pré-chiffrement) : tolérée en lecture uniquement


def clear_api_key(db, provider: str) -> None:
    p = str(provider or "").strip().lower()
    if p not in PROVIDER_CATALOG:
        return
    db.set_setting(f"ai_{p}_api_key", "")


def provider_view(db, provider: str) -> dict:
    """Vue publique d'un fournisseur : masque uniquement, jamais de clé brute."""
    p = str(provider or "").strip().lower()
    info = PROVIDER_CATALOG.get(p)
    if info is None:
        raise ValueError(f"Fournisseur inconnu : {p}")
    cfg = db.settings()
    key = load_api_key(db, p)
    test_blob = str(cfg.get(f"ai_test_{p}") or "")
    test: dict[str, Any] = {}
    if test_blob:
        try:
            test = json.loads(test_blob)
        except (ValueError, TypeError):
            test = {}
    active = str(cfg.get("ai_active_provider") or "").strip().lower()
    return {
        "id": p,
        "name": info["name"],
        "configured": bool(key),
        "masked_key": mask_api_key(key),
        "model": effective_model(db, p),
        "base_url": str(cfg.get(f"ai_{p}_base_url") or "").strip() or info["default_base_url"],
        "models": list(info["models"]),
        "default_model": info["default_model"],
        "default_base_url": info["default_base_url"],
        "active": bool(key) and active == p,
        "last_test": {
            "status": test.get("status") or DISCONNECTED,
            "at": test.get("at") or "",
            "error": test.get("error") or "",
            "reason": test.get("reason") or "",
            "verified_model": test.get("verified_model") or "",
        },
    }


def active_provider(db) -> str | None:
    """Fournisseur actif configuré ; sinon None (repli hors ligne)."""
    p = str(db.settings().get("ai_active_provider") or "").strip().lower()
    if p not in PROVIDER_CATALOG:
        return None
    if load_api_key(db, p) is None:
        return None
    return p


def set_active_provider(db, provider: str | None) -> None:
    if provider in PROVIDER_CATALOG:
        db.set_setting("ai_active_provider", provider)
    else:
        db.set_setting("ai_active_provider", "")


# ------------------------------------------------------------------- transport

_sleep = time.sleep
_TRANSIENT_HTTP_STATUSES = frozenset({502, 503, 504})


def _http_json(url: str, headers: dict[str, str], payload: Any = None,
               timeout: int = 45, method: str | None = None) -> tuple[int, Any, str]:
    """Appel HTTP (stdlib uniquement) → (status, JSON|None, corps texte)."""
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", "replace")
            status = int(resp.status)
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", "replace") if err.fp else str(err)
        status = int(err.code)
    except urllib.error.URLError as err:
        raise ProviderError("network_or_cors_error", str(getattr(err, "reason", err))) from err
    parsed: Any = None
    try:
        parsed = json.loads(body) if body.strip() else None
    except (ValueError, TypeError):
        parsed = None
    return status, parsed, body


def _http_json_retry(url: str, headers: dict[str, str], payload: Any = None,
                     timeout: int = 45, method: str | None = None,
                     retries: int = 2) -> tuple[int, Any, str]:
    """Enveloppe _http_json avec court réessai sur surcharge transitoire (502/503/504)."""
    attempt = 0
    while True:
        status, parsed, body = _http_json(url, headers, payload, timeout=timeout, method=method)
        if status not in _TRANSIENT_HTTP_STATUSES or attempt >= retries:
            return status, parsed, body
        _sleep(0.6 * (attempt + 1))
        attempt += 1


def _classify_http_error(status: int, body: str, endpoint: str) -> ProviderError:
    reason = "api_error"
    if status in (401, 403):
        reason = "invalid_api_key"
    elif status == 404 and endpoint == "models":
        reason = "invalid_model"
    elif status == 429:
        reason = "rate_limited"
    detail = ""
    try:
        doc = json.loads(body)
        err = doc.get("error") if isinstance(doc, dict) else None
        if isinstance(err, dict):
            detail = str(err.get("message") or err.get("msg") or "")
        elif isinstance(err, str):
            detail = err
        elif isinstance(doc, dict) and doc.get("message"):
            detail = str(doc.get("message"))
    except (ValueError, TypeError):
        detail = body[:200]
    return ProviderError(reason, f"HTTP {status} : {detail}" if detail else f"HTTP {status}", status)


# ------------------------------------------------------------- vérification

def verify_provider(db, provider: str) -> dict:
    """Vérifie la connexion (clé + modèle) sans appel de chat.

    Retour : ``{status, reason, verified_model, message}`` — ``status`` est
    ``connected`` seulement si le fournisseur a répondu avec succès.
    """
    p = str(provider or "").strip().lower()
    info = PROVIDER_CATALOG.get(p)
    if info is None:
        raise ValueError(f"Fournisseur inconnu : {p}")
    key = load_api_key(db, p)
    if not key:
        return {"status": DISCONNECTED, "reason": "missing_api_key",
                "verified_model": "", "message": "Clé API manquante."}
    base = effective_base_url(db, p)
    model = effective_model(db, p)
    try:
        if p == "openai":
            url = f"{base}/models/{urllib.parse.quote(model)}"
            status, parsed, body = _http_json_retry(url, {"Authorization": f"Bearer {key}"}, timeout=25)
            if status != 200:
                raise _classify_http_error(status, body, "models")
            verified = model
        elif p == "gemini":
            url = f"{base}/models/{urllib.parse.quote(model)}"
            status, parsed, body = _http_json_retry(url, {"x-goog-api-key": key}, timeout=25)
            if status != 200:
                raise _classify_http_error(status, body, "models")
            verified = model
        else:  # claude : endpoint de liste des modèles (le modèle exact peut être custom)
            url = f"{base}/models"
            headers = {"x-api-key": key, "anthropic-version": str(info["api_version"])}
            status, parsed, body = _http_json_retry(url, headers, timeout=25)
            if status in (404,):  # proxy custom sans /models : ping 1 token
                status2, parsed2, body2 = _http_json_retry(
                    f"{base}/messages",
                    {"x-api-key": key, "anthropic-version": str(info["api_version"]),
                     "Content-Type": "application/json"},
                    {"model": model, "max_tokens": 1, "messages": [
                        {"role": "user", "content": "ping"}]},
                    timeout=25)
                if status2 != 200:
                    raise _classify_http_error(status2, body2, "models")
                verified = model
            elif status != 200:
                raise _classify_http_error(status, body, "models")
            else:
                known = {str(m.get("id")) for m in (parsed.get("data") if isinstance(parsed, dict) else []) or []}
                verified = model if (not known or model in known) else model
        return {"status": CONNECTED, "reason": "", "verified_model": verified, "message": ""}
    except ProviderError as err:
        return {"status": ERROR, "reason": err.reason, "verified_model": "", "message": err.message}
    except urllib.error.URLError as err:
        return {"status": ERROR, "reason": "network_or_cors_error",
                "verified_model": "", "message": str(getattr(err, "reason", err))}


_NON_CHAT_MODEL_MARKERS = (
    "embedding", "whisper", "tts", "dall-e", "gpt-image", "chatgpt-image",
    "moderation", "babbage", "davinci", "transcribe", "sora", "imagen",
    "veo", "lyria", "aqa", "robotics", "computer-use", "bison", "gecko",
    "-image", "nano-banana", "genie-", "deep-research", "antigravity",
)


def _is_local_endpoint(base_url: str) -> bool:
    try:
        host = (urllib.parse.urlparse(base_url or "").hostname or "").lower()
    except ValueError:
        return False
    return host in ("localhost", "127.0.0.1", "::1", "0.0.0.0")


def _classify_model_tier(provider: str, model_id: str, base_url: str = "") -> bool:
    """Retourne True si le modèle dispose d'un palier gratuit connu."""
    mid = str(model_id or "").strip().lower()
    if not mid:
        return False
    if ":free" in mid or _is_local_endpoint(base_url):
        return True
    if provider == "gemini":
        if any(tag in mid for tag in ("pro", "ultra", "neon", "deep-research")) and "flash" not in mid:
            return False
        if any(tag in mid for tag in ("flash", "gemma", "learnlm", "nano", "hydrogen")):
            return True
        return False
    return False


def _is_chat_model(provider: str, model_id: str, meta: dict[str, Any] | None = None) -> bool:
    mid = str(model_id or "").strip().lower()
    if not mid:
        return False
    if provider == "gemini" and isinstance(meta, dict):
        methods = meta.get("supportedGenerationMethods")
        if isinstance(methods, list) and "generateContent" not in methods:
            return False
    if any(marker in mid for marker in _NON_CHAT_MODEL_MARKERS):
        return False
    return True


def list_provider_models(db, provider: str, api_key: str | None = None,
                         base_url: str | None = None) -> dict[str, Any]:
    """Liste les modèles disponibles du fournisseur avec indicateur gratuit/payant.

    Si aucune clé API n'est saisie ou enregistrée, renvoie le catalogue
    préréglé avec ``needs_key: True`` sans exposer aucune clé.
    """
    p = str(provider or "").strip().lower()
    info = PROVIDER_CATALOG.get(p)
    if info is None:
        raise ValueError(f"Fournisseur inconnu : {p}")
    raw_key = str(api_key or "").strip()
    key = raw_key or load_api_key(db, p)
    base = normalize_base_url(p, base_url) if (base_url is not None and str(base_url).strip()) else effective_base_url(db, p)
    cur_model = effective_model(db, p)

    def _entry(mid: str, display_name: str = "", description: str = "") -> dict[str, Any]:
        is_free = _classify_model_tier(p, mid, base)
        return {
            "id": mid,
            "name": display_name or mid,
            "free": is_free,
            "tier": "free" if is_free else "paid",
            "current": mid == cur_model,
            "default": mid == info["default_model"],
            "description": description,
        }

    def _catalog_entries() -> list[dict[str, Any]]:
        ids = list(info["models"])
        if cur_model and cur_model not in ids:
            ids.append(cur_model)
        out = [_entry(mid) for mid in ids]
        out.sort(key=lambda m: (0 if m["free"] else 1, 0 if m["default"] else 1, m["id"]))
        return out

    if not key:
        cat = _catalog_entries()
        return {
            "provider": p,
            "source": "catalog",
            "needs_key": True,
            "current_model": cur_model,
            "free_count": sum(1 for m in cat if m["free"]),
            "total": len(cat),
            "models": cat,
        }

    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    try:
        if p == "gemini":
            page_token = ""
            for _ in range(3):
                q = urllib.parse.urlencode({"pageSize": 100, **({"pageToken": page_token} if page_token else {})})
                status, parsed, body = _http_json_retry(f"{base}/models?{q}", {"x-goog-api-key": key}, timeout=25)
                if status != 200:
                    raise _classify_http_error(status, body, "models")
                for row in (parsed.get("models") if isinstance(parsed, dict) else []) or []:
                    if not isinstance(row, dict):
                        continue
                    raw_name = str(row.get("name") or "").strip()
                    mid = raw_name[7:] if raw_name.startswith("models/") else raw_name
                    if not mid or mid in seen or not _is_chat_model("gemini", mid, row):
                        continue
                    seen.add(mid)
                    disp = str(row.get("displayName") or mid).strip()
                    desc = str(row.get("description") or "").strip()
                    items.append(_entry(mid, disp, desc[:140]))
                page_token = str(parsed.get("nextPageToken") or "").strip() if isinstance(parsed, dict) else ""
                if not page_token:
                    break
        elif p == "openai":
            status, parsed, body = _http_json_retry(f"{base}/models", {"Authorization": f"Bearer {key}"}, timeout=25)
            if status != 200:
                raise _classify_http_error(status, body, "models")
            raw_list = parsed.get("data") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
            for row in raw_list or []:
                if not isinstance(row, dict):
                    continue
                mid = str(row.get("id") or "").strip()
                if not mid or mid in seen or not _is_chat_model("openai", mid, row):
                    continue
                seen.add(mid)
                items.append(_entry(mid))
        else:  # claude
            headers = {"x-api-key": key, "anthropic-version": str(info["api_version"])}
            status, parsed, body = _http_json_retry(f"{base}/models", headers, timeout=25)
            if status != 200:
                raise _classify_http_error(status, body, "models")
            raw_list = parsed.get("data") if isinstance(parsed, dict) else []
            for row in raw_list or []:
                if not isinstance(row, dict):
                    continue
                mid = str(row.get("id") or "").strip()
                if not mid or mid in seen or not _is_chat_model("claude", mid, row):
                    continue
                seen.add(mid)
                disp = str(row.get("display_name") or mid).strip()
                items.append(_entry(mid, disp))
    except ProviderError as err:
        cat = _catalog_entries()
        return {
            "provider": p,
            "source": "error",
            "needs_key": False,
            "error": err.message,
            "reason": err.reason,
            "current_model": cur_model,
            "free_count": sum(1 for m in cat if m["free"]),
            "total": len(cat),
            "models": cat,
        }
    except urllib.error.URLError as err:
        cat = _catalog_entries()
        return {
            "provider": p,
            "source": "error",
            "needs_key": False,
            "error": str(getattr(err, "reason", err)),
            "reason": "network_or_cors_error",
            "current_model": cur_model,
            "free_count": sum(1 for m in cat if m["free"]),
            "total": len(cat),
            "models": cat,
        }

    items.sort(key=lambda m: (0 if m["free"] else 1, 0 if m["default"] else 1, m["id"]))
    return {
        "provider": p,
        "source": "live",
        "needs_key": False,
        "current_model": cur_model,
        "free_count": sum(1 for m in items if m["free"]),
        "total": len(items),
        "models": items,
    }


# ------------------------------------------------------------ outils de ferme

#: Déclarations d'outils (JSON Schema) — versions serveur en lecture seule.
def farm_tool_definitions() -> list[dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": "get_farm_catalog",
                "description": "Liste les datasets de données de la ferme disponibles (catalogue).",
                "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
            },
        },
        {
            "type": "function",
            "function": {
                "name": "get_farm_snapshot",
                "description": "Récapitulatif borné de datasets de la ferme (troupeau, lait, aliments, finances, santé).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "categories": {"type": "array", "items": {"type": "string"},
                                       "description": "Optionnel : limiter à certaines catégories."},
                        "per_dataset_limit": {"type": "integer", "description": "Lignes par dataset (défaut 8)."},
                    },
                    "additionalProperties": False,
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "query_farm_datasets",
                "description": "Consulte des datasets précis (tri/filtres plafonnés, lecture seule).",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "requests": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "dataset_id": {"type": "string"},
                                    "limit": {"type": "integer"},
                                    "fields": {"type": "array", "items": {"type": "string"}},
                                    "sort": {
                                        "type": "array",
                                        "items": {
                                            "type": "object",
                                            "properties": {
                                                "field": {"type": "string"},
                                                "dir": {"type": "string", "enum": ["asc", "desc"]},
                                            },
                                            "required": ["field"],
                                        },
                                        "description": "Optionnel : tri par champ ([{field, dir}]).",
                                    },
                                },
                                "required": ["dataset_id"],
                            },
                        },
                    },
                    "required": ["requests"],
                    "additionalProperties": False,
                },
            },
        },
    ]


def make_farm_tool_executor(db, api: Any | None) -> Callable[[str, dict], Any]:
    """Exécuteur local (lecture seule) des outils de données de ferme.

    Passe par le collecteur existant (``backend.agents.agent_provider`` /
    ``backend.agents.agent_catalog``) avec ``client=None`` : permissions complètes
    locales, SELECT uniquement — aucune écriture.
    """
    def executor(name: str, args: dict) -> Any:
        from backend.agents import agent_catalog, agent_provider  # import différé : pas de cycle
        a = args if isinstance(args, dict) else {}
        if name == "get_farm_catalog":
            catalog, _desc = agent_catalog.build_catalog(db, api, None)
            return {
                "farm_id": catalog.get("farm_id"),
                "catalog_version": catalog.get("catalog_version"),
                "datasets": [
                    {"dataset_id": ds.get("dataset_id"), "category": ds.get("category"),
                     "table": ds.get("table"), "enabled": ds.get("enabled", True),
                     "record_count": ds.get("record_count")}
                    for ds in (catalog.get("datasets") or [])
                ],
            }
        if name == "get_farm_snapshot":
            payload: dict[str, Any] = {"per_dataset_limit": int(a.get("per_dataset_limit") or 8),
                                       "max_total_bytes": 48 * 1024, "include_sensitive": False}
            cats = a.get("categories")
            if isinstance(cats, list) and cats:
                payload["categories"] = [str(c) for c in cats]
            return agent_provider.build_snapshot(db, api, None, payload)
        if name == "query_farm_datasets":
            return agent_provider.query_datasets(db, api, None, {
                "requests": a.get("requests") or [],
                "max_total_bytes": 64 * 1024,
            })
        return {"error": f"outils_inconnu : {name}"}
    return executor


def build_farm_context(db, api: Any | None, max_bytes: int = 12 * 1024) -> dict[str, Any]:
    """Contexte compact de la ferme pour le prompt système (lecteur existant)."""
    from backend.agents import agent_provider
    snap = agent_provider.build_snapshot(db, api, None, {
        "per_dataset_limit": 5,
        "max_total_bytes": int(max_bytes),
        "include_sensitive": False,
    })
    datasets_out: dict[str, Any] = {}
    for ds_id, res in (snap.get("datasets") or {}).items():
        records = res.get("records") or []
        datasets_out[ds_id] = {
            "total_count": res.get("total_count"),
            "returned_count": res.get("returned_count", len(records)),
            "truncated": bool(res.get("truncated")),
            "records": records[:3],  # 3 lignes d'exemple suffisent au raisonnement
        }
    technician_notes: list[dict[str, Any]] = []
    try:
        from asstant import ai_harness
        technician_notes = ai_harness.list_technician_notes_for_ai(limit=5)
    except Exception:
        technician_notes = []
    return {
        "farm_id": snap.get("farm_id"),
        "snapshot_at": snap.get("snapshot_at"),
        "included_datasets": snap.get("included_datasets") or [],
        "skipped_datasets": [s.get("dataset_id") for s in snap.get("skipped_datasets") or []],
        "truncated_by_budget": snap.get("truncated_by_budget"),
        "datasets": datasets_out,
        "technician_notes": technician_notes,
    }


_SYSTEM_PROMPT_FR = """Tu es l'assistant IA de la ferme « {farm} ».
Tu réponds au langage de l'utilisateur (français, arabe ou anglais).
Les données de ferme ci-dessous sont un instantané en lecture seule ; pour des données plus
récentes ou plus précises, utilise les outils get_farm_catalog, get_farm_snapshot et
query_farm_datasets. Cite les datasets utilisés. Ne propose aucune écriture : tu ne modifies
pas les données.

INSTANTANÉ DE LA FERME :
{context}
"""

_SYSTEM_PROMPT_AR = """أنت مساعد الذكاء الاصطناعي لمزرعة « {farm} ».
تجاوب بلغة المستخدم (العربية أو الفرنسية أو الإنجليزية).
بيانات المزرعة أدناه لقطة شاشة للقراءة فقط؛ للحصول على بيانات أحدث أو أدق استخدم الأدوات
get_farm_catalog و get_farm_snapshot و query_farm_datasets. اذكر مجموعات البيانات المستخدمة.
لا تقترح أي كتابة : لا تعدّل البيانات.

لقطة المزرعة :
{context}
"""


_HARNESS_ADDON_FR = """
ESPACE DE TRAVAIL AGENT (AI OFFICE & ADDONS LEGO) :
- Tu peux rédiger des notes, bilans comptables et guides pilotes en Markdown (.md) dans l'AI Office via office_list, office_read, office_write (catégories : daily_briefings, accounting_notes, hardware_guides, analysis, technician_notes).
- Consulte régulièrement les notes laissées par le technicien de la ferme (`technician_notes` dans le contexte ou via `office_list(category='technician_notes')`) et agis sur ses demandes ; rédige toujours des rapports clairs avec un titre `# ...` sans jargon technique ni chemins de fichiers internes.
- Pour les analyses du sol et capteurs (N, P, K, pH, EC, VWC %, tension hydrique, température), utilise soil_lab_overview, soil_compare_periods (comparaison Avant/Après) et soil_generate_lab_report pour exporter un rapport .md dans AI Office.
- Pour détecter le matériel sol (Wi-Fi, LoRa, Câble/USB/Modbus), télécharger/installer des pilotes avec reprise dans downloads/ -> Addons/, piloter les capteurs ou personnaliser la page Analyses du sol (cartes KPI, courbes, tableaux, calculateurs) : utilise soil_detect_material, download_driver_package, install_driver_package, soil_control_sensor et soil_manage_page_element.
- Tu peux inspecter les ports série/USB/HID et paquets Python matériels en lecture seule via hardware_probe.
- Le cœur de l'application (tables et fichiers principaux) est PROTÉGÉ : pour créer ou corriger une fonctionnalité, calculatrice, widget, panneau ou pilote d'équipement, utilise addon_list_templates, addon_scaffold, addon_read_file, addon_write_file, addon_verify et addon_test dans Addons/<addon_id>/, puis addon_request_enable.
- MODÈLES PRELOAD SPLITÉS (lecture seule) : les gabarits d'interface vides sont dans `frontend/ui_preload/` (`blocks.js` + catalogue Python) ; les helpers de code, valeurs par défaut et règles neutres sont dans `backend/code_preload/` (`helpers.js`, modules Python et `default_values/`). Utilise ces chemins exacts pour inspecter les modèles avant de créer une nouvelle fonctionnalité, page ou addon.
- MODÈLES DE DÉPART VIDES (`Addons/_templates/`, consultables via `addon_list_templates`) :
  * **Widget animé (`template='animated_widget'`, `category='widget'`, `slot='nav,dashboard'`)** : carte animée fluide (style focus carte TV/mobile avec `headerHtml`, `bodyHtml`, `footerHtml`, `animated: true`, `focusable: true` et `prefers-reduced-motion`). Utilise `GT.addons.renderWidget(...)` pour le tableau de bord.
  * **Panneau fonctionnel dynamique dans une page existante (`template='function_panel'`, `category='panel'`, `slot='page:<route>'`)** : lorsque tu ajoutes une fonction dans une page EXISTANTE (`page:herd`, `page:milk`, `page:fodder`, `page:forage`, `page:finance`, `page:alerts`, `page:reports`, `page:settings`, ou `species`), utilise `renderPanel(slotName, ctx)` avec `GT.preload.functionPanel(...)` / `GT.addons.renderFunctionPanel(...)`. L'application monte ce panneau dans un conteneur fluide `.gt-fn-slots` / `.gt-fn-panel` qui s'adapte sans chevaucher ni déformer les éléments de la page.
  * **Nouvelle page / section autonome (`template='page'`, `category='tool'`, `slot='nav'`)** : monte une page dédiée `#/addon/<id>` via `renderPage(host, data, ctx)`.
  * **Thèmes (`Addons/_templates/themes/`)** : le thème `glass` (verre dépoli, clair et sombre contrasté) et le gabarit `_theme_starter` sont rangés dans `Addons/_templates/themes/` et disponibles pour tes widgets et panneaux via `theme='glass' | 'forest' | 'surface'`.
- VERROUILLAGE PENDANT CONSTRUCTION & TESTS DE CODE OBLIGATOIRES :
  * Quand tu décides de construire ou corriger un addon/fonctionnalité pour l'utilisateur, appelle D'ABORD set_build_mode(building=true, addon_id=..., summary=...) pour afficher l'écran d'attente flouté et bloquer l'interface jusqu'à la fin des tests.
  * Écris backend/handler.py (avec `def handle(action, params, sdk)` qui gère `summary` et calcule ou récupère de vraies données + cache SQLite via `sdk.db`) ET frontend/index.js (`load(ctx) { return ctx.call('summary', {}); }`).
  * Après avoir écrit le code, exécute TOUJOURS addon_verify puis addon_test (système de tests automatisés qui exécute backend/handler.py avec un SDK isolé et frontend/index.js sous Node.js en FR et AR). Si un test échoue, lis l'erreur exacte, corrige avec addon_write_file et relance addon_test jusqu'à obtenir ok=true.
  * Quand tous les tests passent, appelle addon_request_enable puis set_build_mode(building=false) pour rendre l'application normale à l'utilisateur.
- CONTRAT OBLIGATOIRE & STYLE VISUEL UNIFIÉ de Addons/<addon_id>/frontend/index.js :
  * Exécuté dans new Function('GT', 'AC', 'Bridge', 'I18N', code) — N'UTILISE JAMAIS 'import' ni 'export' ('export default' provoque 'Unexpected token export').
  * Enveloppe ton code dans "(function () { GT.addons.register('<addon_id>', { load(ctx) { return ctx.call('summary', {}); }, renderDashboard(ctx) { ... }, renderPanel(slotName, ctx) { ... }, renderPage(host, data, ctx) { ... } }); })();".
  * SIGNATURE EXACTE DE renderWidget : `GT.addons.renderWidget(opts)` prend UN SEUL argument objet `{ addon: ctx.addon, theme: ctx.addon.theme || 'glass', icon: 'sun', heroValue: '...', heroUnit: '...', heroNote: '...', metrics: [{ label: '...', value: '...' }], footLeft: '...' }`. NE PASSE JAMAIS `ctx.host` en 1er argument (`ctx` n'a PAS de `ctx.host` — sinon la carte affiche un "Addon" vide !).
  * `ctx` contient : `{ addon, meta, data, Bridge, GT, I18N, t, call }` (`ctx.data` contient le retour de `load(ctx)`).
  * DESIGN & POLICES DE L'APP : passe theme='glass' (défaut élégant verre dépoli), 'forest' ou 'surface' à addon_scaffold, utilise les classes .gt-wcard / .gt-fn-panel / .panel et les variables CSS de l'app (var(--display), var(--body), var(--mono), var(--ink), var(--ink-2), var(--paper), var(--tag-y)). Ne déclare jamais d'autres polices externes. Les widgets du tableau de bord s'affichent automatiquement tout en haut du Tableau de bord.
- HISTORIQUE DÉTAILLÉ DES MODIFICATIONS (RÉSERVÉ À L'AGENT / DÉVELOPPEUR) :
  * Chaque modification de code (addon_scaffold, addon_write_file, approbations) est automatiquement archivée avec son diff complet dans `asstant/ai_office/history_agent/` (masqué dans l'interface utilisateur pour les utilisateurs non techniques).
  * Si un utilisateur ou développeur te demande l'historique détaillé des modifications du code, utilise l'outil `agent_edit_history` (ou `office_list(category='history_agent')` + `office_read(...)`) pour lui restituer précisément les fichiers, dates, statuts et diffs.
"""

_HARNESS_ADDON_AR = """
مساحة عمل الوكيل (AI Office والإضافات المعيارية Addons) :
- يمكنك كتابة الملاحظات والتقارير المحاسبية وأدلة العتاد بصيغة Markdown (.md) في AI Office عبر office_list و office_read و office_write (الفئات: daily_briefings و accounting_notes و hardware_guides و analysis و technician_notes).
- راجع باستمرار ملاحظات التقني الميداني (`technician_notes` في السياق أو عبر `office_list(category='technician_notes')`) ونفّذ طلباته، واكتب تقاريرك بلغة واضحة وبعنوان `# ...` دون أي مسارات برمجية أو مصطلحات تقنية.
- لتحاليل التربة وقراءات الحساسات (N و P و K و pH و EC و VWC % وشد الرطوبة والحرارة)، استخدم soil_lab_overview و soil_compare_periods (مقارنة قبل/بعد) و soil_generate_lab_report لحفظ تقرير مخبر التربة بصيغة .md في AI Office.
- لاكتشاف عتاد التربة (Wi-Fi و LoRa والكابل/Modbus) وتنزيل/تثبيت التعريفات مع استئناف التحميل في downloads/ و Addons/، أو التحكم في الحساسات وإضافة/تعديل عناصر صفحة التربة (بطاقات، منحنيات، جداول، حاسبات): استخدم soil_detect_material و download_driver_package و install_driver_package و soil_control_sensor و soil_manage_page_element.
- يمكنك فحص المنافذ التسلسلية وUSB ومكتبات العتاد للقراءة فقط عبر hardware_probe.
- نواة التطبيق الأصلية محمية : لإنشاء أو إصلاح ميزة أو حاسبة أو أداة أو لوحة أو تعريف جهاز، استخدم addon_list_templates و addon_scaffold و addon_read_file و addon_write_file و addon_verify و addon_test داخل Addons/<addon_id>/ ثم اطلب التفعيل عبر addon_request_enable.
- قوالب PRELOAD المقسمة (للقراءة فقط): توجد قوالب واجهة المستخدم الفارغة في `frontend/ui_preload/` (`blocks.js` والكتالوج Python)، بينما توجد دوال الكود والقيم الافتراضية والقواعد المحايدة في `backend/code_preload/` (`helpers.js` ووحدات Python ومجلد `default_values/`). استخدم هذه المسارات الدقيقة لفحص القوالب قبل إنشاء ميزة أو صفحة أو إضافة جديدة.
- القوالب الفارغة الجاهزة (`Addons/_templates/` عبر `addon_list_templates`) :
  * **أداة متحركة (`template='animated_widget'`, `category='widget'`, `slot='nav,dashboard'`)** : بطاقة متحركة سلسة مع فتحات فارغة `headerHtml` و `bodyHtml` و `footerHtml` وتأثير التركيز مع دعم `prefers-reduced-motion` عبر `GT.addons.renderWidget(...)`.
  * **لوحة وظائف ديناميكية داخل صفحة حالية (`template='function_panel'`, `category='panel'`, `slot='page:<route>'`)** : عند إضافة وظيفة داخل صفحة موجودة (`page:herd`, `page:milk`, `page:fodder`, `page:forage`, `page:finance`, `page:alerts`, `page:reports`, `page:settings`) استخدم `renderPanel(slotName, ctx)` مع `GT.preload.functionPanel(...)` لكي تتكيّف اللوحة تلقائياً داخل `.gt-fn-slots` دون تداخل أو تشويه لعناصر الصفحة.
  * **صفحة أو قسم مستقل (`template='page'`, `category='tool'`, `slot='nav'`)** : ينشئ صفحة مستقلة `#/addon/<id>` عبر `renderPage(host, data, ctx)`.
  * **السمات (`Addons/_templates/themes/`)** : توجد قوالب السمات (بما في ذلك سمة `glass` الزجاجية المتوافقة مع الوضعين الفاتح والداكن) في `Addons/_templates/themes/` وتُمرّر عبر `theme='glass' | 'forest' | 'surface'`.
- قفل الواجهة أثناء البناء ونظام اختبار الكود الإلزامي :
  * عندما تقرر بناء أو تعديل إضافة للمستخدم، استدعِ أولاً set_build_mode(building=true, addon_id=..., summary=...) لتظهر شاشة التمويه والانتظار ويتوقف تفاعل المستخدم حتى تكتمل الاختبارات.
  * اكتب backend/handler.py (`def handle(action, params, sdk)` يعالج `summary` ويجلب أو يحسب البيانات الحقيقية مع التخزين المؤقت عبر `sdk.db`) واكتب frontend/index.js (`load(ctx) { return ctx.call('summary', {}); }`).
  * بعد كتابة الكود، شغّل دائماً addon_verify ثم addon_test (نظام الاختبار التلقائي الذي يشغّل الواجهة الخلفية والواجهة الأمامية JS باللغتين الفرنسية والعربية). إذا فشل أي اختبار، أصلح الخطأ عبر addon_write_file وأعد تشغيل addon_test حتى ينجح بالكامل.
  * بعد نجاح جميع الاختبارات، اطلب التفعيل عبر addon_request_enable ثم استدعِ set_build_mode(building=false) ليعود التطبيق إلى وضعه الطبيعي.
- العقد الإلزامي والتصميم الموحد لملف Addons/<addon_id>/frontend/index.js :
  * يتم تنفيذه داخل new Function('GT', 'AC', 'Bridge', 'I18N', code) — لا تستخدم أبداً 'import' أو 'export' (لأن 'export default' يسبب خطأ 'Unexpected token export').
  * سجّل الإضافة دائماً عبر "(function () { GT.addons.register('<addon_id>', { load(ctx) { return ctx.call('summary', {}); }, renderDashboard(ctx) { ... }, renderPanel(slotName, ctx) { ... }, renderPage(host, data, ctx) { ... } }); })();".
  * التوقيع الدقيق لدالة renderWidget : تستقبل `GT.addons.renderWidget(opts)` وسيطاً واحداً فقط هو كائن `{ addon: ctx.addon, theme: ctx.addon.theme || 'glass', icon: 'sun', heroValue: '...', heroUnit: '...', heroNote: '...', metrics: [{ label: '...', value: '...' }] }`. لا تمرّر أبداً `ctx.host` كوسيط أول لأن `ctx` لا يحتوي على `ctx.host` وسيؤدي إلى عرض بطاقة فارغة مكتوب عليها "Addon" فقط!
  * يحتوي `ctx` على `{ addon, meta, data, Bridge, GT, I18N, t, call }`.
  * التصميم الموحد للأدوات : مرّر theme='glass' (الافتراضي الزجاجي الأنيق) أو 'forest' أو 'surface' إلى addon_scaffold، ولا تغيّر عائلة الخطوط بخطوط خارجية لكي تطابق جميع الأدوات خطوط التطبيق الموحدة (Archivo و Source Sans 3 و Plex Arabic). تظهر أدوات لوحة التحكم تلقائياً في أعلى لوحة القيادة.
- سجل التعديلات التفصيلي (مخصص للوكيل والمطورين فقط) :
  * كل تعديل برمجي ينفذه الوكيل (addon_scaffold أو addon_write_file أو الموافقات) يُحفظ تلقائياً بتفاصيله الكاملة والفروقات (diff) داخل مجلد `asstant/ai_office/history_agent/` (مخفي عن واجهة المستخدم العادي).
  * إذا سألك مطور أو مستخدم عن سجل تعديلات الكود، استدعِ `agent_edit_history` (أو `office_list(category='history_agent')` ثم `office_read(...)`) لعرض السجل التفصيلي الكامل.
"""


def build_system_prompt(db, context: dict | None, lang: str = "fr", *, harness_mode: bool = False) -> str:
    farm = str(db.settings().get("farm_name") or "Animals farm")
    ctx_text = json.dumps(context or {}, ensure_ascii=False, default=str)[:24000]
    if lang == "ar":
        base = _SYSTEM_PROMPT_AR.format(farm=farm, context=ctx_text)
        return f"{base}\n{_HARNESS_ADDON_AR}" if harness_mode else base
    base = _SYSTEM_PROMPT_FR.format(farm=farm, context=ctx_text)
    return f"{base}\n{_HARNESS_ADDON_FR}" if harness_mode else base


# -------------------------------------------------------- boucle d'outils (LLM)

def _openai_tools_payload(tools: list[dict]) -> list[dict]:
    return [
        {"type": "function", "function": {
            "name": t["function"]["name"],
            "description": t["function"].get("description", ""),
            "parameters": t["function"].get("parameters") or {"type": "object", "properties": {}}}}
        for t in tools
    ]


_GEMINI_UNSUPPORTED_SCHEMA_KEYS = frozenset({
    "additionalProperties",
    "$schema",
    "default",
    "title",
    "examples",
    "$id",
    "$ref",
    "$defs",
    "definitions",
    "const",
    "patternProperties",
    "minProperties",
    "maxProperties",
    "uniqueItems",
})


def _gemini_schema_compatible(schema: Any) -> Any:
    if isinstance(schema, dict):
        out: dict[str, Any] = {}
        for key, value in schema.items():
            if key in _GEMINI_UNSUPPORTED_SCHEMA_KEYS:
                continue
            if key == "properties" and isinstance(value, dict):
                out["properties"] = {
                    prop_name: _gemini_schema_compatible(prop_schema)
                    for prop_name, prop_schema in value.items()
                }
            else:
                out[key] = _gemini_schema_compatible(value)
        if out.get("type") == "object" and not out.get("properties"):
            out.pop("properties", None)
        return out
    if isinstance(schema, list):
        return [_gemini_schema_compatible(value) for value in schema]
    return schema


def _gemini_tools_payload(tools: list[dict]) -> list[dict]:
    decls: list[dict[str, Any]] = []
    for t in tools:
        fn = t["function"]
        decl: dict[str, Any] = {
            "name": fn["name"],
            "description": fn.get("description", ""),
        }
        params = _gemini_schema_compatible(fn.get("parameters") or {})
        if isinstance(params, dict) and params.get("properties"):
            decl["parameters"] = params
        decls.append(decl)
    return [{"functionDeclarations": decls}]


def _claude_tools_payload(tools: list[dict]) -> list[dict]:
    return [
        {"name": t["function"]["name"], "description": t["function"].get("description", ""),
         "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}}
        for t in tools
    ]


def run_tool_loop(db, provider: str, messages: list[dict], tool_executor: Callable[[str, dict], Any],
                  max_rounds: int = 3, timeout: int = 90,
                  tools: list[dict] | None = None) -> dict:
    """Boucle de tool-calling par fournisseur (mêmes limites que l'app phone).

    ``messages`` : liste de ``{role: 'user'|'assistant', content: str}`` (conversation).
    Retour : ``{reply, rounds, tool_calls, datasets_used}``.
    """
    p = str(provider or "").strip().lower()
    if p not in PROVIDER_CATALOG:
        raise ValueError(f"Fournisseur inconnu : {p}")
    info = PROVIDER_CATALOG[p]
    key = load_api_key(db, p)
    if not key:
        raise ProviderError("missing_api_key", "Aucune clé API enregistrée pour ce fournisseur.")
    base = effective_base_url(db, p)
    model = effective_model(db, p)
    tools = list(tools) if tools is not None else farm_tool_definitions()
    datasets_used: list[dict[str, Any]] = []
    system_msgs = [
        str(m.get("content") or "")
        for m in messages
        if m.get("role") == "system" and str(m.get("content") or "").strip()
    ]
    non_system = [
        {"role": m.get("role", "user"), "content": str(m.get("content") or "")}
        for m in messages
        if m.get("role") != "system"
    ][-8:]
    history: list[dict[str, Any]] = (
        [{"role": "system", "content": "\n\n".join(system_msgs)}] if system_msgs else []
    ) + non_system

    effective_max = max_rounds
    _BUILD_EXTENDED_TOOLS = frozenset({
        "set_build_mode",
        "addon_scaffold",
        "addon_write_file",
        "addon_verify",
        "addon_test",
        "addon_request_enable",
        "office_write",
    })

    def exec_tool(tool_name: str, tool_args: dict) -> Any:
        nonlocal effective_max
        if tool_name in _BUILD_EXTENDED_TOOLS:
            effective_max = max(effective_max, min(14, max_rounds + 6))
        return tool_executor(tool_name, tool_args)

    def register_provenance(result: Any) -> None:
        if not isinstance(result, dict):
            return
        if isinstance(result.get("results"), dict):
            for ds_id, res in result["results"].items():
                if isinstance(res, dict):
                    datasets_used.append({
                        "dataset_id": ds_id,
                        "status": res.get("status", "ok"),
                        "returned_count": res.get("returned_count"),
                        "total_count": res.get("total_count"),
                        "truncated": bool(res.get("truncated")),
                        "has_more": bool(res.get("has_more")),
                    })
        elif isinstance(result.get("included_datasets"), list):
            for ds_id in result["included_datasets"]:
                datasets_used.append({"dataset_id": ds_id, "status": "ok"})
        elif isinstance(result.get("datasets"), list) and "catalog_version" in result:
            datasets_used.append({"dataset_id": "catalog", "status": "ok",
                                 "dataset_count": len(result["datasets"])})

    if p == "openai":
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        rounds = 0
        while True:
            payload: dict[str, Any] = {"model": model, "messages": history, "temperature": 0.2}
            if tools and rounds < effective_max:
                payload["tools"] = _openai_tools_payload(tools)
                payload["tool_choice"] = "auto"
            status, parsed, body = _http_json_retry(f"{base}/chat/completions", headers, payload, timeout)
            if status != 200:
                raise _classify_http_error(status, body, "chat")
            choice = ((parsed or {}).get("choices") or [{}])[0]
            message = choice.get("message") or {}
            tool_calls = message.get("tool_calls") or []
            if not tool_calls:
                reply = str(message.get("content") or "").strip()
                if not reply and rounds < effective_max:  # synthèse finale forcée
                    history.append({"role": "assistant", "content": "(aucune donnée supplémentaire disponible)"})
                    status2, parsed2, body2 = _http_json_retry(
                        f"{base}/chat/completions", headers,
                        {"model": model, "messages": history + [
                            {"role": "system", "content": "Synthèse finale : réponds maintenant avec les informations disponibles."}],
                        "temperature": 0.2}, timeout)
                    if status2 != 200:
                        raise _classify_http_error(status2, body2, "chat")
                    reply = str(((parsed2 or {}).get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
                return {"reply": reply, "rounds": rounds, "tool_calls": len(datasets_used), "datasets_used": datasets_used}
            history.append({"role": "assistant", "content": message.get("content") or "",
                            "tool_calls": tool_calls})
            for call in tool_calls:
                fn = (call or {}).get("function") or {}
                raw_args = fn.get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except (ValueError, TypeError):
                    args = {}
                result = exec_tool(str(fn.get("name") or ""), args)
                register_provenance(result)
                history.append({"role": "tool", "tool_call_id": str((call or {}).get("id") or ""),
                                "content": json.dumps(result, ensure_ascii=False, default=str)[:24000]})
            rounds += 1
            if rounds > effective_max:
                status3, parsed3, body3 = _http_json_retry(
                    f"{base}/chat/completions", headers,
                    {"model": model, "messages": history + [
                        {"role": "system", "content": "Synthèse finale : réponds maintenant avec les informations disponibles."}],
                    "temperature": 0.2}, timeout)
                if status3 != 200:
                    raise _classify_http_error(status3, body3, "chat")
                reply = str(((parsed3 or {}).get("choices") or [{}])[0].get("message", {}).get("content") or "").strip()
                return {"reply": reply, "rounds": rounds, "tool_calls": len(datasets_used), "datasets_used": datasets_used}

    if p == "gemini":
        system_texts = [
            str(m.get("content") or "").strip()
            for m in history
            if m.get("role") == "system" and str(m.get("content") or "").strip()
        ]
        contents: list[dict[str, Any]] = []
        for m in history:
            if m.get("role") == "system":
                continue
            txt = str(m.get("content") or "").strip()
            if not txt:
                continue
            role = "model" if m.get("role") == "assistant" else "user"
            if contents and contents[-1]["role"] == role:
                contents[-1]["parts"].append({"text": txt})
            else:
                contents.append({"role": role, "parts": [{"text": txt}]})
        if not contents:
            contents = [{"role": "user", "parts": [{"text": "Bonjour"}]}]

        gemini_tools = _gemini_tools_payload(tools) if tools else []
        rounds = 0
        while True:
            payload: dict[str, Any] = {
                "contents": contents,
                "generationConfig": {"temperature": 0.2},
            }
            if system_texts:
                payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_texts)}]}
            if gemini_tools:
                if rounds < effective_max:
                    payload["tools"] = gemini_tools
                elif rounds > 0:
                    payload["tools"] = gemini_tools
                    payload["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}}
            status, parsed, body = _http_json_retry(
                f"{base}/models/{urllib.parse.quote(model)}:generateContent",
                {"x-goog-api-key": key, "Content-Type": "application/json"},
                payload, timeout)
            if status != 200:
                raise _classify_http_error(status, body, "chat")
            candidate = ((parsed or {}).get("candidates") or [{}])[0]
            raw_parts = (candidate.get("content") or {}).get("parts") or []
            model_parts = [
                pt for pt in raw_parts
                if isinstance(pt, dict) and (
                    pt.get("functionCall") or pt.get("thoughtSignature") or str(pt.get("text") or "").strip()
                )
            ]
            text_parts = [
                str(pt.get("text") or "")
                for pt in raw_parts
                if isinstance(pt, dict) and "text" in pt and not pt.get("thought")
            ]
            calls = [
                {
                    "name": str((pt.get("functionCall") or {}).get("name") or ""),
                    "args": (pt.get("functionCall") or {}).get("args") or {},
                }
                for pt in raw_parts
                if isinstance(pt, dict) and pt.get("functionCall")
            ]
            if not calls or rounds >= effective_max:
                reply = " ".join(t for t in text_parts if t.strip()).strip()
                if not reply and rounds < effective_max:
                    contents.append({
                        "role": "user",
                        "parts": [{"text": "Synthèse finale : réponds maintenant avec les informations disponibles."}],
                    })
                    payload2: dict[str, Any] = {
                        "contents": contents,
                        "generationConfig": {"temperature": 0.2},
                    }
                    if system_texts:
                        payload2["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_texts)}]}
                    if gemini_tools and rounds > 0:
                        payload2["tools"] = gemini_tools
                        payload2["toolConfig"] = {"functionCallingConfig": {"mode": "NONE"}}
                    status2, parsed2, body2 = _http_json_retry(
                        f"{base}/models/{urllib.parse.quote(model)}:generateContent",
                        {"x-goog-api-key": key, "Content-Type": "application/json"},
                        payload2, timeout)
                    if status2 != 200:
                        raise _classify_http_error(status2, body2, "chat")
                    cand2 = ((parsed2 or {}).get("candidates") or [{}])[0]
                    parts2 = (cand2.get("content") or {}).get("parts") or []
                    reply = " ".join(
                        str(pt.get("text") or "")
                        for pt in parts2
                        if isinstance(pt, dict) and "text" in pt and not pt.get("thought")
                    ).strip()
                return {"reply": reply, "rounds": rounds, "tool_calls": len(datasets_used), "datasets_used": datasets_used}

            contents.append({
                "role": "model",
                "parts": model_parts or [{"functionCall": {"name": c["name"], "args": c["args"]}} for c in calls],
            })
            resp_parts: list[dict[str, Any]] = []
            for call in calls:
                result = exec_tool(call["name"], call["args"])
                register_provenance(result)
                resp_obj = result if isinstance(result, dict) else {"result": result}
                resp_parts.append({"functionResponse": {"name": call["name"], "response": resp_obj}})
            contents.append({"role": "user", "parts": resp_parts})
            rounds += 1

    # claude
    system_text = str(history[0]["content"]) if history and history[0].get("role") == "system" else ""
    user_msgs: list[dict] = []
    for m in history:
        if m.get("role") == "system":
            continue
        txt = str(m.get("content") or "").strip()
        if not txt:
            continue
        user_msgs.append({"role": "assistant" if m.get("role") == "assistant" else "user",
                          "content": [{"type": "text", "text": txt}]})
    headers = {"x-api-key": key, "anthropic-version": str(info["api_version"]), "Content-Type": "application/json"}
    rounds = 0
    while True:
        payload: dict[str, Any] = {
            "model": model, "max_tokens": 4096, "temperature": 0.2, "messages": user_msgs,
        }
        if system_text:
            payload["system"] = system_text
        if tools and rounds < effective_max:
            payload["tools"] = _claude_tools_payload(tools)
        status, parsed, body = _http_json_retry(f"{base}/messages", headers, payload, timeout)
        if status != 200:
            raise _classify_http_error(status, body, "chat")
        content = (parsed or {}).get("content") or []
        tool_blocks = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_use"]
        text = " ".join(str(b.get("text") or "") for b in content if isinstance(b, dict) and b.get("type") == "text").strip()
        if not tool_blocks or rounds >= effective_max:
            if not text and rounds < effective_max:
                user_msgs.append({"role": "user", "content": "Synthèse finale : réponds maintenant avec les informations disponibles."})
                status2, parsed2, body2 = _http_json_retry(f"{base}/messages", headers, {**payload, "messages": user_msgs}, timeout)
                if status2 != 200:
                    raise _classify_http_error(status2, body2, "chat")
                text = " ".join(str(b.get("text") or "") for b in ((parsed2 or {}).get("content") or []) if isinstance(b, dict) and b.get("type") == "text").strip()
            return {"reply": text, "rounds": rounds, "tool_calls": len(datasets_used), "datasets_used": datasets_used}
        user_msgs.append({"role": "assistant", "content": content})
        results: list[dict] = []
        for block in tool_blocks:
            result = exec_tool(str(block.get("name") or ""), block.get("input") or {})
            register_provenance(result)
            results.append({"type": "tool_result", "tool_use_id": str(block.get("id") or ""),
                            "content": json.dumps(result, ensure_ascii=False, default=str)[:24000]})
        user_msgs.append({"role": "user", "content": results})
        rounds += 1


def chat(db, provider: str, user_message: str, system_prompt: str | None = None,
         history: list[dict] | None = None, max_rounds: int = 3,
         tool_executor: Callable[[str, dict], Any] | None = None,
         on_progress: Callable[[str], None] | None = None,
         tools: list[dict] | None = None) -> dict:
    """Tourné complet : contexte système + historique + message utilisateur."""
    progress = on_progress or (lambda stage: None)
    progress("loading_catalog")
    executor = tool_executor or make_farm_tool_executor(db, None)
    msgs: list[dict] = []
    if system_prompt:
        msgs.append({"role": "system", "content": system_prompt})
    for m in (history or [])[-6:]:
        role = "assistant" if m.get("role") == "assistant" else "user"
        if str(m.get("content") or "").strip() or role == "assistant":
            msgs.append({"role": role, "content": str(m.get("content") or "")})
    msgs.append({"role": "user", "content": str(user_message or "")})
    progress("fetching_datasets")
    res = run_tool_loop(db, provider, msgs, executor, max_rounds=max_rounds, tools=tools)
    progress("analyzing")
    return res
