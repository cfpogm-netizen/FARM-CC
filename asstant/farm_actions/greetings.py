"""Greeting, command list and navigation handlers."""
from __future__ import annotations

from typing import Any, Callable

from ._common import (
    _detect_lang,
    _lbl,
    _render,
)

def greeting(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    lang = _detect_lang(context)
    reply = _render(intent_meta, "ok", lang, {})
    reply = f"{reply}\n\n{_lbl('Want me to show the farm’s status?', 'Voulez-vous voir l’état de la ferme ?', 'هل تريد أن أعرض حالة المزرعة؟', lang)}"
    return reply, {
        "type": "greeting",
        "quick_actions": [
            {"label": _lbl("Farm status", "État de la ferme", "حالة المزرعة", lang), "kind": "ask", "target": _lbl("give me a quick farm overview", "bilan du troupeau aujourd'hui", "عرض تقرير المزرعة", lang), "primary": True},
            {"label": _lbl("Milk Graph (14d)", "Graphique lait (14j)", "مخطط الحليب (14 يوم)", lang), "kind": "ask", "target": _lbl("Milk graph last 14 days", "Graphique du lait sur 14 jours", "مخطط الحليب آخر 14 يومًا", lang)},
            {"label": _lbl("Weekly Printable Report", "Rapport semaine", "تقرير أسبوعي للطباعة", lang), "kind": "ask", "target": _lbl("Printable weekly report", "Rapport hebdomadaire à imprimer", "تقرير أسبوعي للطباعة", lang)},
            {"label": _lbl("Urgent Alerts", "Alertes urgentes", "التنبيهات العاجلة", lang), "kind": "ask", "target": _lbl("Urgent alerts today", "Alertes urgentes aujourd’hui", "التنبيهات العاجلة اليوم", lang)},
        ],
    }


def list_commands(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    lang = _detect_lang(context)
    return _render(intent_meta, "ok", lang, {}), {
        "type": "help",
        "quick_actions": [
            {"label": _lbl("Milk Graph", "Graphique lait", "مخطط الحليب", lang), "kind": "ask", "target": _lbl("Milk graph last 14 days", "Graphique du lait sur 14 jours", "مخطط الحليب آخر 14 يومًا", lang)},
            {"label": _lbl("Printable Report", "Rapport imprimable", "تقرير للطباعة", lang), "kind": "ask", "target": _lbl("Printable weekly report", "Rapport hebdomadaire à imprimer", "تقرير أسبوعي للطباعة", lang)},
            {"label": _lbl("QR Scanner", "Scanner QR", "ماسح QR", lang), "kind": "qr", "target": "qr"},
        ],
    }


def navigate_app(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Open an app section or tool (Milk, Fodder Stock, Alerts, QR Scanner, Settings, etc.)."""
    lang = _detect_lang(context)
    nav_targets: dict[str, dict[str, Any]] = context.get("nav_targets") or {}
    key = entities.get("nav_target")
    if key and key in nav_targets:
        spec = nav_targets[key]
        labels = spec.get("labels") or {}
        label = str(labels.get(lang) or labels.get("fr") or labels.get("en") or key)
        if spec.get("kind") == "qr":
            action_btn = {"label": label, "kind": "qr", "target": "qr", "primary": True}
            nav_payload = {"kind": "qr", "target": "qr"}
        else:
            action_btn = {"label": label, "kind": "nav", "target": spec["hash"], "primary": True}
            nav_payload = {"kind": "hash", "target": spec["hash"]}
        data = {
            "target_key": key,
            "target_label": label,
            "navigate": nav_payload,
            "quick_actions": [action_btn],
        }
        return _render(intent_meta, "ok", lang, data), data

    shortcuts = [
        {"label": _lbl("Milk", "Lait", "الحليب", lang), "kind": "nav", "target": "#/milk"},
        {"label": _lbl("Fodder Stock", "Stock fourrages", "مخزون الأعلاف", lang), "kind": "nav", "target": "#/fodder"},
        {"label": _lbl("Alerts", "Alertes", "التنبيهات", lang), "kind": "nav", "target": "#/alerts"},
        {"label": _lbl("QR Scanner", "Scanner QR", "ماسح QR", lang), "kind": "qr", "target": "qr"},
    ]
    return _render(intent_meta, "unknown", lang, {}), {"quick_actions": shortcuts}
