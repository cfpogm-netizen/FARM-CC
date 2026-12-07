"""Preload modular composition layer: ``frontend``, ``backend``, and ``default_values``.

Separates:
- ``preload.frontend``: Empty/neutral UI building blocks (JS + Python catalog)
- ``preload.backend``: Generic domain-agnostic backend helper functions (Python + JS)
- ``preload.default_values``: Domain presets/rules/units for animals, plants, and app defaults
"""
from __future__ import annotations

from . import backend, default_values, frontend


def describe_preload() -> dict:
    return {
        "frontend_blocks": sorted(frontend.FRONTEND_UI_CATALOG.keys()),
        "backend_helpers": list(backend.__all__),
        "default_value_exports": list(default_values.__all__),
    }


__all__ = ["backend", "default_values", "frontend", "describe_preload"]
