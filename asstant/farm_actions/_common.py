"""Shared formatting, templating and language helpers."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable
import html as html_lib
import re
import sys

# Make the repo root importable (for ``logic``) in both package and
# standalone (``import farm_actions``) execution modes.
_ROOT_DIR = str(Path(__file__).resolve().parent.parent.parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from backend.core import logic as L

_STANDALONE_SETTINGS: dict[str, Any] = {
    "temp_alert_threshold": 39.2,
    "milking_reminder": 1,
    "milk_price": 0.0,
    "dry_alert_days": 15,
    "ia_alert_days": 50,
    "notif_sound": 1,
    "notif_popup": 1,
}


def _esc(val: Any) -> str:
    return html_lib.escape("" if val is None else str(val), quote=True)


def _pick_template(intent_meta: dict, template_key: str, lang: str) -> str:
    templates = intent_meta.get("templates") or {}
    group = templates.get(template_key)
    if isinstance(group, dict):
        return str(group.get(lang) or group.get("fr") or group.get("en") or next(iter(group.values()), ""))
    if isinstance(group, str):
        return group
    return ""


class _SafeDict(dict):
    def __missing__(self, key: str) -> str:
        return "—"


def _render(intent_meta: dict, template_key: str, lang: str, values: dict[str, Any]) -> str:
    tpl = _pick_template(intent_meta, template_key, lang)
    return tpl.format_map(_SafeDict(values))


def _resolve_today(context: dict[str, Any]) -> date:
    t = context.get("today")
    if isinstance(t, date):
        return t
    return date.today()


def _detect_lang(context: dict[str, Any]) -> str:
    lang = str(context.get("lang") or "").lower()
    if lang in ("en", "fr", "ar"):
        return lang
    db = context.get("db")
    if db is not None:
        try:
            cfg = db.settings()
            if cfg.get("language") in ("fr", "ar"):
                return cfg["language"]
        except Exception:
            pass
    return "fr"


def _lbl(en: str, fr: str, ar: str, lang: str) -> str:
    return ar if lang == "ar" else fr if lang == "fr" else en


def _phase_label(phase: str, lang: str) -> str:
    labels = {
        "pregnant": {"en": "Pregnant", "fr": "Gestante", "ar": "حامل"},
        "inseminated": {"en": "Inseminated", "fr": "Inséminée", "ar": "ملقّحة"},
        "heat": {"en": "In heat", "fr": "En chaleur", "ar": "في الشبق"},
        "dry": {"en": "Dry", "fr": "Tarie", "ar": "جافة"},
        "open": {"en": "Open", "fr": "Vide", "ar": "فارغة"},
    }
    return labels.get(phase, {}).get(lang, phase)


def _html_table(headers: list[str], rows: list[list[Any]], empty_text: str) -> str:
    ths = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    if rows:
        trs = "".join(
            "<tr>" + "".join(f"<td>{_esc('—' if c is None else c)}</td>" for c in row) + "</tr>"
            for row in rows
        )
    else:
        trs = f'<tr><td colspan="{len(headers)}">{_esc(empty_text)}</td></tr>'
    return f'<div class="table-wrap"><table class="t"><thead><tr>{ths}</tr></thead><tbody>{trs}</tbody></table></div>'


def _find_cow_row(db: Any, cow_id: Any) -> Any:
    """Resolve a cow row while preserving alphanumeric tags (V104) and accepting 104."""
    raw = str(cow_id or "").strip()
    if not raw or db is None:
        return None
    row = db.con.execute(
        "SELECT * FROM cows WHERE LOWER(number)=LOWER(?)", (raw,)
    ).fetchone()
    if row:
        return row
    candidates = [raw]
    if raw.isdigit():
        candidates.append("v" + raw)
    else:
        match = re.fullmatch(r"([a-zA-Z]+)(\d+)", raw)
        if match:
            candidates.append(match.group(2))
    for candidate in candidates:
        row = db.con.execute(
            "SELECT * FROM cows WHERE LOWER(number)=LOWER(?) "
            "OR LOWER(number) LIKE '%' || LOWER(?) "
            "ORDER BY LENGTH(number) ASC LIMIT 1",
            (candidate, candidate),
        ).fetchone()
        if row:
            return row
    return None


def _fmt_num(value: Any, digits: int = 1) -> str:
    """Format a number for chat/print output without raising on missing data."""
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return str(value)


def _safe_rows(db: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if db is None:
        return []
    try:
        return [dict(r) for r in db.con.execute(sql, params).fetchall()]
    except Exception:
        return []


def _species_active_withdrawals(db: Any, today: date) -> list[dict[str, Any]]:
    day_iso = today.isoformat()
    rows = _safe_rows(
        db,
        """SELECT h.*, sa.tag_or_batch, sa.name AS animal_name,
                  at.name_fr AS species_name_fr, at.name_ar AS species_name_ar, at.name AS species_name_en
           FROM species_health_logs h
           LEFT JOIN species_animals sa ON sa.id = h.animal_ref_id
           LEFT JOIN animal_types at ON at.code = h.animal_type_code
           WHERE h.withdrawal_until IS NOT NULL AND TRIM(h.withdrawal_until) != ''
             AND h.event_date <= ? AND ? <= h.withdrawal_until
           ORDER BY h.withdrawal_until ASC, h.id DESC""",
        (day_iso, day_iso),
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        num = str(r.get("tag_or_batch") or r.get("animal_name") or r.get("title") or r.get("animal_type_code") or "")
        out.append({
            **r,
            "animal_type": r.get("animal_type_code") or "species_animal",
            "animal_id": r.get("animal_ref_id"),
            "animal_number": num,
            "details": r.get("treatment") or r.get("title") or r.get("notes") or "",
        })
    return out


def _low_stock_items(db: Any) -> list[dict[str, Any]]:
    return _safe_rows(
        db,
        "SELECT * FROM warehouse_items "
        "WHERE min_stock_threshold > 0 AND quantity <= min_stock_threshold "
        "ORDER BY quantity ASC, name ASC",
    )


def _multi_species_report_metrics(
    db: Any,
    today: date,
    *,
    start_iso: str | None = None,
    end_iso: str | None = None,
) -> dict[str, Any]:
    s_iso = start_iso or (today - timedelta(days=30)).isoformat()
    e_iso = end_iso or today.isoformat()

    sp_rows = _safe_rows(
        db,
        """SELECT sa.animal_type_code AS code, sa.count, sa.status,
                  at.name AS name_en, at.name_fr, at.name_ar
           FROM species_animals sa
           LEFT JOIN animal_types at ON at.code = sa.animal_type_code
           WHERE sa.animal_type_code != 'cows'""",
    )
    inactive = {"sold", "dead", "deceased", "culled", "archived"}
    active_sp = [r for r in sp_rows if str(r.get("status") or "active").lower() not in inactive]
    species_animals_count = sum(int(r.get("count") or 1) for r in active_sp)
    species_sick_count = sum(int(r.get("count") or 1) for r in active_sp if str(r.get("status") or "").lower() == "sick")
    by_sp: dict[str, dict[str, Any]] = {}
    for r in active_sp:
        code = str(r.get("code") or "")
        slot = by_sp.setdefault(code, {
            "code": code,
            "name_en": r.get("name_en") or code,
            "name_fr": r.get("name_fr") or code,
            "name_ar": r.get("name_ar") or code,
            "heads": 0,
        })
        slot["heads"] += int(r.get("count") or 1)

    species_withdrawals = _species_active_withdrawals(db, today)
    prod_rows = _safe_rows(
        db,
        "SELECT COALESCE(SUM(quantity), 0) AS qty, COALESCE(SUM(revenue_amount), 0) AS rev "
        "FROM species_production_logs WHERE log_date BETWEEN ? AND ?",
        (s_iso, e_iso),
    )
    species_production_qty = round(float(prod_rows[0]["qty"] or 0.0), 2) if prod_rows else 0.0
    species_production_rev = round(float(prod_rows[0]["rev"] or 0.0), 2) if prod_rows else 0.0

    crop_rows = _safe_rows(
        db,
        "SELECT COUNT(*) AS n, COALESCE(SUM(area_ha), 0) AS area FROM crop_cultivations WHERE status='active'",
    )
    crops_active_count = int(crop_rows[0]["n"] or 0) if crop_rows else 0
    crops_area_ha = round(float(crop_rows[0]["area"] or 0.0), 2) if crop_rows else 0.0
    harvest_rows = _safe_rows(
        db,
        "SELECT COALESCE(SUM(net_yield_kg), 0) AS kg FROM crop_harvests WHERE harvest_date BETWEEN ? AND ?",
        (s_iso, e_iso),
    )
    crops_harvested_kg = round(float(harvest_rows[0]["kg"] or 0.0), 2) if harvest_rows else 0.0

    wh_rows = _safe_rows(db, "SELECT * FROM warehouse_items")
    warehouse_items_count = len(wh_rows)
    low_stock_items = [
        w for w in wh_rows
        if float(w.get("min_stock_threshold") or 0) > 0
        and float(w.get("quantity") or 0) <= float(w.get("min_stock_threshold") or 0)
    ]
    warehouse_total_value = round(
        sum(float(w.get("quantity") or 0.0) * float(w.get("unit_cost") or 0.0) for w in wh_rows), 2
    )

    return {
        "species_animals_count": species_animals_count,
        "species_sick_count": species_sick_count,
        "species_breakdown": list(by_sp.values()),
        "species_withdrawals": species_withdrawals,
        "species_production_qty": species_production_qty,
        "species_production_revenue": species_production_rev,
        "crops_active_count": crops_active_count,
        "crops_area_ha": crops_area_ha,
        "crops_harvested_kg": crops_harvested_kg,
        "warehouse_items_count": warehouse_items_count,
        "warehouse_low_stock_count": len(low_stock_items),
        "low_stock_items": low_stock_items,
        "warehouse_total_value": warehouse_total_value,
    }
