"""Crops & forage routes & RPC descriptors."""
from __future__ import annotations

CROP_RPC_METHODS = (
    "crop_overview",
    "save_crop_cultivation",
    "delete_crop_cultivation",
    "save_crop_care",
    "delete_crop_care",
    "calculate_harvest_yield",
    "record_crop_harvest",
    "export_harvest_to_storage",
    "delete_crop_harvest",
    "warehouse_forage_overview",
    "fodder_export_plot_harvest",
)


def resolve_crop_route(code: str = "alfalfa") -> str:
    clean = str(code or "alfalfa").strip() or "alfalfa"
    return "#/forage" if clean == "forage" else f"#/crop/{clean}"
