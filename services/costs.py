"""Production cost calculations (feed, manual costs, KPIs)."""
from __future__ import annotations

from services.core import parse_date

COST_CATEGORIES = ("feed", "vet", "labor", "energy", "bedding", "other")


def ration_cost_per_cow_day(ration_result):
    """Feed cost of one cow for one day, taken from an optimizer/balance result."""
    if not ration_result:
        return 0.0
    return float(ration_result.get("cost") or 0.0)


def scale_ration_to_pen(per_feed, head_count, days):
    """Scale a per-cow ration to a pen for a number of days."""
    heads = max(float(head_count or 0), 0.0)
    span = max(float(days or 0), 0.0)
    factor = heads * span
    rows = []
    total = 0.0
    for item in per_feed or []:
        kg_ms = float(item.get("kg_ms") or 0.0) * factor
        kg_as_fed = float(item.get("kg_brut") or 0.0) * factor
        cost = float(item.get("cost") or 0.0) * factor
        total += cost
        rows.append({
            "feed_id": item.get("id"),
            "name": item.get("name"),
            "kg_dm": round(kg_ms, 3),
            "kg_as_fed": round(kg_as_fed, 3),
            "cost": round(cost, 2),
        })
    return {"head_count": heads, "days": span, "per_feed": rows, "total_cost": round(total, 2)}


def feed_cost_entries(group_code, per_feed, head_count, days, day, notes=None):
    """Lignes de coûts alimentaires (catégorie ``feed``) pour la table ``costs``.

    Le coût est la ration par vache (``per_feed`` du moteur de rationnement, clés
    ``kg_brut``/``cost``) mise à l'échelle têtes × jours, un enregistrement par aliment,
    affecté au groupe via ``animal_group_code``. Les coûts alimentaires restent ainsi
    séparés des coûts saisis manuellement (mêmes colonnes, catégorie ``feed``).
    """
    parsed_day = parse_date(day)
    if parsed_day is None:
        raise ValueError("Une date valide est requise pour enregistrer les coûts alimentaires.")
    scaled = scale_ration_to_pen(per_feed, head_count, days)
    entries = []
    for item in scaled["per_feed"]:
        if float(item["cost"]) <= 0:
            continue
        detail = f"{item['name']} — {item['kg_as_fed']:,.1f} kg brut au total"
        if notes:
            detail = f"{detail} ({notes})"
        entries.append({
            "date": parsed_day.isoformat(),
            "category": "feed",
            "amount": item["cost"],
            "animal_group_code": group_code,
            "notes": detail,
        })
    return entries


def cost_totals(cost_rows, categories=None):
    """Sum expense cost rows per category, ignoring income entries."""
    wanted = tuple(categories) if categories else COST_CATEGORIES
    totals = {category: 0.0 for category in wanted}
    for row in cost_rows or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("tx_type") or "expense").strip().lower() == "income":
            continue
        category = str(row.get("category") or "").strip().lower() or "other"
        if category not in totals:
            totals[category] = 0.0
        raw_amount = row.get("amount")
        try:
            amount = float(raw_amount if raw_amount not in (None, "") else 0.0)
        except (TypeError, ValueError):
            amount = 0.0
        totals[category] += amount
    grand_total = sum(totals.values())
    rounded = {cat: round(val, 2) for cat, val in totals.items()}
    return {"by_category": rounded, "total": round(grand_total, 2)}


def cost_per_cow_per_day(total_cost, head_count, days):
    """Total cost divided by cow-days."""
    heads = float(head_count or 0)
    span = float(days or 0)
    if heads <= 0 or span <= 0:
        return None
    return round(float(total_cost or 0) / (heads * span), 2)


def cost_per_litre(total_cost, litres):
    """Total cost divided by litres produced."""
    volume = float(litres or 0)
    if volume <= 0:
        return None
    return round(float(total_cost or 0) / volume, 3)


def feed_share(feed_cost, total_cost):
    """Feed cost as a share of the total cost, in percent."""
    total = float(total_cost or 0)
    if total <= 0:
        return None
    return round((float(feed_cost or 0) / total) * 100.0, 2)


def margin(revenue, total_cost):
    """Gross margin: revenue minus total cost."""
    return round(float(revenue or 0) - float(total_cost or 0), 2)


def replacement_cost(entry_rows, first_calving_date=None):
    """Cumulative cost of a heifer from birth until her first calving."""
    cutoff = parse_date(first_calving_date)
    total = 0.0
    counted = 0
    for row in entry_rows or []:
        day = parse_date(row.get("date"))
        if day is None:
            continue
        if cutoff is not None and day > cutoff:
            continue
        total += float(row.get("amount") or 0.0)
        counted += 1
    return {"total": round(total, 2), "entries": counted}


def cost_kpis(cost_rows, litres=None, head_count=None, days=None, milk_price=0.0,
              feed_cost=None, total_cost=None):
    """KPIs d'une période sur des lignes de coûts (agrégation des helpers ci-dessus).

    ``feed_cost``/``total_cost`` peuvent être imposés (coût total incluant des coûts hors
    table ``costs``) ; sinon on les déduit de ``cost_rows``. ``litres`` = lait de la
    période, ``head_count`` × ``days`` = vaches-jours, ``milk_price`` = prix de vente du
    lait (DA/L) : la marge n'est calculée que si le prix est renseigné.
    """
    totals = cost_totals(cost_rows)
    feed = float(totals["by_category"].get("feed", 0.0))
    overall = float(total_cost) if total_cost is not None else totals["total"]
    if feed_cost is not None:
        feed = float(feed_cost)
    span_heads = float(head_count or 0) * float(days or 0)
    revenue = round(float(litres or 0) * float(milk_price or 0), 2)
    kpis = {
        "total_cost": overall,
        "feed_cost": feed,
        "feed_share": feed_share(feed, overall),
        "feed_per_cow_day": round(feed / span_heads, 2) if span_heads > 0 else None,
        "total_per_cow_day": round(overall / span_heads, 2) if span_heads > 0 else None,
        "per_litre": cost_per_litre(overall, litres),
        "revenue": revenue,
        "margin": margin(revenue, overall) if float(milk_price or 0) > 0 else None,
    }
    return kpis
