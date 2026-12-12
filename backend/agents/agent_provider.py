"""Read-only, permission-gated raw farm data provider for Agent Mode.

Serves:
  - query_datasets(...)   -> POST /api/mobile/agent/query
  - build_snapshot(...)   -> POST /api/mobile/agent/snapshot

Strict invariants:
  - Zero Qt imports
  - Zero AI text generation / diagnoses / recommendations
  - Strictly SELECT-only on catalog-whitelisted tables & columns
  - Single transactionally consistent read-only snapshot per request
  - Deterministic cursor pagination + byte budgeting well under HTTP bridge limit
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any

from pathlib import Path
from backend.core.logic import DEFAULT_SETTINGS
from backend.core import logic as _farm_logic
from .agent_catalog import (
    build_catalog,
    is_sensitive_setting_key,
    open_readonly_snapshot,
    scope_allows,
)

DEFAULT_LIMIT = 150
MAX_LIMIT = 1000
DEFAULT_MAX_TOTAL_BYTES = 1_500_000
HARD_MAX_TOTAL_BYTES = 2_000_000
MAX_DATASETS_PER_BATCH = 64
DEFAULT_SNAPSHOT_LIMIT = 150
DEFAULT_SNAPSHOT_WINDOW_DAYS = 90

# Category aliases so both Phone UI category names and Section B names work cleanly
CATEGORY_ALIASES: dict[str, str] = {
    "milk": "dairy",
    "dairy": "dairy",
    "nutrition": "feeding",
    "fodder": "feeding",
    "feeding": "feeding",
    "health_repro": "health",
    "health": "health",
    "reproduction": "reproduction",
    "herd": "herd",
    "crops": "crops",
    "warehouse": "inventory",
    "inventory": "inventory",
    "finance": "finance",
    "financial": "finance",
    "personnel": "personnel",
    "alerts": "alerts",
    "settings": "settings",
    "config": "settings",
    "overview": "overview",
    "audit": "audit",
    "other": "other",
}

TIME_SERIES_HIGH_VOLUME_DATASETS = frozenset({
    "milk",
    "cow_milk",
    "milk_records",
    "events",
    "repro_events",
    "warehouse_movements",
    "alert_history",
    "notifications",
    "species_nutrition_logs",
    "species_health_logs",
    "species_production_logs",
    "species_custom_logs",
    "crop_care_logs",
    "worker_job_log",
    "worker_sync_queue",
    "audit_log",
})


def _clean_json_val(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, dict):
        return {str(k): _clean_json_val(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean_json_val(v) for v in value]
    return value


def _json_byte_len(obj: Any) -> int:
    return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=str).encode("utf-8"))


def _encode_cursor(offset: int, filter_sig: str) -> str:
    payload = json.dumps({"v": 1, "o": int(offset), "s": filter_sig}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str | None, expected_sig: str) -> int:
    if cursor is None or str(cursor).strip() == "":
        return 0
    raw = str(cursor).strip()
    pad = "=" * ((4 - len(raw) % 4) % 4)
    try:
        decoded = base64.urlsafe_b64decode((raw + pad).encode("ascii"))
        obj = json.loads(decoded.decode("utf-8"))
        if not isinstance(obj, dict) or int(obj.get("v") or 0) != 1:
            raise ValueError("invalid_cursor")
        if str(obj.get("s") or "") != expected_sig:
            raise ValueError("cursor_filter_mismatch")
        off = int(obj.get("o"))
        if off < 0:
            raise ValueError("invalid_cursor")
        return off
    except ValueError:
        raise
    except Exception:
        raise ValueError("invalid_cursor") from None


def _clamp_limit(raw_limit: Any, default: int = DEFAULT_LIMIT) -> int:
    if raw_limit is None or raw_limit == "":
        return default
    try:
        val = int(raw_limit)
    except (TypeError, ValueError):
        return default
    return max(1, min(MAX_LIMIT, val))


def _clamp_budget(raw_budget: Any) -> int:
    if raw_budget is None or raw_budget == "":
        return DEFAULT_MAX_TOTAL_BYTES
    try:
        val = int(raw_budget)
    except (TypeError, ValueError):
        return DEFAULT_MAX_TOTAL_BYTES
    return max(1024, min(HARD_MAX_TOTAL_BYTES, val))


def _normalize_categories(raw_cats: list[str] | None) -> set[str] | None:
    if not raw_cats:
        return None
    out: set[str] = set()
    for c in raw_cats:
        norm = CATEGORY_ALIASES.get(str(c or "").strip().lower(), str(c or "").strip().lower())
        if norm:
            out.add(norm)
    return out or None


def _compile_sort(desc: dict[str, Any], raw_sort: Any) -> tuple[str, list[dict[str, str]]]:
    """Compile validated ORDER BY clause with deterministic PK tie-breaker."""
    cols = set(desc["columns"])
    pk = str(desc["primary_key"])
    parsed: list[tuple[str, str]] = []

    if isinstance(raw_sort, list):
        for item in raw_sort:
            if not isinstance(item, dict):
                continue
            f = str(item.get("field") or "").strip()
            d = str(item.get("dir") or "asc").strip().upper()
            if f in cols and d in {"ASC", "DESC"}:
                parsed.append((f, d))
    elif isinstance(raw_sort, str) and raw_sort.strip():
        for part in raw_sort.split(","):
            tokens = part.strip().split()
            if not tokens:
                continue
            f = tokens[0].strip()
            d = tokens[1].strip().upper() if len(tokens) > 1 else "ASC"
            if f in cols and d in {"ASC", "DESC"}:
                parsed.append((f, d))

    if not parsed:
        default_str = str(desc.get("default_sort") or f"{pk} ASC")
        for part in default_str.split(","):
            tokens = part.strip().split()
            if not tokens:
                continue
            f = tokens[0].strip()
            d = tokens[1].strip().upper() if len(tokens) > 1 else "ASC"
            if f in cols and d in {"ASC", "DESC"}:
                parsed.append((f, d))

    if not parsed and desc["columns"]:
        fallback_col = pk if pk in cols else desc["columns"][0]
        parsed.append((fallback_col, "ASC"))

    if pk in cols and all(f != pk for f, _ in parsed):
        tie_dir = parsed[-1][1]
        parsed.append((pk, tie_dir))

    order_sql = ", ".join(f"{f} {d}" for f, d in parsed)
    sort_meta = [{"field": f, "dir": d.lower()} for f, d in parsed]
    return order_sql, sort_meta


def _compile_filters(desc: dict[str, Any], raw_filters: dict[str, Any] | None) -> tuple[str, list[Any], dict[str, Any]]:
    """Compile whitelisted filter dictionary into parameterized SQL WHERE clause."""
    if not isinstance(raw_filters, dict) or not raw_filters:
        return "", [], {}

    cols = set(desc["columns"])
    date_col = desc.get("date_column")
    clauses: list[str] = []
    params: list[Any] = []
    applied: dict[str, Any] = {}

    for key, val in raw_filters.items():
        if val is None or val == "":
            continue
        k = str(key).strip()

        if k == "date_from":
            target_col = date_col or ("created_at" if "created_at" in cols else None)
            if target_col and target_col in cols:
                sval = str(val).strip()
                if target_col in {"created_at", "updated_at", "created"}:
                    clauses.append(f"substr({target_col}, 1, 10) >= ?")
                    params.append(sval[:10])
                elif desc["dataset_id"] == "alerts" and target_col == "due_date" and "created_at" in cols:
                    clauses.append("COALESCE(NULLIF(due_date, ''), substr(created_at, 1, 10)) >= ?")
                    params.append(sval[:10])
                else:
                    clauses.append(f"{target_col} >= ?")
                    params.append(sval)
                applied["date_from"] = sval
            continue

        if k == "date_to":
            target_col = date_col or ("created_at" if "created_at" in cols else None)
            if target_col and target_col in cols:
                sval = str(val).strip()
                if target_col in {"created_at", "updated_at", "created"}:
                    clauses.append(f"substr({target_col}, 1, 10) <= ?")
                    params.append(sval[:10])
                elif desc["dataset_id"] == "alerts" and target_col == "due_date" and "created_at" in cols:
                    clauses.append("COALESCE(NULLIF(due_date, ''), substr(created_at, 1, 10)) <= ?")
                    params.append(sval[:10])
                else:
                    clauses.append(f"{target_col} <= ?")
                    params.append(sval)
                applied["date_to"] = sval
            continue

        if k == "updated_since":
            ts_col = next((c for c in ("updated_at", "created_at", "created") if c in cols), date_col)
            if ts_col and ts_col in cols:
                sval = str(val).strip()
                clauses.append(f"{ts_col} >= ?")
                params.append(sval)
                applied["updated_since"] = sval
            continue

        if k == "low_stock_only" and desc["dataset_id"] == "warehouse_items":
            if val in (True, 1, "1", "true", "yes"):
                clauses.append("quantity <= min_stock_threshold")
                applied["low_stock_only"] = True
            continue

        if k == "pen_id" and "pen_id" not in cols:
            if "current_pen_id" in cols:
                k = "current_pen_id"
            elif "to_pen_id" in cols:
                k = "to_pen_id"

        if k in cols:
            if isinstance(val, (list, tuple)):
                clean_list = [v for v in val if v is not None and v != ""]
                if not clean_list:
                    continue
                placeholders = ",".join("?" for _ in clean_list)
                clauses.append(f"{k} IN ({placeholders})")
                params.extend(clean_list)
                applied[key] = list(clean_list)
            else:
                clauses.append(f"{k} = ?")
                params.append(val)
                applied[key] = val

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params, applied


def _select_projected_fields(desc: dict[str, Any], requested_fields: Any) -> list[str]:
    allowed = desc["columns"]
    allowed_set = set(allowed)
    if isinstance(requested_fields, list) and requested_fields:
        selected: list[str] = []
        seen: set[str] = set()
        for f in requested_fields:
            fname = str(f or "").strip()
            if fname in allowed_set and fname not in seen:
                seen.add(fname)
                selected.append(fname)
        if selected:
            return selected
    return list(allowed)


def _query_virtual_settings(
    con: sqlite3.Connection,
    desc: dict[str, Any],
    *,
    filters: dict[str, Any] | None,
    fields: list[str],
    limit: int,
    cursor: str | None,
) -> tuple[list[dict[str, Any]], int, int, str | None, bool, dict[str, Any]]:
    cfg = dict(DEFAULT_SETTINGS)
    for r in con.execute("SELECT key, value FROM settings").fetchall():
        k = str(r["key"])
        default = DEFAULT_SETTINGS.get(k)
        try:
            cfg[k] = type(default)(float(r["value"])) if isinstance(default, (int, float)) else r["value"]
        except (TypeError, ValueError):
            cfg[k] = r["value"]

    key_filter = None
    applied: dict[str, Any] = {}
    if isinstance(filters, dict) and filters.get("key") not in (None, ""):
        key_filter = str(filters["key"]).strip()
        applied["key"] = key_filter

    all_rows = [
        {"key": str(k), "value": _clean_json_val(v)}
        for k, v in sorted(cfg.items(), key=lambda kv: str(kv[0]))
        if not is_sensitive_setting_key(k) and (key_filter is None or str(k) == key_filter)
    ]

    sig = hashlib.sha256(
        json.dumps({"d": "farm_settings_public", "a": applied, "f": fields}, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    offset = _decode_cursor(cursor, sig)
    total = len(all_rows)
    page_rows = all_rows[offset : offset + limit]
    projected = [{k: row[k] for k in fields if k in row} for row in page_rows]
    has_more = (offset + len(projected)) < total
    next_cursor = _encode_cursor(offset + len(projected), sig) if has_more else None
    return projected, total, offset, next_cursor, has_more, applied


def _paginate_virtual_rows(
    dataset_id: str,
    all_rows: list[dict[str, Any]],
    *,
    fields: list[str],
    limit: int,
    cursor: str | None,
    applied: dict[str, Any],
) -> tuple[list[dict[str, Any]], int, int, str | None, bool, dict[str, Any]]:
    sig = hashlib.sha256(
        json.dumps({"d": dataset_id, "a": applied, "f": fields}, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    offset = _decode_cursor(cursor, sig)
    total = len(all_rows)
    page_rows = all_rows[offset : offset + limit]
    projected = [{k: row.get(k) for k in fields if k in row} for row in page_rows]
    has_more = (offset + len(projected)) < total
    next_cursor = _encode_cursor(offset + len(projected), sig) if has_more else None
    return projected, total, offset, next_cursor, has_more, applied


def _con_cfg(con: sqlite3.Connection) -> dict[str, Any]:
    cfg = dict(DEFAULT_SETTINGS)
    try:
        for r in con.execute("SELECT key, value FROM settings").fetchall():
            k = str(r["key"])
            default = DEFAULT_SETTINGS.get(k)
            try:
                cfg[k] = type(default)(float(r["value"])) if isinstance(default, (int, float)) else r["value"]
            except (TypeError, ValueError):
                cfg[k] = r["value"]
    except sqlite3.Error:
        pass
    return cfg


def _con_fodder_state(con: sqlite3.Connection) -> dict[str, Any]:
    from services import fodder_engine as fe

    defaults = fe.default_settings()
    settings = dict(defaults)
    try:
        row = con.execute("SELECT data FROM fodder_settings WHERE id=1").fetchone()
        if row and row["data"]:
            loaded = json.loads(row["data"])
            if isinstance(loaded, dict):
                settings.update(loaded)
    except (sqlite3.Error, json.JSONDecodeError, TypeError):
        pass
    for arr_key in ("calf_gmq_target_g", "calf_sale_price_per_kg"):
        val = settings.get(arr_key)
        if not isinstance(val, list) or len(val) != 6:
            settings[arr_key] = list(defaults[arr_key])

    feeds = [dict(r) for r in con.execute("SELECT * FROM fodder_feeds ORDER BY idx").fetchall()]
    wh_by_idx: dict[int, dict[str, Any]] = {}
    try:
        for r in con.execute(
            "SELECT batch_id, quantity, unit_cost FROM warehouse_items WHERE batch_id LIKE 'fodder-migration-%'"
        ).fetchall():
            b = dict(r)
            marker = str(b.get("batch_id") or "")
            if marker.startswith("fodder-migration-"):
                try:
                    wh_by_idx[int(marker[len("fodder-migration-"):])] = b
                except ValueError:
                    continue
    except sqlite3.Error:
        pass

    for f in feeds:
        wh = wh_by_idx.get(int(f["idx"]))
        if not wh:
            continue
        kg = float(wh.get("quantity") or 0.0)
        kgu = float(f.get("kg_per_unit") or 0.0)
        f["warehouse_stock_kg"] = kg
        f["stock_units"] = round(kg / kgu, 6) if kgu > 0 else 0.0
        uc = float(wh.get("unit_cost") or 0.0)
        f["warehouse_unit_cost"] = uc
        if uc > 0:
            f["price_per_kg"] = uc

    n_f = len(feeds)
    rations = [[0.0] * n_f for _ in range(9)]
    limits: dict[int, dict[int, float]] = {}
    for r in con.execute("SELECT phase_idx, feed_idx, kg_per_head_day, days_limit FROM fodder_rations").fetchall():
        p_i, f_i = int(r["phase_idx"]), int(r["feed_idx"])
        if 0 <= p_i < 9 and 0 <= f_i < n_f:
            rations[p_i][f_i] = float(r["kg_per_head_day"] or 0.0)
            if r["days_limit"] is not None:
                limits.setdefault(p_i, {})[f_i] = float(r["days_limit"])

    cows = [dict(r) for r in con.execute("SELECT * FROM fodder_cow_groups ORDER BY sort_order, id").fetchall()]
    calves = [dict(r) for r in con.execute("SELECT * FROM fodder_calves ORDER BY sort_order, id").fetchall()]
    plots = [dict(r) for r in con.execute("SELECT * FROM fodder_plots ORDER BY id").fetchall()]
    suppliers = [dict(r) for r in con.execute("SELECT * FROM fodder_suppliers ORDER BY id").fetchall()]
    supply_lines = [dict(r) for r in con.execute("SELECT * FROM fodder_supply_lines ORDER BY id").fetchall()]
    dismissed = [
        r["alert_key"]
        for r in con.execute("SELECT alert_key FROM fodder_dismissed_alerts ORDER BY dismissed_at, alert_key").fetchall()
    ]
    return {
        "settings": settings,
        "feeds": feeds,
        "rations": rations,
        "limits": limits,
        "cows": cows,
        "calves": calves,
        "plots": plots,
        "suppliers": suppliers,
        "supply_lines": supply_lines,
        "dismissed_alerts": dismissed,
    }


def _query_virtual_farm_overview(
    con: sqlite3.Connection,
    *,
    filters: dict[str, Any] | None,
    fields: list[str],
    limit: int,
    cursor: str | None,
) -> tuple[list[dict[str, Any]], int, int, str | None, bool, dict[str, Any]]:
    cfg = _con_cfg(con)
    today = date.today()
    today_iso = today.isoformat()
    raw_cows = [dict(r) for r in con.execute("SELECT * FROM cows").fetchall()]
    raw_calves = [dict(r) for r in con.execute("SELECT * FROM calves").fetchall()]
    raw_heifers = [dict(r) for r in con.execute("SELECT * FROM heifers").fetchall()]
    stats = _farm_logic.herd_stats(raw_cows, raw_calves, raw_heifers, today, cfg)
    milk_rows = [dict(r) for r in con.execute("SELECT * FROM milk ORDER BY day").fetchall()]
    recent_avg = _farm_logic.herd_recent_avg(milk_rows, today, 30)
    upcoming = _farm_logic.upcoming_calvings(raw_cows, raw_heifers, today, cfg, 6)

    withdrawals_count = int(
        con.execute(
            "SELECT COUNT(*) FROM events WHERE withdrawal_until IS NOT NULL AND withdrawal_until >= ?",
            (today_iso,),
        ).fetchone()[0]
    )
    due_limit = (today + timedelta(days=3)).isoformat()
    due_tasks_count = int(
        con.execute(
            "SELECT COUNT(*) FROM care_tasks WHERE completed=0 AND due_date <= ?",
            (due_limit,),
        ).fetchone()[0]
    )
    unread_notif = int(
        con.execute("SELECT COUNT(*) FROM notifications WHERE is_read=0").fetchone()[0]
    )

    all_rows: list[dict[str, Any]] = [
        {"section": "herd_counts", "metric": "cows_count", "value": str(len(raw_cows)), "unit": "head", "details_json": None},
        {"section": "herd_counts", "metric": "heifers_count", "value": str(len(raw_heifers)), "unit": "head", "details_json": None},
        {"section": "herd_counts", "metric": "calves_count", "value": str(len(raw_calves)), "unit": "head", "details_json": json.dumps({"female": stats.get("n_calves_f"), "male": stats.get("n_calves_m")})},
        {"section": "herd_kpis", "metric": "avg_ivc1", "value": str(stats.get("avg_ivc1") or ""), "unit": "days", "details_json": None},
        {"section": "herd_kpis", "metric": "avg_vi1", "value": str(stats.get("avg_vi1") or ""), "unit": "days", "details_json": None},
        {"section": "herd_kpis", "metric": "avg_vif", "value": str(stats.get("avg_vif") or ""), "unit": "days", "details_json": None},
        {"section": "herd_kpis", "metric": "avg_ivv", "value": str(stats.get("avg_ivv") or ""), "unit": "days", "details_json": None},
        {"section": "herd_kpis", "metric": "avg_lact_months", "value": str(stats.get("avg_lact_months") or ""), "unit": "months", "details_json": None},
        {"section": "dairy", "metric": "milk_recent_avg_30d", "value": str(recent_avg if recent_avg is not None else ""), "unit": "L/day", "details_json": None},
        {"section": "reproduction", "metric": "upcoming_calvings_6m", "value": str(len(upcoming)), "unit": "events", "details_json": json.dumps(upcoming[:20], default=str)},
        {"section": "alerts_ops", "metric": "active_withdrawals", "value": str(withdrawals_count), "unit": "events", "details_json": None},
        {"section": "alerts_ops", "metric": "due_tasks_3d", "value": str(due_tasks_count), "unit": "tasks", "details_json": None},
        {"section": "alerts_ops", "metric": "unread_notifications", "value": str(unread_notif), "unit": "notifications", "details_json": None},
        {"section": "alerts_ops", "metric": "herd_alerts_summary", "value": str(sum(len(stats.get(k) or []) for k in ("alert_calving", "alert_dry", "alert_ia", "alert_dg", "alert_heifer_dg", "alert_weaning"))), "unit": "alerts", "details_json": json.dumps({k: stats.get(k) for k in ("alert_calving", "alert_dry", "alert_ia", "alert_dg", "alert_heifer_dg", "alert_weaning")}, default=str)},
    ]

    # Multi-species, crops, warehouse overview from same snapshot con
    try:
        sp_rows = con.execute("SELECT code, name_fr, name_ar FROM animal_types WHERE enabled=1 ORDER BY sort_order, code").fetchall()
        sp_summary = []
        for sp in sp_rows:
            code = str(sp["code"])
            if code == "cows":
                cnt = len(raw_cows) + len(raw_heifers) + len(raw_calves)
            else:
                cnt = int(con.execute("SELECT COALESCE(SUM(count),0) FROM species_animals WHERE animal_type_code=? AND status='active'", (code,)).fetchone()[0] or 0)
            sp_summary.append({"code": code, "name_fr": sp["name_fr"], "headcount": cnt})
        all_rows.append({"section": "species", "metric": "enabled_species_summary", "value": str(len(sp_summary)), "unit": "species", "details_json": json.dumps(sp_summary, ensure_ascii=False)})
    except sqlite3.Error:
        pass

    try:
        crop_row = con.execute("SELECT COUNT(*) AS cnt, COALESCE(SUM(area_ha), 0) AS ha FROM crop_cultivations WHERE status='active'").fetchone()
        all_rows.append({"section": "crops", "metric": "active_crop_cultivations", "value": str(int(crop_row["cnt"] or 0)), "unit": "plots", "details_json": json.dumps({"total_crop_ha": round(float(crop_row["ha"] or 0), 2)})})
    except sqlite3.Error:
        pass

    try:
        wh_row = con.execute("SELECT COUNT(*) AS cnt, COALESCE(SUM(quantity * COALESCE(unit_cost, 0)), 0) AS val, COALESCE(SUM(CASE WHEN quantity <= min_stock_threshold THEN 1 ELSE 0 END), 0) AS low_cnt FROM warehouse_items").fetchone()
        all_rows.append({"section": "warehouse", "metric": "warehouse_inventory_summary", "value": str(int(wh_row["cnt"] or 0)), "unit": "items", "details_json": json.dumps({"low_stock_count": int(wh_row["low_cnt"] or 0), "total_value_da": round(float(wh_row["val"] or 0), 2)})})
    except sqlite3.Error:
        pass

    applied: dict[str, Any] = {}
    if isinstance(filters, dict):
        if filters.get("section"):
            s_val = str(filters["section"]).strip()
            all_rows = [r for r in all_rows if r["section"] == s_val]
            applied["section"] = s_val
        if filters.get("metric"):
            m_val = str(filters["metric"]).strip()
            all_rows = [r for r in all_rows if r["metric"] == m_val]
            applied["metric"] = m_val

    return _paginate_virtual_rows("farm_overview_computed", all_rows, fields=fields, limit=limit, cursor=cursor, applied=applied)


def _query_virtual_fodder_balance(
    con: sqlite3.Connection,
    *,
    filters: dict[str, Any] | None,
    fields: list[str],
    limit: int,
    cursor: str | None,
) -> tuple[list[dict[str, Any]], int, int, str | None, bool, dict[str, Any]]:
    from services import fodder_engine as fe

    cfg = _con_cfg(con)
    lang = "fr" if str(cfg.get("language") or "fr").lower() != "ar" else "ar"
    state = _con_fodder_state(con)
    res = fe.compute_all(state, lang=lang)

    all_rows: list[dict[str, Any]] = []
    kpis = res.get("kpis") or {}
    all_rows.append({
        "section": "summary",
        "key": "fodder_plan_kpis",
        "label": "Fodder Plan KPIs",
        "value": str(kpis.get("horizon_days", 0)),
        "unit": "days",
        "status": "critical" if int(res.get("critical_alerts_count") or 0) > 0 else ("warning" if int(kpis.get("deficit_count") or 0) > 0 else "ok"),
        "details_json": json.dumps(_clean_json_val(kpis), ensure_ascii=False),
    })

    for f in res.get("feed_eval") or []:
        st_raw = str(f.get("status") or "ok")
        st_norm = "critical" if st_raw == "ko" else ("warning" if st_raw == "wa" else "ok")
        all_rows.append({
            "section": "feed_balance",
            "key": f"feed_{f.get('i')}",
            "label": str(f.get("name") or f"Feed {f.get('i')}"),
            "value": str(round(float(f.get("need_kg") or 0.0), 2)),
            "unit": "kg",
            "status": st_norm,
            "details_json": json.dumps(_clean_json_val(f), ensure_ascii=False),
        })

    for c in res.get("categories") or []:
        all_rows.append({
            "section": "phase_cost",
            "key": f"phase_{c.get('phase_idx')}",
            "label": str(c.get("label") or f"Phase {c.get('phase_idx')}"),
            "value": str(round(float(c.get("cost") or 0.0), 2)),
            "unit": "DA",
            "status": "ok",
            "details_json": json.dumps(_clean_json_val(c), ensure_ascii=False),
        })

    for idx_a, a in enumerate(res.get("alerts") or []):
        st_norm = "critical" if a.get("l") == "ko" else "warning"
        all_rows.append({
            "section": "alert",
            "key": str(a.get("k") or f"alert_{idx_a}"),
            "label": str(a.get("t") or a.get("k") or "Fodder alert"),
            "value": str(a.get("m") or ""),
            "unit": "",
            "status": st_norm,
            "details_json": json.dumps(_clean_json_val(a), ensure_ascii=False),
        })

    applied: dict[str, Any] = {}
    if isinstance(filters, dict):
        if filters.get("section"):
            s_val = str(filters["section"]).strip()
            all_rows = [r for r in all_rows if r["section"] == s_val]
            applied["section"] = s_val
        if filters.get("status"):
            st_val = str(filters["status"]).strip()
            all_rows = [r for r in all_rows if r["status"] == st_val]
            applied["status"] = st_val

    return _paginate_virtual_rows("fodder_balance_computed", all_rows, fields=fields, limit=limit, cursor=cursor, applied=applied)


def _query_virtual_finance_summary(
    con: sqlite3.Connection,
    *,
    filters: dict[str, Any] | None,
    fields: list[str],
    limit: int,
    cursor: str | None,
) -> tuple[list[dict[str, Any]], int, int, str | None, bool, dict[str, Any]]:
    class _ConDbShim:
        def __init__(self, c: sqlite3.Connection):
            self.con = c

    from services.farm_expansion.dashboard import financial_summary

    date_from = str(filters.get("date_from") or "").strip() or None if isinstance(filters, dict) else None
    date_to = str(filters.get("date_to") or "").strip() or None if isinstance(filters, dict) else None
    fin = financial_summary(_ConDbShim(con), date_from=date_from, date_to=date_to)

    all_rows: list[dict[str, Any]] = [
        {
            "section": "overall",
            "key": "overall_totals",
            "label": "Farm Financial Totals",
            "revenue": fin["revenue"],
            "expenses": fin["expenses"],
            "profit": fin["profit"],
            "margin_pct": fin["margin_pct"],
            "details_json": None,
        }
    ]
    for m in fin.get("months") or []:
        ym = str(m.get("month") or "")
        rev = float(m.get("revenue") or 0)
        prof = float(m.get("profit") or 0)
        all_rows.append({
            "section": "monthly",
            "key": f"month_{ym}",
            "label": ym,
            "revenue": rev,
            "expenses": float(m.get("expenses") or 0),
            "profit": prof,
            "margin_pct": round((prof / rev) * 100.0, 1) if rev > 0 else 0.0,
            "details_json": None,
        })
    for b in fin.get("by_bucket") or []:
        rev = float(b.get("revenue") or 0)
        prof = float(b.get("profit") or 0)
        all_rows.append({
            "section": "bucket",
            "key": f"bucket_{b.get('key')}",
            "label": str(b.get("key") or ""),
            "revenue": rev,
            "expenses": float(b.get("expenses") or 0),
            "profit": prof,
            "margin_pct": round((prof / rev) * 100.0, 1) if rev > 0 else 0.0,
            "details_json": json.dumps(_clean_json_val(b), ensure_ascii=False),
        })

    applied: dict[str, Any] = {}
    if date_from:
        applied["date_from"] = date_from
    if date_to:
        applied["date_to"] = date_to
    if isinstance(filters, dict) and filters.get("section"):
        s_val = str(filters["section"]).strip()
        all_rows = [r for r in all_rows if r["section"] == s_val]
        applied["section"] = s_val

    return _paginate_virtual_rows("finance_summary_computed", all_rows, fields=fields, limit=limit, cursor=cursor, applied=applied)


def _query_virtual_vet_case_history(
    *,
    filters: dict[str, Any] | None,
    fields: list[str],
    limit: int,
    cursor: str | None,
) -> tuple[list[dict[str, Any]], int, int, str | None, bool, dict[str, Any]]:
    vet_db_path = Path(__file__).resolve().parent.parent.parent / "asstant" / "dataset" / "health_system" / "health_engine" / "data" / "vet_knowledge.db"
    if not vet_db_path.is_file():
        return [], 0, 0, None, False, {}

    clauses: list[str] = []
    params: list[Any] = []
    applied: dict[str, Any] = {}
    if isinstance(filters, dict):
        if filters.get("species"):
            clauses.append("species = ?")
            params.append(str(filters["species"]))
            applied["species"] = str(filters["species"])
        if filters.get("animal_id"):
            clauses.append("animal_id = ?")
            params.append(str(filters["animal_id"]))
            applied["animal_id"] = str(filters["animal_id"])
        if filters.get("date_from"):
            clauses.append("substr(timestamp, 1, 10) >= ?")
            params.append(str(filters["date_from"])[:10])
            applied["date_from"] = str(filters["date_from"])
        if filters.get("date_to"):
            clauses.append("substr(timestamp, 1, 10) <= ?")
            params.append(str(filters["date_to"])[:10])
            applied["date_to"] = str(filters["date_to"])

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    sig = hashlib.sha256(
        json.dumps({"d": "vet_case_history", "a": applied, "f": fields}, sort_keys=True).encode("utf-8")
    ).hexdigest()[:12]
    offset = _decode_cursor(cursor, sig)

    vcon = sqlite3.connect(f"{vet_db_path.as_uri()}?mode=ro", uri=True, timeout=3.0)
    vcon.row_factory = sqlite3.Row
    try:
        total = int(vcon.execute(f"SELECT COUNT(*) FROM case_history{where_sql}", params).fetchone()[0])
        cols_sql = ", ".join(fields)
        rows = vcon.execute(
            f"SELECT {cols_sql} FROM case_history{where_sql} ORDER BY timestamp DESC, case_id DESC LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        records = [{col: _clean_json_val(r[col]) for col in fields} for r in rows]
    finally:
        vcon.close()

    has_more = (offset + len(records)) < total
    next_cursor = _encode_cursor(offset + len(records), sig) if has_more else None
    return records, total, offset, next_cursor, has_more, applied


def _execute_single_dataset(
    con: sqlite3.Connection,
    desc: dict[str, Any],
    *,
    req_filters: dict[str, Any] | None,
    req_fields: Any,
    req_sort: Any,
    limit: int,
    cursor: str | None,
    snapshot_at: str,
) -> dict[str, Any]:
    projected_fields = _select_projected_fields(desc, req_fields)
    field_by_name = {f["name"]: f for f in desc["fields"]}
    schema_obj = {
        "primary_key": desc["primary_key"],
        "fields": [field_by_name[name] for name in projected_fields if name in field_by_name],
        "relationships": desc["relationships"],
    }

    virtual_kind = desc.get("virtual")
    if virtual_kind in {"settings", "farm_overview", "fodder_balance", "finance_summary", "vet_case_history"}:
        if virtual_kind == "settings":
            records, total, offset, next_cursor, has_more, applied_filters = _query_virtual_settings(
                con,
                desc,
                filters=req_filters,
                fields=projected_fields,
                limit=limit,
                cursor=cursor,
            )
        elif virtual_kind == "farm_overview":
            records, total, offset, next_cursor, has_more, applied_filters = _query_virtual_farm_overview(
                con,
                filters=req_filters,
                fields=projected_fields,
                limit=limit,
                cursor=cursor,
            )
        elif virtual_kind == "fodder_balance":
            records, total, offset, next_cursor, has_more, applied_filters = _query_virtual_fodder_balance(
                con,
                filters=req_filters,
                fields=projected_fields,
                limit=limit,
                cursor=cursor,
            )
        elif virtual_kind == "finance_summary":
            records, total, offset, next_cursor, has_more, applied_filters = _query_virtual_finance_summary(
                con,
                filters=req_filters,
                fields=projected_fields,
                limit=limit,
                cursor=cursor,
            )
        else:
            records, total, offset, next_cursor, has_more, applied_filters = _query_virtual_vet_case_history(
                filters=req_filters,
                fields=projected_fields,
                limit=limit,
                cursor=cursor,
            )
        return {
            "dataset_id": desc["dataset_id"],
            "status": "ok",
            "applied_filters": applied_filters,
            "schema": schema_obj,
            "timestamps": {
                "snapshot_at": snapshot_at,
                "data_updated_at": desc.get("updated_at"),
            },
            "pagination": {
                "total_count": total,
                "returned_count": len(records),
                "limit": limit,
                "offset": offset,
                "cursor": cursor,
                "next_cursor": next_cursor,
                "has_more": has_more,
            },
            "records": records,
            "truncated": False,
        }

    table = desc["source_table"]
    where_sql, params, applied_filters = _compile_filters(desc, req_filters)
    order_sql, sort_meta = _compile_sort(desc, req_sort)
    sig = hashlib.sha256(
        json.dumps(
            {"d": desc["dataset_id"], "a": applied_filters, "s": sort_meta, "f": projected_fields},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:12]
    offset = _decode_cursor(cursor, sig)

    total = int(con.execute(f"SELECT COUNT(*) FROM {table}{where_sql}", params).fetchone()[0])
    select_cols = ", ".join(projected_fields)
    rows = con.execute(
        f"SELECT {select_cols} FROM {table}{where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
        [*params, limit, offset],
    ).fetchall()

    records = [
        {col: _clean_json_val(r[col]) for col in projected_fields}
        for r in rows
    ]
    has_more = (offset + len(records)) < total
    next_cursor = _encode_cursor(offset + len(records), sig) if has_more else None

    date_col = desc.get("date_column")
    latest_ts = desc.get("updated_at")
    if date_col and records:
        vals = [str(rec[date_col]) for rec in records if rec.get(date_col)]
        if vals:
            latest_ts = max(vals)

    return {
        "dataset_id": desc["dataset_id"],
        "status": "ok",
        "applied_filters": applied_filters,
        "schema": schema_obj,
        "timestamps": {
            "snapshot_at": snapshot_at,
            "data_updated_at": latest_ts,
        },
        "pagination": {
            "total_count": total,
            "returned_count": len(records),
            "limit": limit,
            "offset": offset,
            "cursor": cursor,
            "next_cursor": next_cursor,
            "has_more": has_more,
        },
        "records": records,
        "truncated": False,
        "_cursor_sig": sig,
    }


def _apply_budget_to_result(
    res: dict[str, Any],
    remaining_bytes: int,
    *,
    force_empty: bool = False,
) -> tuple[dict[str, Any], int, bool]:
    """Fit one dataset result into remaining byte budget cleanly."""
    sig = res.pop("_cursor_sig", None)
    if res["status"] in {"forbidden", "unavailable"}:
        cost = _json_byte_len(res)
        return res, cost, False

    pag = res.get("pagination") or {}
    limit = int(pag.get("limit") or DEFAULT_LIMIT)
    offset = int(pag.get("offset") or 0)
    total = pag.get("total_count")
    orig_cursor = pag.get("cursor")

    if force_empty:
        next_cur = orig_cursor
        if next_cur is None and sig and total:
            next_cur = _encode_cursor(offset, sig)
        trimmed = {
            "dataset_id": res["dataset_id"],
            "status": "partial",
            "applied_filters": res.get("applied_filters"),
            "timestamps": res.get("timestamps"),
            "pagination": {
                "total_count": total,
                "returned_count": 0,
                "limit": limit,
                "offset": offset,
                "cursor": orig_cursor,
                "next_cursor": next_cur,
                "has_more": bool(total and offset < int(total)),
            },
            "records": [],
            "truncated": True,
            "reason": "byte_budget_exceeded",
        }
        if _json_byte_len(trimmed) + _json_byte_len(res.get("schema")) <= remaining_bytes:
            trimmed["schema"] = res.get("schema")
        cost = _json_byte_len(trimmed)
        trimmed["byte_size"] = cost
        return trimmed, cost, True

    full_cost = _json_byte_len(res)
    if full_cost <= remaining_bytes:
        res["byte_size"] = full_cost
        return res, full_cost, False

    # Trim row-by-row to stay within byte budget while keeping valid JSON
    orig_records = list(res.get("records") or [])
    kept: list[dict[str, Any]] = []
    shell = {**res, "records": [], "truncated": True, "status": "partial"}
    shell_cost = _json_byte_len(shell) + 128
    if shell_cost >= remaining_bytes:
        shell.pop("schema", None)
        shell_cost = _json_byte_len(shell) + 128
    used = shell_cost

    for rec in orig_records:
        rcost = _json_byte_len(rec) + 2
        if used + rcost > remaining_bytes:
            break
        kept.append(rec)
        used += rcost

    new_next_offset = offset + len(kept)
    has_more = total is None or new_next_offset < int(total)
    next_cursor = _encode_cursor(new_next_offset, sig) if (has_more and sig) else pag.get("next_cursor")
    trimmed = {
        **shell,
        "status": "partial",
        "records": kept,
        "truncated": True,
        "reason": "byte_budget_exceeded",
        "pagination": {
            "total_count": total,
            "returned_count": len(kept),
            "limit": limit,
            "offset": offset,
            "cursor": orig_cursor,
            "next_cursor": next_cursor,
            "has_more": has_more,
        },
    }
    cost = _json_byte_len(trimmed)
    trimmed["byte_size"] = cost
    return trimmed, cost, True


def query_datasets(
    db: Any,
    api: Any | None,
    client: dict[str, Any],
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Execute a single or multi-dataset batch query under read-only snapshot & scope checks."""
    catalog, descriptors = build_catalog(db, api, client)
    granted_scopes = set(catalog["client_permissions"]["granted_scopes"])
    requests = payload.get("requests")
    if not isinstance(requests, list) or not requests:
        raise ValueError("requests_required")
    if len(requests) > MAX_DATASETS_PER_BATCH:
        raise ValueError(f"too_many_datasets_in_batch_max_{MAX_DATASETS_PER_BATCH}")

    max_total_bytes = _clamp_budget(payload.get("max_total_bytes"))
    snapshot_at = str(payload.get("snapshot_at") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))

    results: dict[str, Any] = {}
    used_bytes = 256  # response envelope overhead
    budget_hit = False

    with open_readonly_snapshot(db) as (con, _is_ro):
        for raw_item in requests:
            if not isinstance(raw_item, dict):
                raise ValueError("invalid_request_item")
            dataset_id = str(raw_item.get("dataset_id") or "").strip()
            if not dataset_id:
                raise ValueError("dataset_id_required")

            desc = descriptors.get(dataset_id)
            if desc is None:
                res = {
                    "dataset_id": dataset_id,
                    "status": "unavailable",
                    "error_code": "unknown_dataset",
                    "reason": "unknown_dataset",
                    "records": [],
                }
                fitted, cost, hit = _apply_budget_to_result(res, max(0, max_total_bytes - used_bytes))
                results[dataset_id] = fitted
                used_bytes += cost
                if hit:
                    budget_hit = True
                continue

            if not scope_allows(granted_scopes, desc["scope"]):
                res = {
                    "dataset_id": dataset_id,
                    "status": "forbidden",
                    "error_code": "insufficient_agent_scope",
                    "required_scope": desc["scope"],
                    "reason": f"scope_{desc['scope']}_required",
                    "records": [],
                }
                fitted, cost, hit = _apply_budget_to_result(res, max(0, max_total_bytes - used_bytes))
                results[dataset_id] = fitted
                used_bytes += cost
                if hit:
                    budget_hit = True
                continue

            if not desc["enabled"]:
                res = {
                    "dataset_id": dataset_id,
                    "status": "unavailable",
                    "error_code": "module_disabled",
                    "reason": desc.get("disabled_reason") or "module_disabled",
                    "records": [],
                }
                fitted, cost, hit = _apply_budget_to_result(res, max(0, max_total_bytes - used_bytes))
                results[dataset_id] = fitted
                used_bytes += cost
                if hit:
                    budget_hit = True
                continue

            limit = _clamp_limit(raw_item.get("limit"), DEFAULT_LIMIT)
            cursor = raw_item.get("cursor")
            try:
                raw_res = _execute_single_dataset(
                    con,
                    desc,
                    req_filters=raw_item.get("filters") if isinstance(raw_item.get("filters"), dict) else None,
                    req_fields=raw_item.get("fields"),
                    req_sort=raw_item.get("sort"),
                    limit=limit,
                    cursor=str(cursor) if cursor is not None else None,
                    snapshot_at=snapshot_at,
                )
            except ValueError as verr:
                raw_res = {
                    "dataset_id": dataset_id,
                    "status": "unavailable",
                    "error_code": str(verr),
                    "reason": str(verr),
                    "records": [],
                }

            remaining = max(0, max_total_bytes - used_bytes)
            fitted, cost, hit = _apply_budget_to_result(raw_res, remaining, force_empty=budget_hit)
            results[dataset_id] = fitted
            used_bytes += cost
            if hit:
                budget_hit = True

    return {
        "farm_id": catalog["farm_id"],
        "catalog_version": catalog["catalog_version"],
        "snapshot_at": snapshot_at,
        "total_bytes": used_bytes,
        "truncated_by_budget": budget_hit,
        "results": results,
    }


