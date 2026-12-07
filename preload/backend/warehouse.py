"""Generic storage/stock math, supply balance evaluation, and enclosure geometry helpers."""
from __future__ import annotations

import math
from datetime import date, timedelta
from typing import Any

from .utils import to_float


def compute_stock_adjustment(
    current_qty: Any,
    delta: Any,
    item_name: str = "",
    unit: str = "kg",
) -> float:
    cur = float(current_qty or 0.0)
    d = to_float(delta, 0.0)
    new_qty = round(cur + d, 3)
    if new_qty < -1e-6:
        raise ValueError(
            f"Stock insuffisant pour « {item_name} » : disponible {cur} {unit}, demandé {-d} {unit}."
        )
    return max(0.0, new_qty)


def is_low_stock(qty: Any, threshold: Any) -> bool:
    th = float(threshold or 0.0)
    return bool(th > 0 and float(qty or 0.0) <= th)


def compute_plot_net_yield(
    area_ha: Any,
    yield_per_ha: Any,
    storage_loss_pct: Any = 0.0,
    scale: float = 1000.0,
) -> float:
    loss = 1.0 - float(storage_loss_pct or 0.0) / 100.0
    return round(float(area_ha or 0.0) * float(yield_per_ha or 0.0) * float(scale) * loss, 1)


def evaluate_supply_due(
    delivered_units: Any,
    kg_per_unit: Any,
    agreed_price_per_kg: Any,
    paid_amount: Any,
    delivery_date: Any = None,
    payment_term_days: Any = 0,
    today: str | None = None,
) -> dict:
    ref_today = today or date.today().isoformat()
    due: str | None = None
    if str(delivery_date or ""):
        try:
            due = (
                date.fromisoformat(str(delivery_date))
                + timedelta(days=int(payment_term_days or 0))
            ).isoformat()
        except ValueError:
            due = None
    value = round(
        float(delivered_units or 0.0) * float(kg_per_unit or 0.0) * float(agreed_price_per_kg or 0.0),
        2,
    )
    paid = float(paid_amount or 0.0)
    balance = round(value - paid, 2)
    if paid >= value and value > 0:
        state = "paid"
    elif due and due < ref_today:
        state = "overdue"
    elif due:
        state = "due"
    else:
        state = "open"
    return {
        "due_date": due,
        "value": value,
        "balance": balance,
        "due_state": state,
    }


def compute_habitat_volume(
    length_m: Any,
    width_m: Any,
    depth_m: Any,
    shape: str = "rectangle",
) -> float | None:
    if not (length_m and width_m and depth_m):
        return None
    l_f, w_f, d_f = float(length_m), float(width_m), float(depth_m)
    if shape == "circle_oval":
        return round(math.pi * (l_f / 2.0) * (w_f / 2.0) * d_f, 2)
    return round(l_f * w_f * d_f, 2)
