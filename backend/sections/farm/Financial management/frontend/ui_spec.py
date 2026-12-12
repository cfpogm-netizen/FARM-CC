"""Métadonnées d'affichage et contrats d'onglets pour la gestion financière."""
from __future__ import annotations

MAIN_TABS: tuple[dict[str, str], ...] = (
    {
        "id": "overview",
        "label_fr": "Vue générale",
        "label_ar": "نظرة عامة",
        "route": "#/finance",
    },
    {
        "id": "production",
        "label_fr": "Coûts de production & espèces",
        "label_ar": "تكاليف الإنتاج والأنواع",
        "route": "#/costs",
    },
    {
        "id": "ledger",
        "label_fr": "Journal & paiements",
        "label_ar": "السجل والمدفوعات",
        "route": "#/finance/ledger",
    },
)

SUBPAGES: tuple[dict[str, str], ...] = (
    {"id": "overview", "label_fr": "Tableau financier", "label_ar": "لوحة المالية", "route": "#/finance"},
    {"id": "cows", "label_fr": "Vaches & Lait", "label_ar": "الأبقار والحليب", "route": "#/finance/cows"},
    {"id": "livestock", "label_fr": "Élevage & Espèces", "label_ar": "الماشية والأنواع", "route": "#/finance/livestock"},
    {"id": "crops", "label_fr": "Cultures & Semences", "label_ar": "المحاصيل والبذور", "route": "#/finance/crops"},
    {"id": "operations", "label_fr": "Main-d’œuvre & Ferme", "label_ar": "اليد العاملة والمزرعة", "route": "#/finance/operations"},
    {"id": "energy", "label_fr": "Énergie (Solaire & Carburant)", "label_ar": "الطاقة (الشمسي والوقود)", "route": "#/finance/energy"},
    {"id": "ledger", "label_fr": "Coûts personnalisés & Échéances", "label_ar": "التكاليف المخصصة والمستحقات", "route": "#/finance/ledger"},
)

FINANCE_TABS: tuple[dict[str, str], ...] = (
    {"id": "all", "label_fr": "Toute la ferme", "label_ar": "المزرعة بأكملها", "scope": "all"},
    {"id": "general", "label_fr": "Général", "label_ar": "عام", "scope": "species"},
    {"id": "crop", "label_fr": "Cultures", "label_ar": "المحاصيل", "scope": "crop"},
    {"id": "overhead", "label_fr": "Frais généraux", "label_ar": "المصاريف العامة", "scope": "overhead"},
)

FINANCE_SCOPES: tuple[str, ...] = ("all", "species", "crop", "overhead")
TX_TYPES: tuple[str, ...] = ("expense", "income")

PERIOD_PRESETS: tuple[dict[str, object], ...] = (
    {"id": "all", "days": None, "label_fr": "Toutes les périodes", "label_ar": "كل الفترات"},
    {"id": "30", "days": 30, "label_fr": "30 derniers jours", "label_ar": "آخر 30 يومًا"},
    {"id": "90", "days": 90, "label_fr": "90 derniers jours", "label_ar": "آخر 90 يومًا"},
    {"id": "365", "days": 365, "label_fr": "12 derniers mois", "label_ar": "آخر 12 شهرًا"},
)

ROUTE_ALIASES: dict[str, dict[str, str]] = {
    "finance": {"main_tab": "overview", "prod_tab": "all"},
    "finance/cows": {"main_tab": "cows", "prod_tab": "cows"},
    "finance/livestock": {"main_tab": "livestock", "prod_tab": "general"},
    "finance/crops": {"main_tab": "crops", "prod_tab": "crop"},
    "finance/operations": {"main_tab": "operations", "prod_tab": "overhead"},
    "finance/energy": {"main_tab": "energy", "prod_tab": "all"},
    "finance/ledger": {"main_tab": "ledger", "prod_tab": "all"},
    "finance/custom": {"main_tab": "ledger", "prod_tab": "all"},
    "financial-management": {"main_tab": "overview", "prod_tab": "all"},
    "financial_management": {"main_tab": "overview", "prod_tab": "all"},
    "costs": {"main_tab": "production", "prod_tab": "all"},
}


def get_financial_ui_spec() -> dict:
    """Retourne les métadonnées canoniques des onglets, sous-pages et périmètres financiers."""
    return {
        "main_tabs": [dict(t) for t in MAIN_TABS],
        "subpages": [dict(s) for s in SUBPAGES],
        "tabs": [dict(t) for t in FINANCE_TABS],
        "production_subtabs": [dict(t) for t in FINANCE_TABS],
        "scopes": list(FINANCE_SCOPES),
        "tx_types": list(TX_TYPES),
        "period_presets": [dict(p) for p in PERIOD_PRESETS],
        "route_aliases": {k: dict(v) for k, v in ROUTE_ALIASES.items()},
        "tables": ["transactions", "milk_center_payments", "costs"],
    }
