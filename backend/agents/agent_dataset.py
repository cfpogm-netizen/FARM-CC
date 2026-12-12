"""Secure, targeted dataset inspection and partial-update engine for Agent Mode.

Exposes controlled access to ``code/server/asstant/dataset/`` so authorized
Agent Mode clients (Gemini, Claude, OpenAI) can:
  1. Check the full dataset inventory and validation health (``build_dataset_index``)
  2. Read specific files, JSON paths, filtered records, or search across files (``read_dataset_part``)
  3. Apply targeted partial updates with SHA-256 optimistic locking, dry-run diffing,
     staged tree validation, atomic writes, and live knowledge reload (``update_dataset_part``)

Strictly zero Qt imports and strict path confinement inside ``asstant/dataset/``.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import agent_catalog

_DATASET_WRITE_LOCK = threading.RLock()

READABLE_EXTENSIONS = frozenset({".json", ".md", ".txt"})
EDITABLE_EXTENSIONS = frozenset({".json", ".md", ".txt"})
READONLY_FILENAMES = frozenset({"bot_knowledge.json", "manual_catalog.json"})
BLOCKED_DIRS = frozenset({"__pycache__", ".pytest_cache", ".git", ".venv", "node_modules", ".mypy_cache"})
BLOCKED_EXTENSIONS = frozenset({
    ".py", ".pyc", ".pyo", ".db", ".sqlite", ".sqlite3", ".bin", ".enc",
    ".key", ".pem", ".env", ".joblib", ".pkl", ".dll", ".exe", ".so",
    ".sh", ".bat", ".ini", ".log",
})

ALLOWED_CREATE_PREFIXES = (
    "Fodder/",
    "Fodder cultivation/",
    "tools/",
    "french/knowledge/",
    "french/responds/",
    "french/reports/",
    "arabic/knowledge/",
    "arabic/responds/",
    "arabic/reports/",
    "english/knowledge/",
    "english/responds/",
    "english/reports/",
    "health_system/health_engine/seed/",
)

_REPORT_BLOCK_RE = re.compile(r"<!--\s*block:([a-zA-Z0-9_]+)\s*-->")
_MD_HEADING_RE = re.compile(r"^\s{0,3}#{1,4}\s+(.+?)\s*$", re.MULTILINE)
_BRACKET_EXPR_RE = re.compile(r"^([^\[\]]+)\[([^\[\]]+)\]$")

# Hard structural errors vs cross-file parity warnings that may occur mid-batch
_PARITY_WARNING_MARKERS = (
    "parity mismatch",
    "no phrases for",
    "placeholder mismatch across active languages",
    "/reports/",
)


class DatasetAccessError(Exception):
    """Structured HTTP-mapped error for /api/mobile/agent/dataset/*."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.message = message
        self.details = details or {}


def resolve_dataset_root(api: Any | None = None) -> Path:
    if api is not None and callable(getattr(api, "_dataset_root", None)):
        return Path(api._dataset_root()).resolve()
    return (Path(__file__).resolve().parent.parent.parent / "asstant" / "dataset").resolve()


def _client_permissions(db: Any, client: dict[str, Any] | None) -> tuple[bool, list[str]]:
    cfg = db.settings()
    global_enabled = bool(int(cfg.get("mobile_agent_enabled", 1) or 0))
    client_enabled = True if client is None else bool(client.get("agent_enabled", True))
    scopes = list(client.get("agent_scopes") or ["full"]) if client else ["full"]
    return global_enabled and client_enabled, scopes


def check_dataset_permission(
    db: Any,
    client: dict[str, Any] | None,
    *,
    write: bool = False,
) -> list[str]:
    enabled, scopes = _client_permissions(db, client)
    if not enabled:
        raise DatasetAccessError(
            409,
            "agent_disabled_for_client",
            "Agent Mode dataset access is disabled for this client.",
        )
    norm_scopes = {str(s).strip().lower() for s in scopes if str(s).strip()}
    if not norm_scopes:
        raise DatasetAccessError(
            403,
            "insufficient_agent_scope",
            "Client has no granted Agent Mode scopes.",
            {"required_scope": "full" if write else "operational"},
        )
    if write and "full" not in norm_scopes:
        raise DatasetAccessError(
            403,
            "insufficient_agent_scope",
            "Client requires 'full' scope to modify dataset files.",
            {"required_scope": "full"},
        )
    return scopes


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _normalize_rel_path(raw_path: str) -> str:
    cleaned = str(raw_path or "").strip().replace("\\", "/").lstrip("/")
    if not cleaned or "\x00" in cleaned:
        raise DatasetAccessError(400, "invalid_dataset_path", "Dataset path is required.")
    if re.match(r"^[A-Za-z]:", cleaned):
        raise DatasetAccessError(400, "invalid_dataset_path", "Drive-qualified paths are not allowed.")
    parts = [p for p in cleaned.split("/") if p != ""]
    if not parts or any(p in {".", ".."} for p in parts):
        raise DatasetAccessError(400, "invalid_dataset_path", "Path traversal segments are not allowed.")
    if any(p in BLOCKED_DIRS for p in parts):
        raise DatasetAccessError(403, "invalid_dataset_path", "Access to internal cache directories is blocked.")
    return "/".join(parts)


def resolve_safe_dataset_file(
    root: Path,
    raw_path: str,
    *,
    for_write: bool = False,
    allow_create: bool = False,
) -> tuple[Path, str]:
    rel = _normalize_rel_path(raw_path)
    root_resolved = root.resolve()
    candidate = root_resolved / rel

    # Reject symlinks along existing chain
    cur = root_resolved
    for part in rel.split("/"):
        cur = cur / part
        if cur.exists() and cur.is_symlink():
            raise DatasetAccessError(403, "invalid_dataset_path", "Symlinks inside dataset are not permitted.")

    try:
        resolved = candidate.resolve()
    except OSError as exc:
        raise DatasetAccessError(400, "invalid_dataset_path", f"Unresolvable path: {exc}") from exc

    if not resolved.is_relative_to(root_resolved) or resolved == root_resolved:
        raise DatasetAccessError(403, "invalid_dataset_path", "Path escapes dataset root.")

    ext = resolved.suffix.lower()
    if ext in BLOCKED_EXTENSIONS or ext not in READABLE_EXTENSIONS:
        raise DatasetAccessError(
            403,
            "unsupported_dataset_file",
            f"File extension '{ext or '<none>'}' is not accessible in dataset tools.",
        )

    if for_write:
        if ext not in EDITABLE_EXTENSIONS:
            raise DatasetAccessError(403, "dataset_file_readonly", f"Extension '{ext}' is read-only.")
        if rel in READONLY_FILENAMES:
            raise DatasetAccessError(
                403,
                "dataset_file_readonly",
                f"'{rel}' is a legacy fallback file. Edit the modular source files under tools/, <lang>/, Fodder/, or Fodder cultivation/ instead.",
            )
        if not resolved.exists():
            if not allow_create:
                raise DatasetAccessError(404, "dataset_file_not_found", f"Dataset file '{rel}' does not exist.")
            if not any(rel.startswith(prefix) for prefix in ALLOWED_CREATE_PREFIXES):
                raise DatasetAccessError(
                    403,
                    "dataset_create_forbidden",
                    f"Creating new files at '{rel}' is not permitted outside modular dataset folders.",
                )
    else:
        if not resolved.is_file():
            raise DatasetAccessError(404, "dataset_file_not_found", f"Dataset file '{rel}' does not exist.")

    return resolved, rel


def _classify_file(rel: str) -> str:
    if rel == "config.json":
        return "config"
    if rel in READONLY_FILENAMES:
        return "legacy_fallback"
    if rel.startswith("tools/"):
        return "tools"
    if rel.startswith("Fodder/"):
        return "fodder"
    if rel.startswith("Fodder cultivation/"):
        return "fodder_cultivation"
    if rel.startswith("health_system/"):
        if rel.endswith(".json"):
            return "health_seed"
        return "docs"
    parts = rel.split("/")
    if len(parts) >= 2 and parts[0] in {"french", "arabic", "english"}:
        if parts[1] == "training.json":
            return "training"
        if parts[1] == "responds":
            return "responds"
        if parts[1] == "reports":
            return "reports"
        if parts[1] == "knowledge":
            return "knowledge"
    if rel.endswith(".md") or rel.endswith(".txt"):
        return "docs"
    return "other"


def _file_format(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".json":
        return "json"
    if ext == ".md":
        return "markdown"
    return "text"


def _extract_sample_key(item: Any) -> str | None:
    if not isinstance(item, dict):
        return None
    for key in ("card_id", "intent_id", "rule_id", "id", "code", "feed_id", "crop_id", "key", "name", "title"):
        val = item.get(key)
        if isinstance(val, (str, int)) and str(val).strip():
            return str(val).strip()
    return None


def _summarize_json(data: Any) -> dict[str, Any]:
    if isinstance(data, dict):
        top_keys = list(data.keys())[:24]
        item_counts: dict[str, int] = {}
        sample_keys: dict[str, list[str]] = {}
        for k, v in data.items():
            if isinstance(v, list):
                item_counts[k] = len(v)
                samples = [s for s in (_extract_sample_key(el) for el in v[:12]) if s]
                if samples:
                    sample_keys[k] = samples
            elif isinstance(v, dict):
                item_counts[k] = len(v)
                if len(v) > 0:
                    sample_keys[k] = [str(sk) for sk in list(v.keys())[:12]]
        out: dict[str, Any] = {"root_type": "object", "top_keys": top_keys}
        if item_counts:
            out["item_counts"] = item_counts
        if sample_keys:
            out["sample_keys"] = sample_keys
        return out
    if isinstance(data, list):
        samples = [s for s in (_extract_sample_key(el) for el in data[:12]) if s]
        return {"root_type": "array", "length": len(data), **({"sample_keys": samples} if samples else {})}
    return {"root_type": type(data).__name__}


def _summarize_text(text: str, fmt: str) -> dict[str, Any]:
    lines = text.splitlines()
    out: dict[str, Any] = {"line_count": len(lines)}
    if fmt == "markdown":
        blocks = _REPORT_BLOCK_RE.findall(text)
        if blocks:
            out["blocks"] = blocks
        headings = _MD_HEADING_RE.findall(text)[:10]
        if headings:
            out["headings"] = headings
    return out


def _iter_dataset_files(root: Path):
    if not root.is_dir():
        return
    root_resolved = root.resolve()
    for dirpath, dirnames, filenames in os.walk(root_resolved):
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in BLOCKED_DIRS and not Path(dirpath, d).is_symlink()
        )
        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            if fpath.is_symlink():
                continue
            ext = fpath.suffix.lower()
            if ext in BLOCKED_EXTENSIONS or ext not in READABLE_EXTENSIONS:
                continue
            rel = fpath.relative_to(root_resolved).as_posix()
            if any(part in BLOCKED_DIRS for part in rel.split("/")):
                continue
            yield fpath, rel


def _run_tree_validation(root: Path) -> dict[str, Any]:
    from asstant.farm_bot.validation import validate_dataset_tree
    val = validate_dataset_tree(root)
    issues = list(val.get("issues") or [])
    return {
        "present": bool(val.get("present")),
        "valid": len(issues) == 0,
        "issues_count": len(issues),
        "issues": issues[:30],
        "active_languages": list(val.get("active_languages") or []),
        "intents": val.get("intents"),
        "knowledge_cards": val.get("knowledge_cards"),
        "reference_packs": val.get("reference_packs") or {},
    }


def build_dataset_index(
    db: Any,
    api: Any | None = None,
    client: dict[str, Any] | None = None,
    *,
    category: str | None = None,
    include_validation: bool = True,
) -> dict[str, Any]:
    check_dataset_permission(db, client, write=False)
    cfg = db.settings()
    farm_id = str(cfg.get("farm_id") or "farm_local").strip() or "farm_local"
    root = resolve_dataset_root(api)

    cat_filter = str(category or "").strip().lower()
    files: list[dict[str, Any]] = []
    category_counts: dict[str, int] = {}
    editable_count = 0

    for fpath, rel in _iter_dataset_files(root):
        cat = _classify_file(rel)
        category_counts[cat] = category_counts.get(cat, 0) + 1
        editable = rel not in READONLY_FILENAMES and fpath.suffix.lower() in EDITABLE_EXTENSIONS
        if editable:
            editable_count += 1
        if cat_filter and cat != cat_filter:
            continue
        raw_bytes = fpath.read_bytes()
        stat = fpath.stat()
        fmt = _file_format(fpath)
        summary: dict[str, Any]
        if fmt == "json":
            try:
                parsed = json.loads(raw_bytes.decode("utf-8"))
                summary = _summarize_json(parsed)
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                summary = {"parse_error": str(exc)}
        else:
            summary = _summarize_text(raw_bytes.decode("utf-8", errors="replace"), fmt)

        files.append({
            "path": rel,
            "category": cat,
            "format": fmt,
            "editable": editable,
            "size_bytes": len(raw_bytes),
            "sha256": _sha256_bytes(raw_bytes),
            "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            "summary": summary,
        })

    validation = _run_tree_validation(root) if (include_validation and root.is_dir()) else None

    return {
        "farm_id": farm_id,
        "dataset_present": root.is_dir(),
        "total_files": sum(category_counts.values()),
        "returned_files": len(files),
        "editable_files": editable_count,
        "categories": category_counts,
        "files": files,
        "validation": validation,
    }


def _parse_selector(expr: str) -> tuple[str, str]:
    if "=" not in expr:
        raise DatasetAccessError(400, "invalid_json_path", f"Selector '[{expr}]' must be key=value.")
    k, v = expr.split("=", 1)
    k = k.strip()
    v = v.strip()
    if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
        v = v[1:-1]
    if not k:
        raise DatasetAccessError(400, "invalid_json_path", f"Selector '[{expr}]' is missing key name.")
    return k, v


def _tokenize_json_path(json_path: str | None) -> list[dict[str, Any]]:
    raw = str(json_path or "").strip()
    if not raw:
        return []
    # Support JSONPointer-style leading slash ("/a/b/0") as well as dotted/bracket ("a.b[0]")
    if raw.startswith("/"):
        raw = ".".join(part for part in raw.lstrip("/").split("/") if part != "")

    tokens: list[dict[str, Any]] = []
    # Split on '.' outside brackets
    parts: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in raw:
        if ch == "[":
            depth += 1
            buf.append(ch)
        elif ch == "]":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif ch == "." and depth == 0:
            if buf:
                parts.append("".join(buf))
                buf = []
        else:
            buf.append(ch)
    if buf:
        parts.append("".join(buf))

    for part in parts:
        part = part.strip()
        if not part:
            continue
        m = _BRACKET_EXPR_RE.match(part)
        if m:
            key_name = m.group(1).strip()
            inner = m.group(2).strip()
            if key_name:
                tokens.append({"kind": "key", "key": key_name})
            if inner.isdigit():
                tokens.append({"kind": "index", "index": int(inner)})
            else:
                mk, mv = _parse_selector(inner)
                tokens.append({"kind": "match", "match_key": mk, "match_value": mv})
        elif part.startswith("[") and part.endswith("]"):
            inner = part[1:-1].strip()
            if inner.isdigit():
                tokens.append({"kind": "index", "index": int(inner)})
            else:
                mk, mv = _parse_selector(inner)
                tokens.append({"kind": "match", "match_key": mk, "match_value": mv})
        elif part.isdigit():
            tokens.append({"kind": "index", "index": int(part)})
        else:
            tokens.append({"kind": "key", "key": part})
    return tokens


def _navigate_json_read(data: Any, json_path: str | None) -> Any:
    tokens = _tokenize_json_path(json_path)
    cur = data
    for tok in tokens:
        kind = tok["kind"]
        if kind == "key":
            k = tok["key"]
            if isinstance(cur, dict) and k in cur:
                cur = cur[k]
            else:
                raise DatasetAccessError(404, "json_path_not_found", f"Key '{k}' not found in dataset JSON.")
        elif kind == "index":
            idx = tok["index"]
            if isinstance(cur, list) and 0 <= idx < len(cur):
                cur = cur[idx]
            elif isinstance(cur, dict) and str(idx) in cur:
                cur = cur[str(idx)]
            else:
                raise DatasetAccessError(404, "json_path_not_found", f"Index [{idx}] out of range.")
        elif kind == "match":
            mk, mv = tok["match_key"], tok["match_value"]
            if not isinstance(cur, list):
                raise DatasetAccessError(400, "invalid_json_path", f"Selector [{mk}={mv}] requires a list target.")
            found = next((el for el in cur if isinstance(el, dict) and str(el.get(mk, "")) == mv), None)
            if found is None:
                found = next(
                    (el for el in cur if isinstance(el, dict) and str(el.get(mk, "")).lower() == mv.lower()),
                    None,
                )
            if found is None:
                raise DatasetAccessError(404, "json_path_not_found", f"No element matching {mk}={mv}.")
            cur = found
    return cur


def _parse_json_or_scalar(raw: Any) -> Any:
    if not isinstance(raw, str):
        return raw
    txt = raw.strip()
    if not txt:
        return ""
    try:
        return json.loads(txt)
    except json.JSONDecodeError:
        return raw


def _build_match_dict(spec: dict[str, Any]) -> dict[str, Any]:
    raw_match = spec.get("match")
    if isinstance(raw_match, dict) and raw_match:
        return dict(raw_match)
    raw_match_json = spec.get("match_json")
    if isinstance(raw_match_json, str) and raw_match_json.strip():
        try:
            parsed = json.loads(raw_match_json)
            if isinstance(parsed, dict) and parsed:
                return parsed
        except json.JSONDecodeError as exc:
            raise DatasetAccessError(400, "invalid_request", f"Invalid match_json: {exc}") from exc
    mk = str(spec.get("match_key") or "").strip()
    if mk and "match_value" in spec and spec.get("match_value") is not None:
        return {mk: spec.get("match_value")}
    return {}


def _item_matches(item: Any, match_dict: dict[str, Any]) -> bool:
    if not match_dict:
        return True
    if not isinstance(item, dict):
        return False
    for k, v in match_dict.items():
        if k not in item:
            return False
        iv = item.get(k)
        if iv == v:
            continue
        if str(iv).strip().lower() == str(v).strip().lower():
            continue
        return False
    return True


def _extract_md_blocks(text: str) -> list[dict[str, str]]:
    matches = list(_REPORT_BLOCK_RE.finditer(text))
    blocks: list[dict[str, str]] = []
    for i, m in enumerate(matches):
        name = m.group(1)
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip("\r\n")
        blocks.append({"block": name, "content": body})
    return blocks


def _search_across_dataset(
    root: Path,
    search: str,
    *,
    category: str | None = None,
    limit: int = 25,
) -> dict[str, Any]:
    needle = search.strip().lower()
    cat_filter = str(category or "").strip().lower()
    lim = max(1, min(60, int(limit or 25)))
    hits: list[dict[str, Any]] = []

    for fpath, rel in _iter_dataset_files(root):
        cat = _classify_file(rel)
        if cat_filter and cat != cat_filter:
            continue
        raw_bytes = fpath.read_bytes()
        text = raw_bytes.decode("utf-8", errors="replace")
        if needle not in text.lower():
            continue
        fmt = _file_format(fpath)
        locations: list[str] = []
        if fmt == "json":
            try:
                doc = json.loads(text)
                if isinstance(doc, dict):
                    for k, v in doc.items():
                        if needle in k.lower():
                            locations.append(k)
                        elif isinstance(v, list):
                            for idx, el in enumerate(v):
                                if needle in json.dumps(el, ensure_ascii=False).lower():
                                    sk = _extract_sample_key(el)
                                    locations.append(f"{k}[{sk or idx}]")
                                    if len(locations) >= 8:
                                        break
                        elif isinstance(v, dict):
                            for sk, sv in v.items():
                                if needle in str(sk).lower() or needle in json.dumps(sv, ensure_ascii=False).lower():
                                    locations.append(f"{k}.{sk}")
                                    if len(locations) >= 8:
                                        break
                        if len(locations) >= 8:
                            break
            except json.JSONDecodeError:
                pass
        else:
            for lineno, line in enumerate(text.splitlines(), 1):
                if needle in line.lower():
                    locations.append(f"line:{lineno}")
                    if len(locations) >= 8:
                        break

        idx_pos = text.lower().find(needle)
        start = max(0, idx_pos - 100)
        end = min(len(text), idx_pos + len(needle) + 140)
        snippet = text[start:end].replace("\n", " ").strip()
        hits.append({
            "path": rel,
            "category": cat,
            "format": fmt,
            "editable": rel not in READONLY_FILENAMES,
            "sha256": _sha256_bytes(raw_bytes),
            "locations": locations[:8],
            "snippet": snippet,
        })
        if len(hits) >= lim:
            break

    return {
        "mode": "search",
        "search": search,
        "category": cat_filter or None,
        "returned_matches": len(hits),
        "matches": hits,
    }


def _truncate_json_payload(val: Any, max_chars: int) -> tuple[Any, bool]:
    encoded = json.dumps(val, ensure_ascii=False)
    if len(encoded) <= max_chars:
        return val, False
    if isinstance(val, list):
        kept: list[Any] = []
        for item in val:
            candidate = kept + [item]
            if len(json.dumps(candidate, ensure_ascii=False)) > max_chars:
                break
            kept.append(item)
        if not kept and val:
            # Trim single oversized item string
            return json.loads(json.dumps(val[0], ensure_ascii=False)[:max(200, max_chars - 50)]), True
        return kept, True
    if isinstance(val, dict):
        kept_dict: dict[str, Any] = {}
        for k, v in val.items():
            candidate = {**kept_dict, k: v}
            if len(json.dumps(candidate, ensure_ascii=False)) > max_chars:
                break
            kept_dict[k] = v
        if not kept_dict and val:
            first_k = next(iter(val))
            s = json.dumps(val[first_k], ensure_ascii=False)[:max(200, max_chars - 80)]
            return {first_k: s + "..."}, True
        return kept_dict, True
    if isinstance(val, str):
        return val[:max_chars], True
    return val, True


def read_dataset_part(
    db: Any,
    api: Any | None = None,
    client: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    check_dataset_permission(db, client, write=False)
    req = dict(body or {})
    root = resolve_dataset_root(api)
    raw_path = str(req.get("path") or "").strip()
    search = str(req.get("search") or "").strip()
    category = str(req.get("category") or "").strip() or None
    max_chars = max(1000, min(120_000, int(req.get("max_chars") or 24_000)))
    offset = max(0, int(req.get("offset") or 0))
    limit = max(1, min(200, int(req.get("limit") or 50)))

    if not raw_path:
        if search:
            return _search_across_dataset(root, search, category=category, limit=limit)
        raise DatasetAccessError(400, "invalid_request", "Provide either 'path' to read a file/section or 'search' to search across datasets.")

    fpath, rel = resolve_safe_dataset_file(root, raw_path, for_write=False)
    raw_bytes = fpath.read_bytes()
    file_sha = _sha256_bytes(raw_bytes)
    fmt = _file_format(fpath)
    cat = _classify_file(rel)
    editable = rel not in READONLY_FILENAMES

    if fmt == "json":
        try:
            doc = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise DatasetAccessError(500, "corrupt_dataset_json", f"Invalid JSON in '{rel}': {exc}") from exc

        json_path = str(req.get("json_path") or "").strip() or None
        target = _navigate_json_read(doc, json_path) if json_path else doc

        match_dict = _build_match_dict(req)
        fields = [str(f).strip() for f in (req.get("fields") or []) if str(f).strip()]
        total_items: int | None = None
        truncated = False

        if isinstance(target, list):
            filtered = [el for el in target if _item_matches(el, match_dict)] if match_dict else list(target)
            if search:
                needle = search.lower()
                filtered = [el for el in filtered if needle in json.dumps(el, ensure_ascii=False).lower()]
            total_items = len(filtered)
            sliced = filtered[offset:offset + limit]
            if fields:
                sliced = [
                    {k: el[k] for k in fields if k in el} if isinstance(el, dict) else el
                    for el in sliced
                ]
            sliced, char_trunc = _truncate_json_payload(sliced, max_chars)
            truncated = char_trunc or (offset + len(sliced) < total_items)
            data_out: Any = sliced
            returned_items = len(sliced) if isinstance(sliced, list) else 1
        elif isinstance(target, dict):
            entries = list(target.items())
            if match_dict:
                entries = [
                    (k, v) for k, v in entries
                    if (str(k) == str(match_dict.get("key", k)) and (not isinstance(v, dict) or _item_matches(v, {mk: mv for mk, mv in match_dict.items() if mk != "key"})))
                ]
            if search:
                needle = search.lower()
                entries = [
                    (k, v) for k, v in entries
                    if needle in str(k).lower() or needle in json.dumps(v, ensure_ascii=False).lower()
                ]
            if fields:
                field_set = set(fields)
                entries = [(k, v) for k, v in entries if k in field_set]
            total_items = len(entries)
            sliced_entries = dict(entries[offset:offset + limit])
            sliced_entries, char_trunc = _truncate_json_payload(sliced_entries, max_chars)
            truncated = char_trunc or (offset + len(sliced_entries) < total_items)
            data_out = sliced_entries
            returned_items = len(sliced_entries) if isinstance(sliced_entries, dict) else 1
        else:
            data_out, truncated = _truncate_json_payload(target, max_chars)
            returned_items = 1

        return {
            "mode": "read",
            "path": rel,
            "category": cat,
            "format": fmt,
            "editable": editable,
            "sha256": file_sha,
            "size_bytes": len(raw_bytes),
            "json_path": json_path,
            "total_items": total_items,
            "returned_items": returned_items,
            "truncated": truncated,
            "data": data_out,
        }

    # Markdown or plain text
    text = raw_bytes.decode("utf-8", errors="replace")
    blocks = _extract_md_blocks(text) if fmt == "markdown" else []
    block_name = str(req.get("block") or req.get("json_path") or "").strip()
    if block_name and fmt == "markdown":
        found = next((b for b in blocks if b["block"] == block_name), None)
        if found is None:
            raise DatasetAccessError(404, "block_not_found", f"Block '{block_name}' not found in '{rel}'.")
        content = found["content"]
        trunc = len(content) > max_chars
        return {
            "mode": "read",
            "path": rel,
            "category": cat,
            "format": fmt,
            "editable": editable,
            "sha256": file_sha,
            "size_bytes": len(raw_bytes),
            "block": block_name,
            "available_blocks": [b["block"] for b in blocks],
            "truncated": trunc,
            "text": content[:max_chars],
        }

    if search:
        needle = search.lower()
        matching_lines = [
            f"{i}: {line}"
            for i, line in enumerate(text.splitlines(), 1)
            if needle in line.lower()
        ]
        sliced_lines = matching_lines[offset:offset + limit]
        joined = "\n".join(sliced_lines)
        trunc = len(joined) > max_chars or (offset + len(sliced_lines) < len(matching_lines))
        return {
            "mode": "read",
            "path": rel,
            "category": cat,
            "format": fmt,
            "editable": editable,
            "sha256": file_sha,
            "size_bytes": len(raw_bytes),
            "total_items": len(matching_lines),
            "returned_items": len(sliced_lines),
            "available_blocks": [b["block"] for b in blocks],
            "truncated": trunc,
            "text": joined[:max_chars],
        }

    sliced_text = text[offset:offset + max_chars]
    trunc = (offset + len(sliced_text)) < len(text)
    return {
        "mode": "read",
        "path": rel,
        "category": cat,
        "format": fmt,
        "editable": editable,
        "sha256": file_sha,
        "size_bytes": len(raw_bytes),
        "available_blocks": [b["block"] for b in blocks],
        "truncated": trunc,
        "text": sliced_text,
    }


def _deep_merge(target: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(target)
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _resolve_parent_for_write(
    root_doc: Any,
    tokens: list[dict[str, Any]],
    *,
    create_parents: bool = True,
) -> tuple[Any, dict[str, Any]]:
    if not tokens:
        raise DatasetAccessError(400, "invalid_json_path", "Target json_path cannot be empty for this operation.")
    cur = root_doc
    for tok in tokens[:-1]:
        kind = tok["kind"]
        if kind == "key":
            k = tok["key"]
            if not isinstance(cur, dict):
                raise DatasetAccessError(400, "invalid_json_path", f"Expected object before key '{k}'.")
            if k not in cur:
                if create_parents:
                    cur[k] = {}
                else:
                    raise DatasetAccessError(404, "json_path_not_found", f"Parent key '{k}' does not exist.")
            cur = cur[k]
        elif kind == "index":
            idx = tok["index"]
            if not isinstance(cur, list) or not (0 <= idx < len(cur)):
                raise DatasetAccessError(404, "json_path_not_found", f"Index [{idx}] out of range.")
            cur = cur[idx]
        elif kind == "match":
            mk, mv = tok["match_key"], tok["match_value"]
            if not isinstance(cur, list):
                raise DatasetAccessError(400, "invalid_json_path", f"Selector [{mk}={mv}] requires a list target.")
            found = next((el for el in cur if isinstance(el, dict) and str(el.get(mk, "")) == mv), None)
            if found is None:
                found = next(
                    (el for el in cur if isinstance(el, dict) and str(el.get(mk, "")).lower() == mv.lower()),
                    None,
                )
            if found is None:
                raise DatasetAccessError(404, "json_path_not_found", f"No element matching {mk}={mv}.")
            cur = found
    return cur, tokens[-1]


def _extract_op_value(op: dict[str, Any]) -> Any:
    if "value" in op and op["value"] is not None:
        return op["value"]
    if "value_json" in op and op["value_json"] is not None:
        return _parse_json_or_scalar(op["value_json"])
    if "values" in op and op["values"] is not None:
        return op["values"]
    return None


def _apply_json_operations(doc: Any, operations: list[dict[str, Any]]) -> tuple[Any, list[dict[str, Any]]]:
    working = copy.deepcopy(doc)
    changes: list[dict[str, Any]] = []

    for idx, raw_op in enumerate(operations):
        if not isinstance(raw_op, dict):
            raise DatasetAccessError(400, "invalid_operation", f"Operation #{idx} must be an object.")
        op_name = str(raw_op.get("op") or raw_op.get("operation") or "").strip().lower()
        jpath = str(raw_op.get("json_path") or raw_op.get("path") or "").strip()
        create_parents = bool(raw_op.get("create_parents", True))

        if op_name == "set":
            val = _extract_op_value(raw_op)
            tokens = _tokenize_json_path(jpath)
            if not tokens:
                if not isinstance(val, (dict, list)):
                    raise DatasetAccessError(400, "invalid_operation", "Root JSON value must be an object or array.")
                working = copy.deepcopy(val)
                changes.append({"op": "set", "json_path": "<root>"})
                continue
            parent, leaf = _resolve_parent_for_write(working, tokens, create_parents=create_parents)
            if leaf["kind"] == "key":
                if not isinstance(parent, dict):
                    raise DatasetAccessError(400, "invalid_json_path", "Parent of key must be an object.")
                existed = leaf["key"] in parent
                parent[leaf["key"]] = copy.deepcopy(val)
                changes.append({"op": "set", "json_path": jpath, "action": "updated" if existed else "created"})
            elif leaf["kind"] == "index":
                if not isinstance(parent, list) or not (0 <= leaf["index"] < len(parent)):
                    raise DatasetAccessError(404, "json_path_not_found", f"Index [{leaf['index']}] out of range.")
                parent[leaf["index"]] = copy.deepcopy(val)
                changes.append({"op": "set", "json_path": jpath, "action": "updated"})
            elif leaf["kind"] == "match":
                if not isinstance(parent, list):
                    raise DatasetAccessError(400, "invalid_json_path", "Selector target must be a list.")
                mk, mv = leaf["match_key"], leaf["match_value"]
                pos = next((i for i, el in enumerate(parent) if isinstance(el, dict) and str(el.get(mk, "")) == mv), None)
                if pos is None:
                    raise DatasetAccessError(404, "json_path_not_found", f"No element matching {mk}={mv}.")
                parent[pos] = copy.deepcopy(val)
                changes.append({"op": "set", "json_path": jpath, "action": "updated"})

        elif op_name == "merge":
            val = _extract_op_value(raw_op)
            if not isinstance(val, dict):
                raise DatasetAccessError(400, "invalid_operation", "'merge' requires an object value.")
            if not jpath:
                if not isinstance(working, dict):
                    raise DatasetAccessError(400, "invalid_operation", "Cannot merge object into non-object root.")
                working = _deep_merge(working, val)
                changes.append({"op": "merge", "json_path": "<root>", "keys": sorted(val.keys())})
                continue
            tokens = _tokenize_json_path(jpath)
            parent, leaf = _resolve_parent_for_write(working, tokens, create_parents=create_parents)
            if leaf["kind"] == "key":
                if not isinstance(parent, dict):
                    raise DatasetAccessError(400, "invalid_json_path", "Parent must be an object.")
                cur = parent.get(leaf["key"])
                if cur is None and create_parents:
                    cur = {}
                if not isinstance(cur, dict):
                    raise DatasetAccessError(400, "invalid_operation", f"Target at '{jpath}' is not an object.")
                parent[leaf["key"]] = _deep_merge(cur, val)
            elif leaf["kind"] == "index":
                if not isinstance(parent, list) or not (0 <= leaf["index"] < len(parent)) or not isinstance(parent[leaf["index"]], dict):
                    raise DatasetAccessError(400, "invalid_operation", f"Target at '{jpath}' is not an object.")
                parent[leaf["index"]] = _deep_merge(parent[leaf["index"]], val)
            elif leaf["kind"] == "match":
                if not isinstance(parent, list):
                    raise DatasetAccessError(400, "invalid_operation", "Selector target must be a list.")
                mk, mv = leaf["match_key"], leaf["match_value"]
                pos = next((i for i, el in enumerate(parent) if isinstance(el, dict) and str(el.get(mk, "")) == mv), None)
                if pos is None:
                    raise DatasetAccessError(404, "json_path_not_found", f"No element matching {mk}={mv}.")
                parent[pos] = _deep_merge(parent[pos], val)
            changes.append({"op": "merge", "json_path": jpath, "keys": sorted(val.keys())})

        elif op_name == "delete":
            tokens = _tokenize_json_path(jpath)
            parent, leaf = _resolve_parent_for_write(working, tokens, create_parents=False)
            if leaf["kind"] == "key":
                if not isinstance(parent, dict) or leaf["key"] not in parent:
                    raise DatasetAccessError(404, "json_path_not_found", f"Key '{leaf['key']}' does not exist.")
                del parent[leaf["key"]]
            elif leaf["kind"] == "index":
                if not isinstance(parent, list) or not (0 <= leaf["index"] < len(parent)):
                    raise DatasetAccessError(404, "json_path_not_found", f"Index [{leaf['index']}] out of range.")
                parent.pop(leaf["index"])
            elif leaf["kind"] == "match":
                if not isinstance(parent, list):
                    raise DatasetAccessError(400, "invalid_json_path", "Selector target must be a list.")
                mk, mv = leaf["match_key"], leaf["match_value"]
                before = len(parent)
                parent[:] = [el for el in parent if not (isinstance(el, dict) and str(el.get(mk, "")) == mv)]
                if len(parent) == before:
                    raise DatasetAccessError(404, "json_path_not_found", f"No element matching {mk}={mv}.")
            changes.append({"op": "delete", "json_path": jpath})

        elif op_name == "upsert_item":
            val = _extract_op_value(raw_op)
            if not isinstance(val, dict):
                raise DatasetAccessError(400, "invalid_operation", "'upsert_item' requires an object value.")
            tokens = _tokenize_json_path(jpath)
            if not tokens:
                if not isinstance(working, list):
                    raise DatasetAccessError(400, "invalid_operation", "Target must be an array.")
                arr = working
            else:
                parent, leaf = _resolve_parent_for_write(working, tokens, create_parents=create_parents)
                if leaf["kind"] != "key" or not isinstance(parent, dict):
                    raise DatasetAccessError(400, "invalid_json_path", "'upsert_item' json_path must reference a list key.")
                if leaf["key"] not in parent:
                    if not create_parents:
                        raise DatasetAccessError(404, "json_path_not_found", f"List '{jpath}' does not exist.")
                    parent[leaf["key"]] = []
                if not isinstance(parent[leaf["key"]], list):
                    raise DatasetAccessError(400, "invalid_operation", f"Target '{jpath}' is not an array.")
                arr = parent[leaf["key"]]

            match_dict = _build_match_dict(raw_op)
            if not match_dict:
                for cand_key in ("card_id", "intent_id", "rule_id", "id", "code", "feed_id", "crop_id"):
                    if val.get(cand_key) is not None:
                        match_dict = {cand_key: val[cand_key]}
                        break
            if not match_dict:
                raise DatasetAccessError(
                    400,
                    "invalid_operation",
                    "'upsert_item' requires match_key/match_value, match, or an identifying field (id, card_id, intent_id, code, etc.).",
                )

            merge_existing = bool(raw_op.get("merge_existing", True))
            pos = next((i for i, el in enumerate(arr) if _item_matches(el, match_dict)), None)
            if pos is not None:
                arr[pos] = _deep_merge(arr[pos], val) if merge_existing else copy.deepcopy(val)
                changes.append({"op": "upsert_item", "json_path": jpath, "action": "updated", "match": match_dict})
            else:
                new_item = copy.deepcopy(val)
                for mk, mv in match_dict.items():
                    new_item.setdefault(mk, mv)
                arr.append(new_item)
                changes.append({"op": "upsert_item", "json_path": jpath, "action": "inserted", "match": match_dict})

        elif op_name == "remove_item":
            tokens = _tokenize_json_path(jpath)
            arr = _navigate_json_read(working, jpath) if tokens else working
            if not isinstance(arr, list):
                raise DatasetAccessError(400, "invalid_operation", f"Target '{jpath}' must be an array.")
            match_dict = _build_match_dict(raw_op)
            if not match_dict:
                raise DatasetAccessError(400, "invalid_operation", "'remove_item' requires match_key/match_value or match.")
            before = len(arr)
            kept = [el for el in arr if not _item_matches(el, match_dict)]
            removed = before - len(kept)
            if removed == 0:
                raise DatasetAccessError(404, "item_not_found", f"No matching item found in '{jpath}' for {match_dict}.")
            arr[:] = kept
            changes.append({"op": "remove_item", "json_path": jpath, "removed_count": removed, "match": match_dict})

        elif op_name == "append_unique":
            raw_val = _extract_op_value(raw_op)
            items_to_add = raw_val if isinstance(raw_val, list) else ([raw_val] if raw_val is not None else [])
            if not items_to_add:
                raise DatasetAccessError(400, "invalid_operation", "'append_unique' requires value or values list.")
            tokens = _tokenize_json_path(jpath)
            if not tokens:
                if not isinstance(working, list):
                    raise DatasetAccessError(400, "invalid_operation", "Target must be an array.")
                arr = working
            else:
                parent, leaf = _resolve_parent_for_write(working, tokens, create_parents=create_parents)
                if leaf["kind"] != "key" or not isinstance(parent, dict):
                    raise DatasetAccessError(400, "invalid_json_path", "'append_unique' json_path must point to a list key.")
                if leaf["key"] not in parent:
                    if not create_parents:
                        raise DatasetAccessError(404, "json_path_not_found", f"List '{jpath}' does not exist.")
                    parent[leaf["key"]] = []
                if not isinstance(parent[leaf["key"]], list):
                    raise DatasetAccessError(400, "invalid_operation", f"Target '{jpath}' is not an array.")
                arr = parent[leaf["key"]]
            added = 0
            for el in items_to_add:
                if el not in arr:
                    arr.append(copy.deepcopy(el))
                    added += 1
            changes.append({"op": "append_unique", "json_path": jpath, "added": added, "total": len(arr)})

        else:
            raise DatasetAccessError(400, "unsupported_operation", f"Unsupported JSON operation '{op_name}'.")

    return working, changes


def _apply_text_operations(text: str, fmt: str, operations: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    cur = text
    changes: list[dict[str, Any]] = []
    for idx, raw_op in enumerate(operations):
        if not isinstance(raw_op, dict):
            raise DatasetAccessError(400, "invalid_operation", f"Operation #{idx} must be an object.")
        op_name = str(raw_op.get("op") or raw_op.get("operation") or "").strip().lower()

        if op_name == "set_block":
            if fmt != "markdown":
                raise DatasetAccessError(400, "invalid_operation", "'set_block' is only valid on Markdown files.")
            block_name = str(raw_op.get("block") or raw_op.get("json_path") or "").strip()
            if not block_name or not re.fullmatch(r"[a-zA-Z0-9_]+", block_name):
                raise DatasetAccessError(400, "invalid_operation", "Valid alphanumeric/underscore 'block' name is required.")
            new_content = str(raw_op.get("content") if raw_op.get("content") is not None else (_extract_op_value(raw_op) or "")).strip("\r\n")
            matches = list(_REPORT_BLOCK_RE.finditer(cur))
            target_idx = next((i for i, m in enumerate(matches) if m.group(1) == block_name), None)
            if target_idx is None:
                if bool(raw_op.get("create_if_missing", False)):
                    sep = "\n\n" if cur and not cur.endswith("\n\n") else ("\n" if cur and not cur.endswith("\n") else "")
                    cur = f"{cur}{sep}<!-- block:{block_name} -->\n{new_content}\n"
                    changes.append({"op": "set_block", "block": block_name, "action": "created"})
                    continue
                raise DatasetAccessError(404, "block_not_found", f"Markdown block '{block_name}' not found.")
            m = matches[target_idx]
            start = m.end()
            end = matches[target_idx + 1].start() if target_idx + 1 < len(matches) else len(cur)
            cur = cur[:start] + "\n" + new_content + "\n\n" + cur[end:].lstrip("\r\n")
            changes.append({"op": "set_block", "block": block_name, "action": "updated"})

        elif op_name == "replace_text":
            old_text = raw_op.get("old_text")
            new_text = raw_op.get("new_text")
            if not isinstance(old_text, str) or old_text == "" or not isinstance(new_text, str):
                raise DatasetAccessError(400, "invalid_operation", "'replace_text' requires non-empty 'old_text' and string 'new_text'.")
            count = cur.count(old_text)
            if count == 0:
                raise DatasetAccessError(404, "text_not_found", "Target 'old_text' substring not found in file.")
            expected = raw_op.get("expected_count")
            if expected is not None and count != int(expected):
                raise DatasetAccessError(
                    409,
                    "replace_count_mismatch",
                    f"Expected {expected} occurrences of old_text, found {count}.",
                )
            cur = cur.replace(old_text, new_text)
            changes.append({"op": "replace_text", "occurrences": count})

        elif op_name == "set_content":
            new_text = raw_op.get("content") if raw_op.get("content") is not None else _extract_op_value(raw_op)
            if not isinstance(new_text, str):
                raise DatasetAccessError(400, "invalid_operation", "'set_content' requires string 'content'.")
            cur = new_text
            changes.append({"op": "set_content", "bytes": len(cur.encode("utf-8"))})

        else:
            raise DatasetAccessError(400, "unsupported_operation", f"Unsupported text/markdown operation '{op_name}'.")

    return cur, changes


def _is_parity_warning(issue: str) -> bool:
    low = issue.lower()
    return any(marker in low for marker in _PARITY_WARNING_MARKERS)


def _stage_and_validate(root: Path, rel: str, candidate_bytes: bytes) -> dict[str, Any]:
    pre_issues = set(_run_tree_validation(root)["issues"]) if root.is_dir() else set()
    with tempfile.TemporaryDirectory(prefix="gt_ds_stage_") as tmpdir:
        stage_root = Path(tmpdir) / "dataset"
        stage_root.mkdir(parents=True, exist_ok=True)
        for fpath, frel in _iter_dataset_files(root):
            dest = stage_root / frel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fpath, dest)
        target_dest = stage_root / rel
        target_dest.parent.mkdir(parents=True, exist_ok=True)
        target_dest.write_bytes(candidate_bytes)
        staged_val = _run_tree_validation(stage_root)

    all_issues = list(staged_val.get("issues") or [])
    new_issues = [iss for iss in all_issues if iss not in pre_issues]
    blocking = [iss for iss in new_issues if not _is_parity_warning(iss)]
    parity_warnings = [iss for iss in new_issues if _is_parity_warning(iss)]
    return {
        "present": bool(staged_val.get("present")),
        "valid": len(all_issues) == 0,
        "issues_count": len(all_issues),
        "issues": all_issues,
        "new_issues": new_issues,
        "blocking_issues": blocking,
        "parity_warnings": parity_warnings,
        "active_languages": staged_val.get("active_languages") or [],
        "reference_packs": staged_val.get("reference_packs") or {},
    }


def _reload_runtime_knowledge(rebuild_bundle: bool = False) -> dict[str, Any]:
    out: dict[str, Any] = {"reloaded": False, "rebuilt_bundle": False}
    try:
        from asstant import farm_bot
        rel = farm_bot.reload_knowledge()
        out["reloaded"] = True
        out["reload_info"] = rel
    except Exception as exc:
        out["reload_error"] = str(exc)

    if rebuild_bundle:
        try:
            import sys
            from asstant import farm_bot
            srv_root = Path(__file__).resolve().parent.parent.parent
            if str(srv_root) not in sys.path:
                sys.path.insert(0, str(srv_root))
            from scripts import build_jev_router as bj
            farm_bot.detach_all_router_mmaps()
            try:
                res = bj.rebuild_bundle_offline()
                rel = farm_bot.reload_knowledge()
                out["rebuilt_bundle"] = bool(res.get("encrypted"))
                out["reloaded"] = True
                out["reload_info"] = rel
            finally:
                farm_bot.reattach_all_router_mmaps()
        except Exception as exc:
            out["rebuild_error"] = str(exc)
    return out


def update_dataset_part(
    db: Any,
    api: Any | None = None,
    client: dict[str, Any] | None = None,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    check_dataset_permission(db, client, write=True)
    req = dict(body or {})
    raw_path = str(req.get("path") or "").strip()
    if not raw_path:
        raise DatasetAccessError(400, "invalid_request", "'path' is required.")

    operations = req.get("operations")
    if not isinstance(operations, list) or len(operations) == 0:
        raise DatasetAccessError(400, "invalid_request", "'operations' must be a non-empty list.")
    if len(operations) > 50:
        raise DatasetAccessError(400, "invalid_request", "At most 50 operations may be applied in one call.")

    dry_run = bool(req.get("dry_run", False))
    allow_create = bool(req.get("create_if_missing", False))
    strict_parity = bool(req.get("strict_parity", False))
    rebuild_bundle = bool(req.get("rebuild_bundle", False))
    expected_sha = str(req.get("expected_sha256") or "").strip()

    with _DATASET_WRITE_LOCK:
        root = resolve_dataset_root(api)
        fpath, rel = resolve_safe_dataset_file(root, raw_path, for_write=True, allow_create=allow_create)
        cat = _classify_file(rel)
        fmt = _file_format(fpath)

        existed = fpath.is_file()
        orig_bytes = fpath.read_bytes() if existed else b""
        orig_sha = _sha256_bytes(orig_bytes) if existed else None

        if expected_sha:
            if not existed:
                raise DatasetAccessError(409, "sha256_mismatch", "File does not exist yet on server.", {"current_sha256": None})
            if expected_sha != orig_sha:
                raise DatasetAccessError(
                    409,
                    "sha256_mismatch",
                    f"File '{rel}' was modified since your last read. Re-read to get current sha256.",
                    {"expected_sha256": expected_sha, "current_sha256": orig_sha},
                )

        if fmt == "json":
            if existed:
                try:
                    cur_doc = json.loads(orig_bytes.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                    raise DatasetAccessError(500, "corrupt_dataset_json", f"Invalid existing JSON in '{rel}': {exc}") from exc
            else:
                cur_doc = {}
            new_doc, change_log = _apply_json_operations(cur_doc, operations)
            candidate_text = json.dumps(new_doc, ensure_ascii=False, indent=2) + "\n"
            candidate_bytes = candidate_text.encode("utf-8")
        else:
            cur_text = orig_bytes.decode("utf-8", errors="replace") if existed else ""
            new_text, change_log = _apply_text_operations(cur_text, fmt, operations)
            candidate_bytes = new_text.encode("utf-8")

        new_sha = _sha256_bytes(candidate_bytes)
        validation = _stage_and_validate(root, rel, candidate_bytes)

        blocking = list(validation["blocking_issues"])
        if strict_parity:
            blocking.extend(validation["parity_warnings"])

        if blocking:
            raise DatasetAccessError(
                422,
                "dataset_validation_failed",
                f"Update rejected because dataset validation failed: {blocking[0]}",
                {"issues": blocking, "validation": validation},
            )

        if dry_run:
            return {
                "dry_run": True,
                "committed": False,
                "path": rel,
                "category": cat,
                "format": fmt,
                "created": not existed,
                "previous_sha256": orig_sha,
                "next_sha256": new_sha,
                "previous_bytes": len(orig_bytes),
                "next_bytes": len(candidate_bytes),
                "changes": change_log,
                "validation": validation,
            }

        fpath.parent.mkdir(parents=True, exist_ok=True)
        tmp = fpath.with_name(fpath.name + f".tmp_{os.getpid()}")
        try:
            tmp.write_bytes(candidate_bytes)
            tmp.replace(fpath)
        except Exception as exc:
            try:
                if tmp.exists():
                    tmp.unlink()
            except OSError:
                pass
            if existed:
                try:
                    fpath.write_bytes(orig_bytes)
                except OSError:
                    pass
            raise DatasetAccessError(500, "dataset_write_failed", f"Atomic write failed: {exc}") from exc

        reload_status = _reload_runtime_knowledge(rebuild_bundle=rebuild_bundle)
        cfg = db.settings()
        farm_id = str(cfg.get("farm_id") or "farm_local").strip() or "farm_local"
        return {
            "farm_id": farm_id,
            "dry_run": False,
            "committed": True,
            "path": rel,
            "category": cat,
            "format": fmt,
            "created": not existed,
            "previous_sha256": orig_sha,
            "new_sha256": new_sha,
            "previous_bytes": len(orig_bytes),
            "new_bytes": len(candidate_bytes),
            "changes": change_log,
            "validation": validation,
            "runtime": reload_status,
        }
