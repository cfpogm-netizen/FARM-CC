"""Shared formatting, period and response-pack helpers."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable
import calendar
import html as _html
import sys

# Make the repo root importable (for ``logic``) in both package and
# standalone (``import <module>``) execution modes.
_ROOT_DIR = str(Path(__file__).resolve().parent.parent.parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from backend.core import logic as L

try:
    from .. import dialogue_planner as dp
except ImportError:  # standalone mode (``asstant/`` on sys.path)
    import dialogue_planner as dp

def _loc(lang: str, ar: str, fr: str, en: str) -> str:
    return ar if lang == "ar" else fr if lang == "fr" else en


def _esc(val: Any) -> str:
    return _html.escape("" if val is None else str(val), quote=True)


def _html_table(columns: list[str], rows: list[list[Any]], empty_text: str = "—") -> str:
    head = "".join(f"<th>{_esc(c)}</th>" for c in columns)
    if rows:
        body = "".join(
            "<tr>" + "".join(f"<td>{_esc('—' if c is None else c)}</td>" for c in row) + "</tr>"
            for row in rows
        )
    else:
        body = f'<tr><td colspan="{max(1, len(columns))}">{_esc(empty_text)}</td></tr>'
    return f'<div class="table-wrap"><table class="t"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def _fmt(val: Any, digits: int = 1) -> str:
    if val is None:
        return "—"
    try:
        num = float(val)
    except (TypeError, ValueError):
        return str(val)
    if digits == 0 or abs(num - round(num)) < 1e-6:
        return f"{round(num):,.0f}".replace(",", " ")
    return f"{num:,.{digits}f}".replace(",", " ")


def _parse_iso(s: str | None, fallback: date) -> date:
    if s:
        try:
            return date.fromisoformat(str(s)[:10])
        except ValueError:
            pass
    return fallback


def _prev_month_bounds(ref: date) -> tuple[date, date]:
    if ref.month == 1:
        y, m = ref.year - 1, 12
    else:
        y, m = ref.year, ref.month - 1
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def _resolve_period_windows(slots: dict[str, Any], today: date) -> dict[str, Any]:
    """Compute primary (start_d, end_d) and previous comparison (prev_start, prev_end)."""
    p = dict(slots.get("period") or {})
    code = str(p.get("code") or "today")
    compare_target = p.get("compare_target")
    op = str(slots.get("operation") or "summary")

    end_d = _parse_iso(p.get("end_date"), today)
    start_d = _parse_iso(p.get("start_date"), today)
    if start_d > end_d:
        start_d, end_d = end_d, start_d

    if op == "compare":
        if compare_target == "last_month" or code in {"this_month", "last_month"}:
            start_d = today.replace(day=1)
            end_d = today
            prev_start, prev_end = _prev_month_bounds(today)
            code = "this_month"
        elif compare_target == "last_week" or code == "7d":
            end_d = today
            start_d = today - timedelta(days=6)
            prev_end = start_d - timedelta(days=1)
            prev_start = prev_end - timedelta(days=6)
            code = "7d"
        elif compare_target == "yesterday" or code == "today":
            start_d = today
            end_d = today
            prev_start = today - timedelta(days=1)
            prev_end = prev_start
            code = "today"
        else:
            span = max(1, (end_d - start_d).days + 1)
            prev_end = start_d - timedelta(days=1)
            prev_start = prev_end - timedelta(days=span - 1)
    else:
        span = max(1, (end_d - start_d).days + 1)
        prev_end = start_d - timedelta(days=1)
        prev_start = prev_end - timedelta(days=span - 1)

    return {
        "code": code,
        "start": start_d,
        "end": end_d,
        "start_iso": start_d.isoformat(),
        "end_iso": end_d.isoformat(),
        "prev_start": prev_start,
        "prev_end": prev_end,
        "prev_start_iso": prev_start.isoformat(),
        "prev_end_iso": prev_end.isoformat(),
        "days": (end_d - start_d).days + 1,
    }


def _period_label(win: dict[str, Any], lang: str) -> str:
    code = win["code"]
    if code == "today":
        return _loc(lang, f"اليوم ({win['end_iso']})", f"Aujourd’hui ({win['end_iso']})", f"Today ({win['end_iso']})")
    if code == "yesterday":
        return _loc(lang, f"أمس ({win['end_iso']})", f"Hier ({win['end_iso']})", f"Yesterday ({win['end_iso']})")
    if code == "this_month":
        return _loc(lang, f"هذا الشهر ({win['start_iso']} → {win['end_iso']})",
                    f"Ce mois ({win['start_iso']} → {win['end_iso']})",
                    f"This month ({win['start_iso']} → {win['end_iso']})")
    if code == "last_month":
        return _loc(lang, f"الشهر الماضي ({win['start_iso']} → {win['end_iso']})",
                    f"Mois dernier ({win['start_iso']} → {win['end_iso']})",
                    f"Last month ({win['start_iso']} → {win['end_iso']})")
    return f"{win['start_iso']} → {win['end_iso']}"


def _find_cow(db: Any, cow_id: Any) -> dict[str, Any] | None:
    raw = str(cow_id or "").strip()
    if not raw or db is None:
        return None
    row = db.con.execute("SELECT * FROM cows WHERE LOWER(number)=LOWER(?)", (raw,)).fetchone()
    if row:
        return dict(row)
    cands = [raw]
    if raw.isdigit():
        cands.append("v" + raw)
    for c in cands:
        row = db.con.execute(
            "SELECT * FROM cows WHERE LOWER(number)=LOWER(?) OR LOWER(number) LIKE '%' || LOWER(?) ORDER BY LENGTH(number) ASC LIMIT 1",
            (c, c),
        ).fetchone()
        if row:
            return dict(row)
    return None


def _safe_rows(db: Any, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    if db is None:
        return []
    try:
        return [dict(r) for r in db.con.execute(sql, params).fetchall()]
    except Exception:
        return []


def _find_species_animal(
    db: Any,
    ref: Any,
    species_code: str | None = None,
) -> dict[str, Any] | None:
    raw = str(ref or "").strip()
    if not raw or db is None:
        return None
    params: list[Any] = []
    clause = ""
    if species_code:
        clause = "LOWER(sa.animal_type_code)=LOWER(?) AND "
        params.append(str(species_code).strip())
    params.extend([raw, raw, raw])
    rows = _safe_rows(
        db,
        f"""SELECT sa.*, at.name AS species_name_en, at.name_fr AS species_name_fr,
                   at.name_ar AS species_name_ar, p.name AS pen_name, p.code AS pen_code
            FROM species_animals sa
            LEFT JOIN animal_types at ON at.code = sa.animal_type_code
            LEFT JOIN pens p ON p.id = sa.pen_id
            WHERE {clause}(LOWER(sa.tag_or_batch)=LOWER(?)
                OR LOWER(COALESCE(sa.name,''))=LOWER(?)
                OR CAST(sa.id AS TEXT)=?)
            ORDER BY sa.status='active' DESC, sa.id DESC
            LIMIT 1""",
        tuple(params),
    )
    return rows[0] if rows else None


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


def _build_print_doc(title: str, subtitle: str, summary: str, tables: list[dict[str, Any]], chart: dict[str, Any] | None) -> dict[str, Any]:
    parts = [f"<p>{_esc(summary)}</p>"]
    if chart:
        parts.append("{CHART_SVG}")
    for tbl in tables:
        if tbl.get("title"):
            parts.append(f"<h3>{_esc(tbl['title'])}</h3>")
        parts.append(_html_table(tbl.get("columns") or [], tbl.get("rows") or []))
    return {
        "title": title,
        "subtitle": subtitle,
        "body_html": "".join(parts),
        "chart": chart,
        "landscape": len((tables[0].get("columns") if tables else []) or []) >= 6,
    }


def _pack(
    *,
    reply: str,
    domain: str,
    operation: str,
    lang: str,
    win: dict[str, Any],
    card: dict[str, Any],
    chart: dict[str, Any] | None = None,
    tables: list[dict[str, Any]] | None = None,
    quick_actions: list[dict[str, Any]] | None = None,
    extra_data: dict[str, Any] | None = None,
    slots: dict[str, Any] | None = None,
) -> dict[str, Any]:
    tbls = list(tables or [])
    qas = list(quick_actions or [])
    print_doc = _build_print_doc(card.get("title", ""), card.get("subtitle", ""), reply, tbls, chart) if (tbls or chart) else None
    if print_doc and not any(q.get("kind") == "print" for q in qas):
        qas.append({"label": _loc(lang, "طباعة / تصدير", "Imprimer / Exporter", "Print / Export"), "kind": "print", "target": "", "primary": False})

    filters = dict((slots or {}).get("filters") or {})
    data: dict[str, Any] = {
        "status": "ok",
        "intent": f"farm_query_{domain}",
        "group": domain,
        "domain": domain,
        "operation": operation,
        "period": win["code"],
        "start_date": win["start_iso"],
        "end_date": win["end_iso"],
        "filters": filters,
        "entities": {
            "cow_id": filters.get("cow_id"),
            "group_id": filters.get("group_id"),
            "days": win["days"],
            "period": win["code"],
        },
        "lang": lang,
        "card": card,
        "chart": chart,
        "tables": tbls,
        "print_doc": print_doc,
        "quick_actions": qas,
    }
    if extra_data:
        data.update(extra_data)
    return {
        "reply": reply,
        "action": f"query_{domain}_{operation}",
        "data": data,
        "confidence": 0.93,
    }
