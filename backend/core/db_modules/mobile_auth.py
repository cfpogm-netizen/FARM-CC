"""Authentification mobile, appairage QR/PIN, clés API et gestion des terminaux ouvriers."""
from __future__ import annotations

import csv
import hashlib
import hmac
import json
import math
import os
import secrets
import shutil
import sqlite3
import sys
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from backend.core import logic as L
from backend.core.logic import DEFAULT_SETTINGS
from services.core import (
    NURSRIE_PEN_CODE,
    get_category as _get_category,
    is_nursrie_eligible,
    nursrie_max_age_days,
)
from services.ration_planner import timeframe_for_state
from backend.code_preload import (
    normalize_straw_type as _preload_normalize_straw_type,
    validate_insemination_entry as _preload_validate_insemination,
)
from backend.code_preload.default_values import STRAW_TYPE_KEYS
from .schema import (
    ANIMAL_TYPES,
    CATEGORY_FR_NAMES,
    HEALTH_EVENT_TYPES,
    LEGACY_EVENT_FIELDS,
    SCHEMA,
    TABLES,
)


class MobileAuthDbMixin:
    @staticmethod
    def _utc_now() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def _hash_token(raw_token: str) -> str:
        return hashlib.sha256(str(raw_token or "").encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_api_key(raw_key: str) -> str:
        return hashlib.sha256(str(raw_key or "").encode("utf-8")).hexdigest()

    @staticmethod
    def _hash_access_password(password: str) -> str:
        salt = secrets.token_bytes(16)
        digest = hashlib.scrypt(
            str(password).encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=32,
        )
        return f"scrypt${salt.hex()}${digest.hex()}"

    def set_mobile_access_password(self, password: str) -> None:
        pwd = str(password or "").strip()
        with self._lock:
            if not pwd:
                self.set_setting("mobile_access_password_hash", "")
                return
            if len(pwd) < 4:
                raise ValueError("Le mot de passe d'accès mobile doit contenir au moins 4 caractères.")
            self.set_setting("mobile_access_password_hash", self._hash_access_password(pwd))

    def has_mobile_access_password(self) -> bool:
        with self._lock:
            stored = str(self.settings().get("mobile_access_password_hash") or "").strip()
            return stored.startswith("scrypt$")

    def verify_mobile_access_password(self, password: str) -> bool:
        pwd = str(password or "")
        if not pwd:
            return False
        with self._lock:
            stored = str(self.settings().get("mobile_access_password_hash") or "").strip()
        parts = stored.split("$")
        if len(parts) != 3 or parts[0] != "scrypt":
            return False
        try:
            salt = bytes.fromhex(parts[1])
            expected = bytes.fromhex(parts[2])
        except ValueError:
            return False
        candidate = hashlib.scrypt(
            pwd.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=len(expected),
        )
        return hmac.compare_digest(candidate, expected)

    def create_mobile_pairing_session(self, ttl_seconds: int = 300, connection_type: str = "both") -> dict:
        ttl = max(30, min(int(ttl_seconds or 300), 3600))
        ctype = str(connection_type or "both").strip().lower()
        if ctype not in {"both", "local", "internet"}:
            ctype = "both"
        now = self._utc_now()
        expires = now + timedelta(seconds=ttl)
        code = f"{secrets.randbelow(1_000_000):06d}"
        with self._lock:
            self.con.execute("UPDATE mobile_pairing_sessions SET consumed=1 WHERE consumed=0")
            cur = self.con.execute(
                "INSERT INTO mobile_pairing_sessions(code, expires_at, consumed, created_at, connection_type) "
                "VALUES(?,?,0,?,?)",
                (code, expires.isoformat(), now.isoformat(), ctype),
            )
            self.con.commit()
            return {
                "id": int(cur.lastrowid),
                "code": code,
                "expires_at": expires.isoformat(),
                "ttl_seconds": ttl,
                "connection_type": ctype,
            }

    def active_mobile_pairing_session(self) -> dict | None:
        now = self._utc_now()
        with self._lock:
            rows = self.con.execute(
                "SELECT id, code, expires_at, created_at, connection_type FROM mobile_pairing_sessions "
                "WHERE consumed=0 ORDER BY id DESC LIMIT 5"
            ).fetchall()
        for row in rows:
            try:
                exp = datetime.fromisoformat(str(row["expires_at"]))
                if exp.tzinfo is None:
                    exp = exp.replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if exp > now:
                return {
                    "id": int(row["id"]),
                    "code": str(row["code"]),
                    "expires_at": str(row["expires_at"]),
                    "created_at": str(row["created_at"]),
                    "connection_type": str(row["connection_type"] or "both"),
                    "ttl_seconds": max(0, int((exp - now).total_seconds())),
                }
        return None

    def consume_mobile_pairing_code(self, code: str) -> bool:
        candidate = "".join(str(code or "").split())
        if not candidate:
            return False
        now = self._utc_now()
        with self._lock:
            rows = self.con.execute(
                "SELECT id, code, expires_at FROM mobile_pairing_sessions "
                "WHERE consumed=0 ORDER BY id DESC LIMIT 5"
            ).fetchall()
            matched_id: int | None = None
            for row in rows:
                try:
                    exp = datetime.fromisoformat(str(row["expires_at"]))
                    if exp.tzinfo is None:
                        exp = exp.replace(tzinfo=timezone.utc)
                except ValueError:
                    continue
                if exp > now and hmac.compare_digest(str(row["code"]), candidate):
                    matched_id = int(row["id"])
                    break
            if matched_id is None:
                return False
            self.con.execute("UPDATE mobile_pairing_sessions SET consumed=1 WHERE id=?", (matched_id,))
            self.con.commit()
            return True

    @classmethod
    def normalize_agent_scopes(
        cls,
        raw_scopes: list[str] | tuple[str, ...] | str | None,
        *,
        strict: bool = False,
    ) -> list[str]:
        if raw_scopes is None:
            return ["full"]
        if isinstance(raw_scopes, str):
            text = raw_scopes.strip()
            if not text:
                return []
            if text.startswith("["):
                try:
                    parsed = json.loads(text)
                    items = parsed if isinstance(parsed, (list, tuple)) else [text]
                except ValueError:
                    items = [p.strip() for p in text.split(",")]
            else:
                items = [p.strip() for p in text.split(",")]
        elif isinstance(raw_scopes, (list, tuple, set)):
            items = [str(p or "").strip() for p in raw_scopes]
        else:
            if strict:
                raise ValueError("Format des permissions Agent invalide.")
            return ["full"]

        valid_set = set(cls.AGENT_VALID_SCOPES)
        out: list[str] = []
        seen: set[str] = set()
        for item in items:
            code = str(item or "").strip().lower()
            if not code:
                continue
            if code not in valid_set:
                if strict:
                    raise ValueError(f"Permission Agent inconnue : {code}")
                continue
            if code not in seen:
                seen.add(code)
                out.append(code)
        return out

    def upsert_mobile_client(
        self,
        device_id: str,
        device_name: str,
        platform: str = "android",
        pairing_mode: str = "lan",
        last_ip: str = "",
        user_name: str = "",
    ) -> dict:
        did = str(device_id or "").strip()[:128] or secrets.token_hex(8)
        dname = str(device_name or "Téléphone").strip()[:80] or "Téléphone"
        uname = str(user_name or "").strip()[:120]
        plat = str(platform or "android").strip().lower()
        if plat not in {"android", "ios", "web"}:
            plat = "android"
        mode = str(pairing_mode or "lan").strip().lower()
        if mode not in {"hotspot", "lan", "manual", "internet"}:
            mode = "lan"
        ip = str(last_ip or "").strip()[:64]
        raw_token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(raw_token)
        now_iso = self._utc_now().isoformat()
        agent_enabled = True
        agent_scopes = ["full"]
        with self._lock:
            existing = self.con.execute(
                "SELECT id, user_name, COALESCE(agent_enabled, 1) AS agent_enabled, "
                "COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE device_id=?",
                (did,),
            ).fetchone()
            if existing is not None:
                client_id = int(existing["id"])
                if not uname:
                    uname = str(existing["user_name"] or "")
                agent_enabled = bool(int(existing["agent_enabled"] if existing["agent_enabled"] is not None else 1))
                agent_scopes = self.normalize_agent_scopes(existing["agent_scopes"])
                self.con.execute(
                    "UPDATE mobile_clients SET device_name=?, user_name=?, platform=?, token_hash=?, "
                    "pairing_mode=?, last_ip=?, last_seen_at=?, revoked=0 WHERE id=?",
                    (dname, uname, plat, token_hash, mode, ip, now_iso, client_id),
                )
            else:
                cur = self.con.execute(
                    "INSERT INTO mobile_clients(device_id, device_name, user_name, platform, token_hash, "
                    "pairing_mode, last_ip, last_seen_at, created_at, revoked, agent_enabled, agent_scopes) "
                    "VALUES(?,?,?,?,?,?,?,?,?,0,1,'full')",
                    (did, dname, uname, plat, token_hash, mode, ip, now_iso, now_iso),
                )
                client_id = int(cur.lastrowid)
            self.con.commit()
        key_info = self.issue_mobile_api_key(did)
        return {
            "client_id": client_id,
            "device_id": did,
            "device_name": dname,
            "user_name": uname,
            "platform": plat,
            "pairing_mode": mode,
            "token": raw_token,
            **key_info,
            "status": "active",
            "agent_enabled": agent_enabled,
            "agent_scopes": agent_scopes,
        }

    def issue_mobile_api_key(self, device_id: str) -> dict:
        """Génère une clé API forte, n'en stocke que le hash et renvoie la clé brute une fois."""
        did = str(device_id or "").strip()[:128]
        raw_key = "gt_live_" + secrets.token_urlsafe(32)
        prefix = raw_key[:18]
        key_hash = self._hash_api_key(raw_key)
        now_iso = self._utc_now().isoformat()
        with self._lock:
            self.con.execute(
                "UPDATE mobile_clients SET api_key_hash=?, api_key_prefix=?, key_generated_at=?, status='active' "
                "WHERE device_id=?",
                (key_hash, prefix, now_iso, did),
            )
            self.con.commit()
        return {
            "api_key": raw_key,
            "api_key_prefix": prefix,
            "key_generated_at": now_iso,
            "status": "active",
        }

    def verify_mobile_api_key(self, raw_key: str, remote_ip: str = "") -> tuple[str, dict | None]:
        key = str(raw_key or "").strip()
        if not key:
            return "invalid", None
        candidate_hash = self._hash_api_key(key)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, status, api_key_hash, api_key_prefix, "
                "COALESCE(agent_enabled, 1) AS agent_enabled, COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE api_key_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["api_key_hash"]), candidate_hash):
                return "invalid", None
            if str(row["status"] or "") == "revoked" or int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE mobile_clients SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", {
                "id": int(row["id"]),
                "device_id": str(row["device_id"]),
                "device_name": str(row["device_name"]),
                "user_name": str(row["user_name"] or ""),
                "platform": str(row["platform"]),
                "pairing_mode": str(row["pairing_mode"]),
                "last_ip": ip,
                "last_seen_at": now_iso,
                "created_at": str(row["created_at"]),
                "api_key_prefix": str(row["api_key_prefix"] or ""),
                "revoked": False,
                "status": "active",
                "agent_enabled": bool(int(row["agent_enabled"] if row["agent_enabled"] is not None else 1)),
                "agent_scopes": self.normalize_agent_scopes(row["agent_scopes"]),
            }

    def verify_mobile_token(self, raw_token: str, remote_ip: str = "") -> tuple[str, dict | None]:
        tok = str(raw_token or "").strip()
        if not tok:
            return "invalid", None
        candidate_hash = self._hash_token(tok)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, status, token_hash, "
                "COALESCE(agent_enabled, 1) AS agent_enabled, COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE token_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["token_hash"]), candidate_hash):
                return "invalid", None
            if str(row["status"] or "") == "revoked" or int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE mobile_clients SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", {
                "id": int(row["id"]),
                "device_id": str(row["device_id"]),
                "device_name": str(row["device_name"]),
                "user_name": str(row["user_name"] or ""),
                "platform": str(row["platform"]),
                "pairing_mode": str(row["pairing_mode"]),
                "last_ip": ip,
                "last_seen_at": now_iso,
                "created_at": str(row["created_at"]),
                "revoked": False,
                "status": "active",
                "agent_enabled": bool(int(row["agent_enabled"] if row["agent_enabled"] is not None else 1)),
                "agent_scopes": self.normalize_agent_scopes(row["agent_scopes"]),
            }

    def list_mobile_clients(self) -> list[dict]:
        with self._lock:
            rows = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, "
                "last_ip, last_seen_at, created_at, revoked, status, api_key_prefix, key_generated_at, "
                "COALESCE(agent_enabled, 1) AS agent_enabled, COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients ORDER BY revoked ASC, COALESCE(last_seen_at, created_at) DESC, id DESC"
            ).fetchall()
        return [
            {
                "id": int(r["id"]),
                "device_id": str(r["device_id"]),
                "device_name": str(r["device_name"]),
                "user_name": str(r["user_name"] or ""),
                "platform": str(r["platform"]),
                "pairing_mode": str(r["pairing_mode"]),
                "last_ip": str(r["last_ip"] or ""),
                "last_seen_at": str(r["last_seen_at"] or ""),
                "created_at": str(r["created_at"] or ""),
                "revoked": bool(int(r["revoked"] or 0)),
                "status": str(r["status"] or ("revoked" if int(r["revoked"] or 0) else "active")),
                "api_key_prefix": str(r["api_key_prefix"] or ""),
                "has_api_key": bool(str(r["api_key_prefix"] or "")),
                "key_generated_at": str(r["key_generated_at"] or ""),
                "paired_at": str(r["created_at"] or ""),
                "last_seen": str(r["last_seen_at"] or ""),
                "agent_enabled": bool(int(r["agent_enabled"] if r["agent_enabled"] is not None else 1)),
                "agent_scopes": self.normalize_agent_scopes(r["agent_scopes"]),
            }
            for r in rows
        ]

    def update_mobile_client_agent_policy(
        self,
        client_id: int,
        agent_enabled: bool | None = None,
        agent_scopes: list[str] | tuple[str, ...] | str | None = None,
    ) -> dict:
        cid = int(client_id)
        with self._lock:
            existing = self.con.execute(
                "SELECT id, COALESCE(agent_enabled, 1) AS agent_enabled, "
                "COALESCE(agent_scopes, 'full') AS agent_scopes "
                "FROM mobile_clients WHERE id=?",
                (cid,),
            ).fetchone()
            if existing is None:
                raise ValueError("Client mobile introuvable.")
            new_enabled = (
                int(bool(agent_enabled))
                if agent_enabled is not None
                else int(existing["agent_enabled"] if existing["agent_enabled"] is not None else 1)
            )
            if agent_scopes is not None:
                normalized = self.normalize_agent_scopes(agent_scopes, strict=True)
                new_scopes_str = ",".join(normalized)
            else:
                new_scopes_str = str(existing["agent_scopes"] or "full")
            self.con.execute(
                "UPDATE mobile_clients SET agent_enabled=?, agent_scopes=? WHERE id=?",
                (new_enabled, new_scopes_str, cid),
            )
            self.con.commit()
        updated = next((c for c in self.list_mobile_clients() if int(c["id"]) == cid), None)
        if updated is None:
            raise ValueError("Client mobile introuvable.")
        return updated

    def revoke_mobile_client(self, client_id: int) -> bool:
        with self._lock:
            cur = self.con.execute(
                "UPDATE mobile_clients SET revoked=1, status='revoked' WHERE id=?",
                (int(client_id),),
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_mobile_client_by_token(self, raw_token: str) -> bool:
        tok = str(raw_token or "").strip()
        if not tok:
            return False
        th = self._hash_token(tok)
        with self._lock:
            cur = self.con.execute(
                "UPDATE mobile_clients SET revoked=1, status='revoked' WHERE token_hash=?",
                (th,),
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_mobile_client_by_api_key(self, raw_key: str) -> bool:
        key = str(raw_key or "").strip()
        if not key:
            return False
        kh = self._hash_api_key(key)
        with self._lock:
            cur = self.con.execute(
                "UPDATE mobile_clients SET revoked=1, status='revoked' WHERE api_key_hash=?",
                (kh,),
            )
            self.con.commit()
            return cur.rowcount > 0

    def delete_mobile_client(self, client_id: int) -> bool:
        with self._lock:
            cur = self.con.execute(
                "DELETE FROM mobile_clients WHERE id=?",
                (int(client_id),),
            )
            self.con.commit()
            return cur.rowcount > 0

    def upsert_worker(
        self,
        device_id: str,
        device_name: str,
        user_name: str,
        platform: str = "tablet",
        pairing_mode: str = "lan",
        last_ip: str = "",
    ) -> dict:
        """Register / re-register a tablet worker device in the dedicated
        `workers` table (completely separate from `mobile_clients`)."""
        did = str(device_id or "").strip()[:128] or secrets.token_hex(8)
        dname = str(device_name or "Tablette").strip()[:80] or "Tablette"
        uname = str(user_name or "").strip()[:120]
        if not uname:
            raise ValueError("user_name is required for worker registration")
        plat = str(platform or "tablet").strip().lower()
        if plat not in {"tablet", "android", "web"}:
            plat = "tablet"
        mode = str(pairing_mode or "lan").strip().lower()
        if mode not in {"hotspot", "lan", "manual", "internet"}:
            mode = "lan"
        ip = str(last_ip or "").strip()[:64]
        raw_token = secrets.token_urlsafe(32)
        token_hash = self._hash_token(raw_token)
        now_iso = self._utc_now().isoformat()
        with self._lock:
            existing = self.con.execute(
                "SELECT id FROM workers WHERE device_id=?", (did,)
            ).fetchone()
            if existing is not None:
                worker_id = int(existing["id"])
                self.con.execute(
                    "UPDATE workers SET device_name=?, user_name=?, platform=?, token_hash=?, "
                    "pairing_mode=?, last_ip=?, last_seen_at=?, revoked=0, status='active' WHERE id=?",
                    (dname, uname, plat, token_hash, mode, ip, now_iso, worker_id),
                )
            else:
                cur = self.con.execute(
                    "INSERT INTO workers(device_id, device_name, user_name, platform, token_hash, "
                    "pairing_mode, last_ip, last_seen_at, created_at, revoked, status) "
                    "VALUES(?,?,?,?,?,?,?,?,?,0,'active')",
                    (did, dname, uname, plat, token_hash, mode, ip, now_iso, now_iso),
                )
                worker_id = int(cur.lastrowid)
            self.con.commit()
        key_info = self.issue_worker_api_key(did)
        return {
            "worker_id": worker_id,
            "device_id": did,
            "device_name": dname,
            "user_name": uname,
            "platform": plat,
            "pairing_mode": mode,
            "token": raw_token,
            **key_info,
            "status": "active",
        }

    def issue_worker_api_key(self, device_id: str) -> dict:
        did = str(device_id or "").strip()[:128]
        raw_key = "gt_worker_" + secrets.token_urlsafe(32)
        prefix = raw_key[:18]
        key_hash = self._hash_api_key(raw_key)
        now_iso = self._utc_now().isoformat()
        with self._lock:
            self.con.execute(
                "UPDATE workers SET api_key_hash=?, api_key_prefix=?, key_generated_at=?, status='active' "
                "WHERE device_id=?",
                (key_hash, prefix, now_iso, did),
            )
            self.con.commit()
        return {"api_key": raw_key, "api_key_prefix": prefix, "key_generated_at": now_iso, "status": "active"}

    def _worker_from_row(self, row, now_iso: str, ip: str) -> dict:
        return {
            "id": int(row["id"]),
            "device_id": str(row["device_id"]),
            "device_name": str(row["device_name"]),
            "user_name": str(row["user_name"] or ""),
            "platform": str(row["platform"]),
            "pairing_mode": str(row["pairing_mode"]),
            "last_ip": ip,
            "last_seen_at": now_iso,
            "created_at": str(row["created_at"]),
            "api_key_prefix": str(row["api_key_prefix"] or ""),
            "revoked": False,
            "status": "active",
        }

    def verify_worker_api_key(self, raw_key: str, remote_ip: str = "") -> tuple[str, dict | None]:
        key = str(raw_key or "").strip()
        if not key:
            return "invalid", None
        candidate_hash = self._hash_api_key(key)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, status, api_key_hash, api_key_prefix "
                "FROM workers WHERE api_key_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["api_key_hash"]), candidate_hash):
                return "invalid", None
            if str(row["status"] or "") == "revoked" or int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE workers SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", self._worker_from_row(row, now_iso, ip)

    def verify_worker_token(self, raw_token: str, remote_ip: str = "") -> tuple[str, dict | None]:
        tok = str(raw_token or "").strip()
        if not tok:
            return "invalid", None
        candidate_hash = self._hash_token(tok)
        with self._lock:
            row = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, last_ip, "
                "last_seen_at, created_at, revoked, token_hash "
                "FROM workers WHERE token_hash=?",
                (candidate_hash,),
            ).fetchone()
            if row is None or not hmac.compare_digest(str(row["token_hash"]), candidate_hash):
                return "invalid", None
            if int(row["revoked"] or 0) != 0:
                return "revoked", None
            now_iso = self._utc_now().isoformat()
            ip = str(remote_ip or row["last_ip"] or "").strip()[:64]
            self.con.execute(
                "UPDATE workers SET last_ip=?, last_seen_at=? WHERE id=?",
                (ip, now_iso, int(row["id"])),
            )
            self.con.commit()
            return "valid", self._worker_from_row(row, now_iso, ip)

    def list_workers(self) -> list[dict]:
        with self._lock:
            rows = self.con.execute(
                "SELECT id, device_id, device_name, user_name, platform, pairing_mode, "
                "last_ip, last_seen_at, created_at, revoked, status, api_key_prefix, key_generated_at "
                "FROM workers ORDER BY revoked ASC, COALESCE(last_seen_at, created_at) DESC, id DESC"
            ).fetchall()
        return [
            {
                "id": int(r["id"]), "device_id": str(r["device_id"]),
                "device_name": str(r["device_name"]), "user_name": str(r["user_name"] or ""),
                "platform": str(r["platform"]), "pairing_mode": str(r["pairing_mode"]),
                "last_ip": str(r["last_ip"] or ""), "last_seen_at": str(r["last_seen_at"] or ""),
                "created_at": str(r["created_at"] or ""),
                "revoked": bool(int(r["revoked"] or 0)),
                "status": str(r["status"] or ("revoked" if int(r["revoked"] or 0) else "active")),
                "api_key_prefix": str(r["api_key_prefix"] or ""),
                "key_generated_at": str(r["key_generated_at"] or ""),
            }
            for r in rows
        ]

    def revoke_worker(self, worker_id: int) -> bool:
        with self._lock:
            cur = self.con.execute(
                "UPDATE workers SET revoked=1, status='revoked' WHERE id=?", (int(worker_id),)
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_worker_by_api_key(self, raw_key: str) -> bool:
        key = str(raw_key or "").strip()
        if not key:
            return False
        kh = self._hash_api_key(key)
        with self._lock:
            cur = self.con.execute(
                "UPDATE workers SET revoked=1, status='revoked' WHERE api_key_hash=?", (kh,)
            )
            self.con.commit()
            return cur.rowcount > 0

    def revoke_worker_by_token(self, raw_token: str) -> bool:
        tok = str(raw_token or "").strip()
        if not tok:
            return False
        th = self._hash_token(tok)
        with self._lock:
            cur = self.con.execute(
                "UPDATE workers SET revoked=1, status='revoked' WHERE token_hash=?", (th,)
            )
            self.con.commit()
            return cur.rowcount > 0
