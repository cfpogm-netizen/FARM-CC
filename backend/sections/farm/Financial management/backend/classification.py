"""Normalisation, filtrage par période/périmètre et classification par domaine financier."""
from __future__ import annotations

import re
import sqlite3
from datetime import date, timedelta
from typing import Any

_UNPAID_STATUSES = ("unpaid", "pending", "partial")
_VALID_PAYMENT_STATUSES = ("paid", "pending", "unpaid", "partial")
_VALID_RECURRENCE = ("monthly", "quarterly", "annual", "weekly")
_DOMAIN_KEYS = ("livestock", "crops_seeds", "operations", "energy", "custom")

_RE_SOLAR = re.compile(
    r"solaire|solar|panneau|photovolt|onduleur|batterie\s*solaire|شمس|طاق[ةه]\s*شمسي"
)
_RE_FUEL = re.compile(
    r"carburant|diesel|gasoil|gasoline|petrol|p[eé]trole|essence|fuel|mazout|بنزين|مازوت|وقود"
)
_RE_ENERGY = re.compile(
    r"[eé]nergie|[eé]lectricit|\beau\b|\bwater\b|sonelgaz|كهر|طاقة|\bماء\b"
)
_RE_SEEDS = re.compile(
    r"semence|seed|graine|plant\b|بذور|شتل"
)
_RE_INPUTS = re.compile(
    r"engrais|fertilis|phytosanit|pesticid|herbicid|fongicid|intrant|irrigation|سماد|أسمدة|مبيد|ري\b"
)
_RE_CROPS = re.compile(
    r"culture|parcelle|r[eé]colte|bl[eé]|orge|luzerne|ma[iï]s|avoine|محصول|زراع"
)
_RE_LABOR = re.compile(
    r"main[- ]d.oeuvre|salaire|ouvrier|personnel|wage|labor|يد\s*عاملة|أجر|عمال"
)
_RE_MAINT = re.compile(
    r"maintenance|r[eé]paration|[eé]quipement|mat[eé]riel|pi[eè]ce|صيانة|عتاد|معدات"
)


def _norm_tx_type(value: Any) -> str:
    return "income" if str(value or "expense").strip().lower() == "income" else "expense"


def _norm_payment_status(value: Any) -> str:
    st = str(value or "paid").strip().lower()
    return st if st in _VALID_PAYMENT_STATUSES else "paid"


def _norm_recurrence(value: Any) -> str:
    r = str(value or "monthly").strip().lower()
    return r if r in _VALID_RECURRENCE else "monthly"


def _norm_scope(
    scope: Any,
    animal_type_code: Any = None,
    crop_type_code: Any = None,
) -> tuple[str, str | None, str | None]:
    sc = str(scope or "species").strip().lower()
    if sc not in ("species", "crop", "overhead"):
        sc = "species"
    if sc == "species":
        a_code = str(animal_type_code or "cows").strip() or "cows"
        return "species", a_code, None
    if sc == "crop":
        c_code = str(crop_type_code or "").strip() or None
        return "crop", None, c_code
    return "overhead", None, None


def _norm_date(value: Any) -> str | None:
    if value in (None, ""):
        return None
    s = str(value).strip()
    if not s:
        return None
    return s[:10]


