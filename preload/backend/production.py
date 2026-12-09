"""Generic production & harvest calculation engines (zero hardcoded species/crops)."""
from __future__ import annotations

from typing import Any, Iterable

from .utils import to_float, to_pos_float


def calculate_production_metrics(
    quantity: Any,
    *,
    method: str | None = None,
    unit_weight: Any = None,
    head_count: Any = None,
    unit_price: Any = 0.0,
    revenue_amount: Any = None,
    revenue_pinned: Any = None,
    disposition: str = "sold",
    allowed_methods: Iterable[str] = (),
) -> dict:
    """Compute effective volume, unit-weight projection, and revenue for any output log."""
    qty = to_pos_float(quantity, "Quantité", 0.0)
    calc_method = str(method or "").strip() or None
    method_set = {str(m) for m in (allowed_methods or ())}
    if calc_method and method_set and calc_method not in method_set:
        calc_method = None

    uw = to_float(unit_weight, 0.0) if unit_weight not in (None, "") else None
    hc = int(to_pos_float(head_count, "Nombre d'unités", 0)) if head_count not in (None, "", 0, "0") else None
    up = to_float(unit_price, 0.0) if unit_price not in (None, "") else 0.0
    if up < 0:
        raise ValueError("Le prix unitaire doit être positif ou nul.")
    disp = str(disposition or "sold").strip().lower()

    effective = qty
    computed_value = None
    if calc_method in ("per_head", "per_animal"):
        heads = hc if (hc and hc > 0) else 1
        effective = round(qty * heads, 3)
        if uw not in (None, 0.0):
            computed_value = round(effective * uw, 3)
        elif hc and hc > 0:
            computed_value = effective
    elif calc_method == "fixed":
        effective = 1.0
        computed_value = round(uw, 3) if uw not in (None, 0.0) else round(qty, 3)
    elif uw not in (None, 0.0):
        computed_value = round(qty * uw, 3)

    formula_rev = 0.0
    if disp == "sold" and up > 0:
        billable = qty
        if calc_method in ("per_head", "per_animal") and (hc or uw not in (None, 0.0)):
            billable = computed_value if computed_value is not None else effective
        elif calc_method == "fixed":
            billable = computed_value if computed_value is not None else qty
        elif uw not in (None, 0.0) and computed_value is not None:
            billable = computed_value
        formula_rev = round(billable * up, 2)

    has_exp_rev = revenue_amount not in (None, "")
    if revenue_pinned is not None:
        explicit_pin = revenue_pinned in (True, 1, "1", "true", "True")
        use_explicit_rev = explicit_pin and has_exp_rev
        if use_explicit_rev:
            rev = round(to_pos_float(revenue_amount, "Revenu estimé / vente", 0.0), 2)
        else:
            rev = formula_rev
        is_pinned = bool(explicit_pin)
    elif has_exp_rev:
        rev = round(to_pos_float(revenue_amount, "Revenu estimé / vente", 0.0), 2)
        is_pinned = bool(disp != "sold" or up <= 0 or abs(rev - formula_rev) > 0.01)
    else:
        rev = formula_rev
        is_pinned = False

    return {
        "quantity": qty,
        "calculation_method": calc_method,
        "unit_weight": uw,
        "head_count": hc,
        "unit_price": up,
        "effective_quantity": effective,
        "computed_value": computed_value,
        "formula_revenue": formula_rev,
        "revenue_amount": rev,
        "revenue_pinned": is_pinned,
    }


def compute_yield_harvest(
    data: dict | None = None,
    *,
    moisture_threshold_pct: float = 15.0,
    max_moisture_pct: float = 90.0,
    max_loss_pct: float = 95.0,
) -> dict:
    """Generic area x rate harvest calculator with moisture normalization, spoilage loss, and unit cost."""
    d = dict(data or {})
    area = to_pos_float(d.get("area_harvested_ha"), "Surface récoltée (ha)", 0.0)
    rate = to_pos_float(d.get("yield_rate"), "Taux de rendement (kg/ha)", 0.0)
    expected_kg = round(area * rate, 2)

    gross_raw = d.get("gross_harvested_kg")
    gross_kg = to_pos_float(gross_raw, "Poids brut récolté (kg)", expected_kg) if gross_raw not in (None, "") else expected_kg
    moisture_pct = min(float(max_moisture_pct), to_pos_float(d.get("moisture_pct"), "Humidité (%)", 0.0))
    loss_pct = min(float(max_loss_pct), to_pos_float(d.get("loss_pct"), "Pertes (%)", 0.0))
    bales = int(to_pos_float(d.get("bales_count"), "Nombre de balles", 0))
    prod_cost = to_pos_float(d.get("production_cost"), "Coût de production", 0.0)

    thr = float(moisture_threshold_pct)
    moisture_loss_kg = round(gross_kg * (max(0.0, moisture_pct - thr) / 100.0) if moisture_pct > thr else 0.0, 2)
    after_moisture = max(0.0, gross_kg - moisture_loss_kg)
    spoilage_loss_kg = round(after_moisture * (loss_pct / 100.0), 2)
    net_yield_kg = round(max(0.0, after_moisture - spoilage_loss_kg), 2)
    variance_kg = round(net_yield_kg - expected_kg, 2)
    cost_per_kg = round(prod_cost / net_yield_kg, 2) if net_yield_kg > 0 and prod_cost > 0 else 0.0

    return {
        "area_harvested_ha": area,
        "yield_rate": rate,
        "expected_yield_kg": expected_kg,
        "gross_harvested_kg": gross_kg,
        "bales_count": bales,
        "moisture_pct": moisture_pct,
        "loss_pct": loss_pct,
        "moisture_adjustment_kg": moisture_loss_kg,
        "spoilage_loss_kg": spoilage_loss_kg,
        "net_yield_kg": net_yield_kg,
        "variance_vs_expected_kg": variance_kg,
        "production_cost": prod_cost,
        "cost_per_kg": cost_per_kg,
    }
