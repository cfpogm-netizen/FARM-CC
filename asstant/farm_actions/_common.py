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

import logic as L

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