def resolve_period(
    today: date | None = None,
    *,
    days: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> tuple[str | None, str | None, int | None]:
    """Résout ``(date_from, date_to, days)`` sans ambiguïté."""
    df = _norm_date(date_from)
    dt = _norm_date(date_to)
    norm_days: int | None = None
    if days not in (None, ""):
        norm_days = int(days)
        if df is None and dt is None and norm_days > 0 and today is not None:
            df = (today - timedelta(days=norm_days)).isoformat()
    return df, dt, norm_days


def _in_range(day_str: Any, date_from: str | None, date_to: str | None) -> bool:
    if not day_str:
        return not (date_from or date_to)
    d = str(day_str).strip()[:10]
    if date_from and d < date_from:
        return False
    if date_to and d > date_to:
        return False
    return True


def _scope_matches(
    scope: str,
    a_code: str | None,
    c_code: str | None,
    scope_filter: str = "all",
    species_code: str = "",
    crop_code: str = "",
) -> bool:
    if species_code:
        return scope == "species" and a_code == species_code
    if crop_code:
        return scope == "crop" and c_code == crop_code
    sf = str(scope_filter or "all").strip()
    if sf and sf != "all":
        if sf in ("species", "crop", "overhead"):
            return scope == sf
        if sf.startswith("species:"):
            return scope == "species" and a_code == sf.split(":", 1)[1]
        if sf.startswith("crop:"):
            return scope == "crop" and c_code == sf.split(":", 1)[1]
    return True


def _milk_estimated(payment: dict) -> float:
    return float(payment.get("liters") or 0.0) * float(payment.get("price_per_liter") or 0.0)


def _milk_paid(payment: dict) -> float:
    return float(payment.get("amount_paid") or 0.0)


def _milk_recognized(payment: dict) -> float:
    paid = _milk_paid(payment)
    return paid if paid > 0 else _milk_estimated(payment)


def _animal_names(db, is_ar: bool = False) -> tuple[dict[tuple[str, int], str], str]:
    names = {
        (kind, row["id"]): row["number"]
        for kind, table in (("cow", "cows"), ("heifer", "heifers"), ("calf", "calves"))
        for row in db.rows(table)
    }
    herd_label = "القطيع" if is_ar else "Troupeau"
    return names, herd_label


def classify_domain(
    row: dict,
    *,
    scope: str,
    a_code: str | None,
    c_code: str | None,
) -> tuple[str, str]:
    """Classe une ligne financière dans l'un des 5 domaines exclusifs.

    Garantit l'absence de chevauchement : chaque ligne contribue à un seul domaine.
    """
    cat = str(row.get("category") or "other").strip().lower()
    subcat = str(row.get("subcategory") or "").strip().lower()
    custom_cat = str(row.get("custom_category") or "").strip()
    title = str(row.get("title") or "").strip().lower()
    desc = str(row.get("description") or row.get("notes") or "").strip().lower()
    blob = " ".join(part for part in (cat, subcat, custom_cat.lower(), title, desc) if part)

    if (
        cat == "energy"
        or subcat in ("solar", "fuel", "petroleum", "electricity", "water", "energy")
        or _RE_SOLAR.search(blob)
        or _RE_FUEL.search(blob)
        or _RE_ENERGY.search(blob)
    ):
        if subcat == "solar" or _RE_SOLAR.search(blob):
            return "energy", "solar"
        if subcat in ("fuel", "petroleum") or _RE_FUEL.search(blob):
            return "energy", "fuel"
        return "energy", "other_energy"

    is_explicit_crop = (
        scope == "crop"
        or bool(c_code)
        or cat in ("seeds", "inputs", "crop_sale")
        or subcat in ("seeds", "fertilizer", "phytosanitary", "irrigation", "harvest", "crop")
    )
    is_crop_kw = (scope != "species") and bool(
        _RE_SEEDS.search(blob) or _RE_INPUTS.search(blob) or _RE_CROPS.search(blob)
    )
    if is_explicit_crop or is_crop_kw:
        if cat == "seeds" or subcat == "seeds" or _RE_SEEDS.search(blob):
            return "crops_seeds", "seeds"
        if cat == "inputs" or subcat in ("fertilizer", "phytosanitary", "irrigation") or _RE_INPUTS.search(blob):
            return "crops_seeds", "inputs"
        return "crops_seeds", "other_crop"

    if cat == "custom" or bool(custom_cat):
        return "custom", (custom_cat or "custom")

    if (
        cat in ("labor", "maintenance", "equipment")
        or subcat in ("wages", "labor", "maintenance", "equipment", "overhead")
        or scope == "overhead"
        or _RE_LABOR.search(blob)
        or _RE_MAINT.search(blob)
    ):
        if cat == "labor" or subcat in ("wages", "labor") or _RE_LABOR.search(blob):
            return "operations", "labor"
        if cat in ("maintenance", "equipment") or subcat in ("maintenance", "equipment") or _RE_MAINT.search(blob):
            return "operations", "maintenance"
        return "operations", "overhead"

    return "livestock", (a_code or "cows")


def _monthly_factor(interval: str) -> float:
    return {
        "weekly": 4.33,
        "monthly": 1.0,
        "quarterly": 1.0 / 3.0,
        "annual": 1.0 / 12.0,
    }.get(interval, 1.0)


def _read_personnel_indicative(db) -> dict[str, Any]:
    """Lit les effectifs et salaires journaliers depuis ``farm_personnel`` à titre indicatif."""
    try:
        rows = [dict(r) for r in db.con.execute("SELECT full_name, role, daily_wage, status, assigned_scope FROM farm_personnel").fetchall()]
    except sqlite3.OperationalError:
        rows = []
    active = [r for r in rows if str(r.get("status") or "active").lower() == "active"]
    daily_payroll = round(sum(float(r.get("daily_wage") or 0.0) for r in active), 2)
    return {
        "total_count": len(rows),
        "active_count": len(active),
        "daily_payroll": daily_payroll,
        "monthly_estimate": round(daily_payroll * 30.0, 2),
        "staff": active[:30],
    }
