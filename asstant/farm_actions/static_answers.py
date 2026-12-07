"""Static knowledge answers and developer info handlers."""
from __future__ import annotations

from typing import Any, Callable

from ._common import (
    _detect_lang,
    _lbl,
    _render,
)

def static_answer(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Return the static localized template answer for Q&A question groups."""
    lang = _detect_lang(context)
    reply = _render(intent_meta, "ok", lang, entities)
    return reply, {"status": "ok", "group": intent_meta.get("group") or intent_meta.get("intent")}


def get_app_developer(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Return a structured Developer & Application Profile card."""
    lang = _detect_lang(context)
    profile = context.get("app_profile") or {}
    app_name_map = profile.get("app_name") or {}
    app_name = (
        app_name_map.get(lang)
        or app_name_map.get("en")
        or "Animals farm v2.0"
    ) if isinstance(app_name_map, dict) else str(app_name_map or "Animals farm v2.0")
    developer = str(profile.get("developer") or "Imad SAADAOUI")
    year = str(profile.get("year") or "2026")
    version = str(profile.get("version") or "2.0")
    storage = str(profile.get("storage") or "SQLite (Data/animals_farm.db)")
    languages = str(profile.get("languages") or "FR · AR (RTL) · EN")
    summary_map = profile.get("summary") or {}
    summary = (
        summary_map.get(lang)
        or summary_map.get("en")
        or ""
    ) if isinstance(summary_map, dict) else str(summary_map or "")

    card = {
        "badge": _lbl("App Developer", "Développeur", "مطور التطبيق", lang),
        "title": developer,
        "subtitle": app_name,
        "summary": summary,
        "fields": [
            {"label": _lbl("Developer", "Développeur", "المطور", lang), "value": developer},
            {"label": _lbl("Version", "Version", "الإصدار", lang), "value": f"v{version} ({year})"},
            {"label": _lbl("Database", "Base de données", "قاعدة البيانات", lang), "value": storage},
            {"label": _lbl("Languages", "Langues", "اللغات", lang), "value": languages},
        ],
    }
    reply = _render(
        intent_meta,
        "ok",
        lang,
        {"app_name": app_name, "developer": developer, "year": year, "version": version},
    )
    data = {
        "status": "ok",
        "developer": developer,
        "app_name": app_name,
        "year": year,
        "version": version,
        "card": card,
        "quick_actions": [
            {"label": _lbl("How does this app work?", "Comment marche l'app ?", "كيف يعمل التطبيق؟", lang), "kind": "ask", "target": _lbl("how does this app work", "comment fonctionne cette application", "كيف يعمل هذا التطبيق", lang), "primary": True},
            {"label": _lbl("Open Settings", "Ouvrir Paramètres", "فتح الإعدادات", lang), "kind": "nav", "target": "#/settings"},
        ],
    }
    return reply, data
