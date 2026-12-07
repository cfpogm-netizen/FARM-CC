"""Backend handler for dynamic function panel addon {addon_id}."""
from __future__ import annotations


def handle(action: str, params: dict, sdk) -> dict:
    # Generic helpers & defaults available via sdk.preload.backend and sdk.preload.default_values
    act = str(action or "summary").strip()
    if act == "summary":
        return {
            "addon_id": "{addon_id}",
            "badge": "",
            "note": "",
            "items": [],
            "permissions": sorted(sdk.permissions),
        }
    raise ValueError(f"Action inconnue : {act}")
