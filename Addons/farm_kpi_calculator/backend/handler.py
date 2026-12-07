"""Sample Lego Addon: Milk Margin & IOFC Calculator.

Uses:
  * ``sdk.farm.select(...)`` (read-only core snapshot) to pull live herd & 30d milk averages
  * ``sdk.assets.read_json("presets.json")`` for default benchmarks
  * ``sdk.db`` (isolated ``data/farm_kpi_calculator.db``) to store user simulations
"""
from __future__ import annotations

from datetime import datetime, timezone


def _ensure_schema(sdk) -> None:
    sdk.db.executescript(
        """
        CREATE TABLE IF NOT EXISTS iofc_simulations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            lactating_cows INTEGER NOT NULL,
            avg_liters_day REAL NOT NULL,
            milk_price_da REAL NOT NULL,
            feed_cost_cow_day REAL NOT NULL,
            daily_revenue_da REAL NOT NULL,
            daily_feed_cost_da REAL NOT NULL,
            daily_iofc_da REAL NOT NULL,
            feed_share_pct REAL NOT NULL
        );
        """
    )


def _live_farm_baseline(sdk) -> dict:
    cows_rows = sdk.farm.select("SELECT COUNT(*) AS n FROM cows")
    cows_count = int((cows_rows[0]["n"] if cows_rows else 0) or 0)

    milk_rows = sdk.farm.select(
        "SELECT COUNT(*) AS days, "
        "COALESCE(AVG(lactating), 0) AS avg_lactating, "
        "COALESCE(AVG(delivered + calves_milk + self_milk), 0) AS avg_total_l "
        "FROM (SELECT lactating, delivered, calves_milk, self_milk FROM milk ORDER BY day DESC LIMIT 30)"
    )
    m = milk_rows[0] if milk_rows else {}
    milk_days = int(m.get("days") or 0)
    avg_lact = int(round(float(m.get("avg_lactating") or 0))) or cows_count
    avg_total_l = float(m.get("avg_total_l") or 0.0)
    avg_l_per_cow = round(avg_total_l / avg_lact, 2) if avg_lact > 0 and avg_total_l > 0 else 18.0

    wh_rows = sdk.farm.select(
        "SELECT COUNT(*) AS items, COALESCE(SUM(quantity * COALESCE(unit_cost, 0)), 0) AS stock_val "
        "FROM warehouse_items"
    )
    wh = wh_rows[0] if wh_rows else {}

    return {
        "cows_count": cows_count,
        "lactating_estimate": max(1, avg_lact) if (avg_lact or cows_count) else 0,
        "milk_days_30d": milk_days,
        "avg_total_liters_day": round(avg_total_l, 1),
        "avg_liters_per_cow": avg_l_per_cow,
        "warehouse_items": int(wh.get("items") or 0),
        "warehouse_value_da": round(float(wh.get("stock_val") or 0.0), 2),
    }


def _compute_iofc(lactating: int, avg_l: float, milk_price: float, feed_cost_cow: float) -> dict:
    lact = max(0, int(lactating))
    liters_total = lact * max(0.0, float(avg_l))
    rev_day = liters_total * max(0.0, float(milk_price))
    cost_day = lact * max(0.0, float(feed_cost_cow))
    iofc_day = rev_day - cost_day
    share = (cost_day / rev_day * 100.0) if rev_day > 0 else 0.0
    return {
        "lactating_cows": lact,
        "avg_liters_day": round(float(avg_l), 2),
        "milk_price_da": round(float(milk_price), 2),
        "feed_cost_cow_day": round(float(feed_cost_cow), 2),
        "total_liters_day": round(liters_total, 1),
        "daily_revenue_da": round(rev_day, 1),
        "daily_feed_cost_da": round(cost_day, 1),
        "daily_iofc_da": round(iofc_day, 1),
        "monthly_iofc_da": round(iofc_day * 30.0, 1),
        "feed_share_pct": round(share, 1),
    }


def handle(action: str, params: dict, sdk) -> dict:
    _ensure_schema(sdk)
    presets = sdk.assets.read_json("presets.json")
    act = str(action or "summary").strip()

    if act == "summary":
        baseline = _live_farm_baseline(sdk)
        lact = baseline["lactating_estimate"] or 10
        avg_l = baseline["avg_liters_per_cow"] or 18.0
        calc = _compute_iofc(
            lact,
            avg_l,
            float(presets.get("default_milk_price_da", 85.0)),
            float(presets.get("default_feed_cost_cow_day_da", 950.0)),
        )
        history = sdk.db.query(
            "SELECT * FROM iofc_simulations ORDER BY id DESC LIMIT 12"
        )
        return {
            "baseline": baseline,
            "presets": presets,
            "estimate": calc,
            "history": history,
        }

    if act == "simulate":
        lact = int(params.get("lactating_cows") if params.get("lactating_cows") is not None else 10)
        avg_l = float(params.get("avg_liters_day") if params.get("avg_liters_day") is not None else 18.0)
        price = float(params.get("milk_price_da") if params.get("milk_price_da") is not None else presets.get("default_milk_price_da", 85.0))
        feed_cost = float(params.get("feed_cost_cow_day") if params.get("feed_cost_cow_day") is not None else presets.get("default_feed_cost_cow_day_da", 950.0))
        calc = _compute_iofc(lact, avg_l, price, feed_cost)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        sdk.db.execute(
            "INSERT INTO iofc_simulations(created_at, lactating_cows, avg_liters_day, milk_price_da, "
            "feed_cost_cow_day, daily_revenue_da, daily_feed_cost_da, daily_iofc_da, feed_share_pct) "
            "VALUES(?,?,?,?,?,?,?,?,?)",
            (
                now,
                calc["lactating_cows"],
                calc["avg_liters_day"],
                calc["milk_price_da"],
                calc["feed_cost_cow_day"],
                calc["daily_revenue_da"],
                calc["daily_feed_cost_da"],
                calc["daily_iofc_da"],
                calc["feed_share_pct"],
            ),
        )
        history = sdk.db.query("SELECT * FROM iofc_simulations ORDER BY id DESC LIMIT 12")
        return {"estimate": calc, "history": history}

    if act == "clear_history":
        sdk.db.execute("DELETE FROM iofc_simulations")
        return {"cleared": True, "history": []}

    raise ValueError(f"Action inconnue : {act}")
