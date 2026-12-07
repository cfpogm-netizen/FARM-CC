"""Backend handler for addon widget_template_1."""
from __future__ import annotations


def handle(action: str, params: dict, sdk) -> dict:
    act = str(action or "summary").strip()
    if act == "summary":
        return {
            "addon_id": "widget_template_1",
            "value": "—",
            "unit": "",
            "note": "",
            "metrics": [],
            "permissions": sorted(sdk.permissions),
        }
    raise ValueError(f"Action inconnue : {act}")
