"""ACTION_REGISTRY mapping action ids to handlers."""
from __future__ import annotations

from typing import Any, Callable

from .alerts import get_urgent_alerts
from .charts import generate_milk_chart
from .compare import compare_periods
from .cows import (
    calc_milk_average,
    lookup_cow,
)
from .diagnosis import (
    confirm_diagnosis,
    diagnose_disease,
)
from .farm_report import (
    get_farm_report,
    list_events,
    list_herd_table,
)
from .feed_calcs import (
    calc_best_feed_mix,
    calc_feed_stock,
    calc_group_needs,
)
from .greetings import (
    greeting,
    list_commands,
    navigate_app,
)
from .health_analysis import analyze_animal_health
from .health_reports import (
    cow_health_report,
    daily_profit_report,
)
from .herd_calcs import (
    calc_cost_margin,
    calc_growth_performance,
    calc_herd_summary,
    calc_milk_production,
    calc_repro_kpis,
)
from .printable_report import generate_printable_report
from .profits import calculate_profit
from .science import (
    evaluate_farm_operations,
    science_advisory,
)
from .settings import (
    calc_feed_cost,
    update_setting,
)
from .static_answers import (
    get_app_developer,
    static_answer,
)

ACTION_REGISTRY: dict[str, Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], tuple[str, dict[str, Any]]]] = {
    "generate_milk_chart": generate_milk_chart,
    "generate_printable_report": generate_printable_report,
    "get_urgent_alerts": get_urgent_alerts,
    "navigate_app": navigate_app,
    "calc_milk_average": calc_milk_average,
    "calc_feed_cost": calc_feed_cost,
    "update_setting": update_setting,
    "get_farm_report": get_farm_report,
    "lookup_cow": lookup_cow,
    "greeting": greeting,
    "list_commands": list_commands,
    "calc_best_feed_mix": calc_best_feed_mix,
    "calc_group_needs": calc_group_needs,
    "calc_feed_stock": calc_feed_stock,
    "calc_repro_kpis": calc_repro_kpis,
    "calc_growth_performance": calc_growth_performance,
    "calc_cost_margin": calc_cost_margin,
    "calc_herd_summary": calc_herd_summary,
    "calc_milk_production": calc_milk_production,
    "calculate_profit": calculate_profit,
    "cow_health_report": cow_health_report,
    "daily_profit_report": daily_profit_report,
    "evaluate_farm_operations": evaluate_farm_operations,
    "science_advisory": science_advisory,
    "list_herd_table": list_herd_table,
    "list_events": list_events,
    "static_answer": static_answer,
    "get_app_developer": get_app_developer,
    "compare_periods": compare_periods,
    "diagnose_disease": diagnose_disease,
    "confirm_diagnosis": confirm_diagnosis,
    "health_analysis": analyze_animal_health,
}
