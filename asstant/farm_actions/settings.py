"""Feed cost estimate and settings mutation handlers."""
from __future__ import annotations

from statistics import mean
from typing import Any, Callable

from ._common import (
    L,
    _STANDALONE_SETTINGS,
    _detect_lang,
    _lbl,
    _render,
)

def calc_feed_cost(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Calculate daily or weekly feed cost based on cow count and feed prices."""
    lang = _detect_lang(context)
    db = context.get("db")
    days = int(entities.get("days") or (7 if entities.get("period") == "weekly" else 1))
    days = max(1, min(days, 365))

    # ------------------------------------------------------------------
    # TODO (Custom DB Hook): Replace this section if integrating external
    # feed inventory or ration models outside ``backend/core/db.py``.
    # ------------------------------------------------------------------
    if db is None:
        cow_count = int(entities.get("cow_count") or 30)
        per_cow_daily = 450.0
        daily_cost = round(cow_count * per_cow_daily, 2)
        period_cost = round(daily_cost * days, 2)
        data = {
            "cow_count": cow_count,
            "days": days,
            "daily_cost": daily_cost,
            "period_cost": period_cost,
            "per_cow_daily": per_cow_daily,
            "stock_value": 0.0,
        }
        return _render(intent_meta, "ok", lang, data), data

    cows_in_db = db.count("cows")
    cow_count = int(entities.get("cow_count") or cows_in_db or 1)
    feeds = db.rows("feeds", "name")
    priced_feeds = [f for f in feeds if float(f.get("price") or 0) > 0]
    if not priced_feeds:
        return _render(intent_meta, "no_feeds", lang, {}), {
            "cow_count": cow_count,
            "days": days,
            "feeds_count": 0,
            "quick_actions": [
                {"label": _lbl("Open Fodder Stock", "Ouvrir Stock fourrages", "فتح مخزون الأعلاف", lang), "kind": "nav", "target": "#/fodder", "primary": True},
            ],
        }

    stock_value = sum(float(f.get("qty") or 0) * float(f.get("price") or 0) for f in priced_feeds)
    avg_price_per_kg = mean(float(f["price"]) for f in priced_feeds)
    avg_ms_ratio = mean((float(f.get("ms") or 50) / 100.0) for f in priced_feeds) or 0.5
    groups = db.rows("cow_groups", "name")
    if groups:
        avg_dm_target = mean(
            ((float(g.get("intake_min") or 16) + float(g.get("intake_max") or 20)) / 2.0)
            for g in groups
        )
    else:
        avg_dm_target = 18.0

    daily_fresh_kg_per_cow = float(entities.get("feed_amount") or (avg_dm_target / max(avg_ms_ratio, 0.2)))
    per_cow_daily = round(daily_fresh_kg_per_cow * avg_price_per_kg, 2)
    daily_cost = round(per_cow_daily * cow_count, 2)
    period_cost = round(daily_cost * days, 2)

    data = {
        "cow_count": cow_count,
        "days": days,
        "daily_cost": daily_cost,
        "period_cost": period_cost,
        "per_cow_daily": per_cow_daily,
        "stock_value": round(stock_value, 2),
        "feeds_count": len(priced_feeds),
        "quick_actions": [
            {"label": _lbl("Open Fodder Stock", "Stock fourrages", "مخزون الأعلاف", lang), "kind": "nav", "target": "#/fodder"},
            {"label": _lbl("Open Rations", "Rationnement", "الحصص الغذائية", lang), "kind": "nav", "target": "#/ration"},
        ],
    }
    return _render(intent_meta, "ok", lang, data), data


def update_setting(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Update an app setting after explicit confirmation before committing."""
    lang = _detect_lang(context)
    db = context.get("db")
    aliases: dict[str, dict[str, Any]] = context.get("setting_aliases") or {}
    pending = context.get("pending") if isinstance(context.get("pending"), dict) else {}

    setting_key = pending.get("setting_key") or entities.get("setting_key")
    new_value = pending.get("new_value") if "new_value" in pending else entities.get("setting_value")

    if not setting_key or new_value is None or setting_key not in aliases:
        return _render(intent_meta, "missing_param", lang, {}), {
            "requires_confirmation": False,
            "missing_params": True,
        }

    meta = aliases[setting_key]
    val_type = meta.get("type", "float")
    labels = meta.get("labels") or {}
    setting_label = str(labels.get(lang) or labels.get("fr") or labels.get("en") or setting_key)

    try:
        if val_type == "bool":
            if isinstance(new_value, bool):
                coerced: Any = 1 if new_value else 0
            elif str(new_value).strip().lower() in ("1", "true", "on", "yes", "oui", "نعم"):
                coerced = 1
            elif str(new_value).strip().lower() in ("0", "false", "off", "no", "non", "لا"):
                coerced = 0
            else:
                coerced = 1 if float(new_value) != 0 else 0
        elif val_type == "int":
            coerced = int(round(float(new_value)))
        else:
            coerced = round(float(new_value), 2)
    except (TypeError, ValueError):
        return _render(intent_meta, "invalid_value", lang, {
            "value": new_value,
            "setting_label": setting_label,
            "min_val": meta.get("min", "—"),
            "max_val": meta.get("max", "—"),
        }), {"invalid": True, "setting_key": setting_key}

    if val_type in ("int", "float"):
        min_v = meta.get("min")
        max_v = meta.get("max")
        if (min_v is not None and coerced < min_v) or (max_v is not None and coerced > max_v):
            return _render(intent_meta, "invalid_value", lang, {
                "value": coerced,
                "setting_label": setting_label,
                "min_val": min_v if min_v is not None else "—",
                "max_val": max_v if max_v is not None else "—",
            }), {"invalid": True, "setting_key": setting_key}

    if db is not None:
        cfg = db.settings()
        old_raw = cfg.get(setting_key, L.DEFAULT_SETTINGS.get(setting_key, "—"))
    else:
        old_raw = _STANDALONE_SETTINGS.get(setting_key, "—")

    def _display_val(v: Any) -> str:
        if val_type == "bool" and v not in ("—", None, ""):
            on = bool(int(float(v))) if not isinstance(v, bool) else v
            if lang == "ar":
                return "مفعّل" if on else "معطّل"
            if lang == "fr":
                return "Activé" if on else "Désactivé"
            return "Enabled" if on else "Disabled"
        return str(v)

    payload = {
        "setting_key": setting_key,
        "setting_label": setting_label,
        "old_value": _display_val(old_raw),
        "new_value": _display_val(coerced),
        "raw_new_value": coerced,
    }

    if context.get("cancelled"):
        payload["committed"] = False
        payload["cancelled"] = True
        return _render(intent_meta, "cancelled", lang, payload), payload

    if not context.get("confirmed"):
        payload["requires_confirmation"] = True
        payload["committed"] = False
        return _render(intent_meta, "confirm_prompt", lang, payload), payload

    # ------------------------------------------------------------------
    # TODO (Settings Hook): Replace `db.set_setting(...)` if integrating
    # into a different settings backend.
    # ------------------------------------------------------------------
    if db is not None:
        db.set_setting(setting_key, coerced)
        hook = context.get("settings_changed_hook")
        if callable(hook):
            hook()
    else:
        _STANDALONE_SETTINGS[setting_key] = coerced

    payload["requires_confirmation"] = False
    payload["committed"] = True
    payload["quick_actions"] = [
        {"label": _lbl("Open Settings", "Ouvrir Paramètres", "فتح الإعدادات", lang), "kind": "nav", "target": "#/settings"},
    ]
    return _render(intent_meta, "applied", lang, payload), payload