def build_snapshot(
    db: Any,
    api: Any | None,
    client: dict[str, Any],
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a bounded multi-category snapshot across permitted active farm datasets."""
    req = dict(payload or {})
    catalog, descriptors = build_catalog(db, api, client)
    granted_scopes = set(catalog["client_permissions"]["granted_scopes"])
    granted_lower = {str(s).strip().lower() for s in granted_scopes if str(s).strip()}

    requested_cats = _normalize_categories(req.get("categories") if isinstance(req.get("categories"), list) else None)
    if "include_sensitive" in req and req.get("include_sensitive") is not None:
        include_sensitive = bool(req.get("include_sensitive"))
    else:
        include_sensitive = bool({"full", "financial", "personnel", "audit"} & granted_lower)
    use_default_fields = req.get("fields_mode") == "default"
    per_dataset_limit = _clamp_limit(req.get("per_dataset_limit"), DEFAULT_SNAPSHOT_LIMIT)
    max_total_bytes = _clamp_budget(req.get("max_total_bytes"))
    req_date_from = str(req.get("date_from") or "").strip() or None
    req_date_to = str(req.get("date_to") or "").strip() or None
    snapshot_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    included_datasets: list[str] = []
    skipped_datasets: list[dict[str, Any]] = []
    datasets_out: dict[str, Any] = {}
    used_bytes = 512  # snapshot envelope overhead
    budget_hit = False

    eligible: list[tuple[int, dict[str, Any], dict[str, Any], dict[str, Any] | None]] = []
    for order_idx, ds in enumerate(catalog["datasets"]):
        dataset_id = ds["dataset_id"]
        desc = descriptors[dataset_id]
        ds_cat = CATEGORY_ALIASES.get(str(desc["category"]).lower(), str(desc["category"]).lower())

        if requested_cats is not None and ds_cat not in requested_cats:
            skipped_datasets.append({"dataset_id": dataset_id, "reason": "category_not_requested"})
            continue

        if not scope_allows(granted_scopes, desc["scope"]):
            skipped_datasets.append({
                "dataset_id": dataset_id,
                "reason": "insufficient_agent_scope",
                "error_code": "insufficient_agent_scope",
                "required_scope": desc["scope"],
            })
            continue

        if desc["sensitive"] and not include_sensitive:
            skipped_datasets.append({"dataset_id": dataset_id, "reason": "sensitive_excluded"})
            continue

        if not desc["enabled"]:
            skipped_datasets.append({
                "dataset_id": dataset_id,
                "reason": desc.get("disabled_reason") or "module_disabled",
                "error_code": "module_disabled",
            })
            continue

        filters: dict[str, Any] = {}
        if desc.get("date_column"):
            if req_date_from:
                filters["date_from"] = req_date_from
            if req_date_to:
                filters["date_to"] = req_date_to

        eligible.append((order_idx, ds, desc, filters or None))

    # Execute all eligible datasets in a single read-only transaction, then
    # allocate bytes smallest-first so no populated table is starved.
    raw_items: list[tuple[int, str, dict[str, Any], int]] = []
    with open_readonly_snapshot(db) as (con, _is_ro):
        for order_idx, ds, desc, filters in eligible:
            dataset_id = ds["dataset_id"]
            raw_res = _execute_single_dataset(
                con,
                desc,
                req_filters=filters,
                req_fields=(ds.get("default_fields") if use_default_fields else None),
                req_sort=None,
                limit=per_dataset_limit,
                cursor=None,
                snapshot_at=snapshot_at,
            )
            raw_items.append((order_idx, dataset_id, raw_res, _json_byte_len(raw_res)))

    raw_items.sort(key=lambda item: (item[3], item[0]))
    packed_by_order: dict[int, tuple[str, dict[str, Any]]] = {}
    total_eligible = len(raw_items)
    for pos, (order_idx, dataset_id, raw_res, _raw_cost) in enumerate(raw_items):
        remaining = max(0, max_total_bytes - used_bytes)
        items_left = total_eligible - pos
        if remaining < 320:
            budget_hit = True
            skipped_datasets.append({"dataset_id": dataset_id, "reason": "byte_budget_exceeded"})
            continue
        fair_budget = max(320, remaining // items_left)
        fitted, cost, hit = _apply_budget_to_result(raw_res, fair_budget)
        if hit:
            budget_hit = True
        packed_by_order[order_idx] = (dataset_id, fitted)
        used_bytes += cost

    for order_idx in sorted(packed_by_order):
        dataset_id, fitted = packed_by_order[order_idx]
        datasets_out[dataset_id] = fitted
        included_datasets.append(dataset_id)

    return {
        "farm_id": catalog["farm_id"],
        "catalog_version": catalog["catalog_version"],
        "snapshot_at": snapshot_at,
        "total_bytes": used_bytes,
        "truncated_by_budget": budget_hit,
        "included_datasets": included_datasets,
        "skipped_datasets": skipped_datasets,
        "datasets": datasets_out,
    }
