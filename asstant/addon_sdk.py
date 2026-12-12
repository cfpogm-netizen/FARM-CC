"""Safe Addon Bridge SDK (``asstant/addon_sdk.py``).

Provides addons inside ``Addons/<addon_id>/`` with a clean, permission-checked
bridge to:
  * read-only core farm datasets and SELECT-only queries (``sdk.farm``),
    never mutating core schemas, accounting, or stock ledgers directly;
  * an isolated SQLite database under ``Addons/<addon_id>/data/`` (``sdk.db``);
  * sandboxed assets inside ``Addons/<addon_id>/assets/`` (``sdk.assets``);
  * AI Office Markdown notes under ``asstant/ai_office/`` (``sdk.office``);
  * optional validated core proposals (e.g. creating a farm notification) when
    explicitly permitted by ``config.cfg`` (``propose_farm_event``).

Zero Qt imports.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from . import ai_harness as _harness

VALID_PERMISSIONS = frozenset({
    "read_farm",
    "read_serial",
    "read_network",
    "write_office",
    "propose_farm_event",
})

_SELECT_START_RE = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
_FORBIDDEN_SQL_RE = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|REINDEX)\b",
    re.IGNORECASE,
)
_SENSITIVE_TABLE_RE = re.compile(
    r"\b(settings|sqlite_master|sqlite_schema|sqlite_temp_master|sqlite_temp_schema|"
    r"ai_providers|mobile_clients|ai_harness_approvals|ai_harness_steps|ai_harness_sessions|ai_code_edits)\b",
    re.IGNORECASE,
)
_ISOLATED_DB_FORBIDDEN_RE = re.compile(r"\b(ATTACH|DETACH)\b", re.IGNORECASE)


class AddonPermissionError(PermissionError):
    """Raised when an addon invokes a bridge capability not declared in config.cfg."""


class IsolatedAddonDB:
    """SQLite helper scoped strictly to ``Addons/<addon_id>/data/<db_name>``."""

    def __init__(self, db_path: Path):
        self.path = db_path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _guard_sql(self, sql: str) -> str:
        text = str(sql or "")
        if _ISOLATED_DB_FORBIDDEN_RE.search(text):
            raise _harness.HarnessSecurityError("ATTACH/DETACH est interdit dans la base isolée d'un addon.")
        return text

    def connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(str(self.path), timeout=5.0)
        con.row_factory = sqlite3.Row
        return con

    def executescript(self, sql: str) -> None:
        text = self._guard_sql(sql)
        with self.connect() as con:
            con.executescript(text)
            con.commit()

    def execute(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
        text = self._guard_sql(sql)
        with self.connect() as con:
            cur = con.execute(text, tuple(params))
            con.commit()
            return int(cur.lastrowid or 0)

    def query(self, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> list[dict[str, Any]]:
        with self.connect() as con:
            rows = con.execute(sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]


class ReadOnlyFarmBridge:
    """Read-only bridge to core farm datasets (requires ``read_farm`` scope)."""

    def __init__(self, core_db: Any, api: Any | None, permissions: frozenset[str]):
        self._core_db = core_db
        self._api = api
        self._perms = permissions

    def _require(self) -> None:
        if "read_farm" not in self._perms:
            raise AddonPermissionError("Permission 'read_farm' non déclarée dans config.cfg.")

    def catalog(self) -> dict[str, Any]:
        self._require()
        from backend.agents import agent_catalog
        cat, _desc = agent_catalog.build_catalog(self._core_db, self._api, None)
        return cat

    def snapshot(self, categories: list[str] | None = None,
                 per_dataset_limit: int = 20) -> dict[str, Any]:
        self._require()
        from backend.agents import agent_provider
        payload: dict[str, Any] = {
            "per_dataset_limit": max(1, min(int(per_dataset_limit or 20), 200)),
            "max_total_bytes": 128 * 1024,
            "include_sensitive": False,
        }
        if categories:
            payload["categories"] = [str(c) for c in categories]
        return agent_provider.build_snapshot(self._core_db, self._api, None, payload)

    def query(self, requests: list[dict[str, Any]]) -> dict[str, Any]:
        self._require()
        from backend.agents import agent_provider
        return agent_provider.query_datasets(self._core_db, self._api, None, {
            "requests": requests or [],
            "max_total_bytes": 128 * 1024,
        })

    def select(self, sql: str, params: tuple[Any, ...] | list[Any] = (), limit: int = 200) -> list[dict[str, Any]]:
        """Execute a strictly SELECT-only query on a read-only snapshot of core DB."""
        self._require()
        text = str(sql or "").strip()
        # Strip a single trailing semicolon if present, forbid multi-statements
        if text.endswith(";"):
            text = text[:-1].strip()
        if not text or ";" in text:
            raise ValueError("Une seule requête SELECT est autorisée.")
        if "--" in text or "/*" in text:
            raise ValueError("Les commentaires SQL ne sont pas autorisés dans les requêtes d'addon.")
        if not _SELECT_START_RE.match(text) or _FORBIDDEN_SQL_RE.search(text):
            raise ValueError("Seules les requêtes SELECT en lecture seule sont autorisées.")
        if _SENSITIVE_TABLE_RE.search(text):
            raise AddonPermissionError(
                "Table protégée inaccessible via sdk.farm.select ; utilisez sdk.farm.query([{'dataset_id': 'farm_settings_public'}])."
            )
        from backend.agents.agent_catalog import open_readonly_snapshot
        cap = max(1, min(int(limit or 200), 1000))
        with open_readonly_snapshot(self._core_db) as (con, _is_ro):
            rows = con.execute(text, tuple(params)).fetchmany(cap)
            return [dict(r) for r in rows]


class OfficeBridge:
    """Sandboxed access to ``asstant/ai_office/`` Markdown notes."""

    def __init__(self, permissions: frozenset[str], office_root: Path = _harness.OFFICE_ROOT):
        self._perms = permissions
        self._root = office_root

    def list_notes(self, category: str | None = None) -> list[dict[str, Any]]:
        return _harness.list_office_files(office_root=self._root, category=category)

    def read_note(self, rel_path: str) -> dict[str, Any]:
        return _harness.read_office_file(rel_path, office_root=self._root)

    def write_note(self, rel_path: str, content: str, category: str = "analysis") -> dict[str, Any]:
        if "write_office" not in self._perms:
            raise AddonPermissionError("Permission 'write_office' non déclarée dans config.cfg.")
        return _harness.write_office_file(rel_path, content, category=category, office_root=self._root)


class AssetsBridge:
    """Read-only asset access strictly within ``Addons/<addon_id>/assets/``."""

    def __init__(self, assets_dir: Path):
        self._dir = assets_dir

    def read_text(self, rel_path: str) -> str:
        target = _harness.resolve_safe_path(self._dir, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"Ressource introuvable : {rel_path}")
        return target.read_text(encoding="utf-8", errors="replace")

    def read_json(self, rel_path: str) -> Any:
        return json.loads(self.read_text(rel_path))

    def list_files(self) -> list[str]:
        if not self._dir.is_dir():
            return []
        root_res = self._dir.resolve()
        return sorted(
            p.relative_to(root_res).as_posix()
            for p in root_res.rglob("*")
            if p.is_file() and not p.is_symlink()
        )


class PreloadBridge:
    """Read-only compatibility facade for UI and code preload templates."""

    @property
    def frontend(self):
        from frontend import ui_preload
        return ui_preload

    @property
    def backend(self):
        from backend import code_preload
        return code_preload

    @property
    def default_values(self):
        from backend.code_preload import default_values
        return default_values

    def list_ui_blocks(self) -> list[dict[str, Any]]:
        return self.frontend.list_ui_blocks()

    def get_ui_block(self, name: str) -> dict[str, Any] | None:
        return self.frontend.get_ui_block_spec(name)

    def compose_defaults(self) -> dict[str, Any]:
        return self.default_values.compose_app_defaults()

    def get_animal_profile(self, code: str, animal_type: dict | None = None) -> dict[str, Any]:
        return self.default_values.get_animal_default_profile(code, animal_type)


class AddonSDK:
    """Unified Bridge SDK instance injected into an addon backend call."""

    def __init__(
        self,
        *,
        addon_id: str,
        addon_dir: Path,
        data_db_path: Path,
        assets_dir: Path,
        permissions: frozenset[str],
        core_db: Any,
        api: Any | None = None,
        office_root: Path = _harness.OFFICE_ROOT,
        sandbox_data_root: Path | None = None,
    ):
        aid = _harness.validate_addon_id(addon_id)
        root_res = addon_dir.resolve()
        db_root_res = sandbox_data_root.resolve() if sandbox_data_root is not None else root_res
        db_res = data_db_path.resolve()
        assets_res = assets_dir.resolve()
        try:
            db_res.relative_to(db_root_res)
            assets_res.relative_to(root_res)
        except ValueError as exc:
            raise _harness.HarnessSecurityError(f"Chemin addon hors sandbox : {aid}") from exc
        clean_perms = frozenset(str(p) for p in (permissions or ()) if str(p) in VALID_PERMISSIONS)
        self.addon_id = aid
        self.addon_dir = root_res
        self.data_dir = db_res.parent
        self.assets_dir = assets_res
        self.permissions = clean_perms
        self.db = IsolatedAddonDB(db_res)
        self.farm = ReadOnlyFarmBridge(core_db, api, clean_perms)
        self.office = OfficeBridge(clean_perms, office_root=office_root)
        self.assets = AssetsBridge(assets_res)
        self.preload = PreloadBridge()
        self._core_db = core_db
        self._api = api

    def probe_hardware(self) -> dict[str, Any]:
        if "read_serial" not in self.permissions and "read_network" not in self.permissions:
            raise AddonPermissionError("Permission 'read_serial' ou 'read_network' requise.")
        return _harness.probe_hardware()

    def notify_farm(self, title: str, message: str, severity: str = "info") -> dict[str, Any]:
        """Log a safe notification entry into core DB if ``propose_farm_event`` is granted."""
        if "propose_farm_event" not in self.permissions:
            raise AddonPermissionError("Permission 'propose_farm_event' non déclarée dans config.cfg.")
        sev = severity if severity in ("info", "warning", "critical") else "info"
        key = f"addon:{self.addon_id}:{title[:40]}"
        if hasattr(self._core_db, "create_notification"):
            nid = self._core_db.create_notification(
                alert_key=key,
                category="addon",
                severity=sev,
                title=str(title or self.addon_id)[:120],
                message=str(message or "")[:500],
            )
            return {"notified": True, "notification_id": nid}
        return {"notified": False}
