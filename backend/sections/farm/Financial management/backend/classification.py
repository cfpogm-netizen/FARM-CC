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
_REVENUE_STREAM_KEYS = ("milk", "meat_live_animals", "organic_fertilizer", "crops_other")

_DOMAIN_LABELS = {
    "livestock": ("Élevage", "تربية المواشي"),
    "crops_seeds": ("Cultures & Semences", "المحاصيل والبذور"),
    "operations": ("Main-d’œuvre & Opérations", "اليد العاملة والعمليات"),
    "energy": ("Énergie", "الطاقة"),
    "custom": ("Coûts personnalisés", "التكاليف المخصصة"),
}

_REVENUE_STREAM_META = {
    "milk": {
        "label_fr": "Lait",
        "label_ar": "الحليب",
        "color": "#2c74a7",
    },
    "meat_live_animals": {
        "label_fr": "Viande & Animaux vivants",
        "label_ar": "اللحوم والحيوانات الحية",
        "color": "#2F6F4E",
    },
    "organic_fertilizer": {
        "label_fr": "Engrais organique",
        "label_ar": "السماد العضوي",
        "color": "#4c9a3a",
    },
    "crops_other": {
        "label_fr": "Cultures & Autres revenus",
        "label_ar": "المحاصيل وإيرادات أخرى",
        "color": "#d98a1e",
    },
}

_RE_SOLAR = re.compile(
    r"solaire|solar|panneau|photovolt|onduleur|batterie\s*solaire|شمس|طاق[ةه]\s*شمسي"
)
_RE_FUEL = re.compile(
    r"carburant|diesel|gasoil|gasoline|petrol|p[eé]trole|essence|fuel|mazout|بنزين|مازوت|وقود"
)
_RE_ELECTRICITY = re.compile(
    r"[eé]nergie|[eé]lectricit|sonelgaz|كهر|طاقة"
)
_RE_WATER = re.compile(
    r"\beau\b|\bwater\b|\bماء\b"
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

_RE_REV_MILK = re.compile(
    r"\blait\b|laitier|vent[eé]\s*de?\s*lait|\bmilk\b|milk[_\s]?sale|halib|حليب|مركز\s*الحليب"
)
_RE_REV_FERTILIZER = re.compile(
    r"fumier|compost|engrais\s*organique|d[eé]chets?\s*organiques?|organic[_\s]*(?:waste|fertilizer|manure)|"
    r"fertilizer[_\s]*sale|compost[_\s]*sale|manure|lisier|terreau|"
    r"سماد\s*عضوي|مخلفات\s*عضوية|روث|كمبوست"
)
_RE_REV_MEAT = re.compile(
    r"viande|\bmeat\b|meat[_\s]*sale|carcasse|abattage|لحم|لحوم|ذبيحة"
)
_RE_REV_LIVE_ANIMALS = re.compile(
    r"animaux?\s*vivants?|poids\s*vif|live[_\s]*(?:animal|production|lamb|sheep|cow|calf)|"
    r"animal[_\s]*sale|livestock[_\s]*sale|agneau|veau|vache|taureau|g[eé]nisse|brebis|mouton|"
    r"ovin|bovin|caprin|ch[eè]vre|poulet|volaille|dinde|pigeon|lapin|poisson|b[eê]tail|cheptel|"
    r"حيوان|حيوانات\s*حية|وزن\s*حي|أغنام|خروف|كبش|نعجة|عجل|بقرة|أبقار|ماعز|دجاج|ديك\s*رومي|حمام|سمك"
)
_RE_REV_CROPS = re.compile(
    r"crop[_\s]*sale|vente\s*(?:de\s*)?culture|r[eé]colte|bl[eé]|orge|luzerne|ma[iï]s|avoine|"
    r"triticale|sorgho|f[eé]verole|fourrage|foin|paille|wheat|barley|alfalfa|corn|oats|"
    r"محصول|محاصيل|قمح|شعير|فصة|ذرة|شوفان|تبن|دريس"
)

_LIVESTOCK_EXPLICIT_CATS = (
    "feed", "vet", "medicine", "supplement", "insemination", "bedding",
    "milk_sale", "animal_sale", "meat_sale", "live_animal_sale",
)
_LIVESTOCK_EXPLICIT_SUBCATS = ("feed", "vet", "insemination", "bedding")
_ENERGY_EXPLICIT_SUBCATS = ("solar", "fuel", "petroleum", "electricity", "water", "energy")
_CROP_EXPLICIT_CATS = ("seeds", "inputs", "crop_sale")
_CROP_EXPLICIT_SUBCATS = ("seeds", "fertilizer", "phytosanitary", "irrigation", "harvest", "crop")
_OPS_EXPLICIT_CATS = ("labor", "maintenance", "equipment")
_OPS_EXPLICIT_SUBCATS = ("wages", "labor", "maintenance", "equipment", "overhead")


def _norm_tx_type(value: Any) -> str:
    return "income" if str(value or "expense").strip().lower() == "income" else "expense"


def _norm_payment_status(value: Any) -> str:
    st = str(value or "paid").strip().lower()
    return st if st in _VALID_PAYMENT_STATUSES else "paid"


def _cost_payment_breakdown(row: dict) -> tuple[float, float, str]:
    """Retourne ``(paid_amount, remaining_amount, normalized_status)`` pour une ligne de ``costs``."""
    amt = max(0.0, float(row.get("amount") or 0.0))
    st = _norm_payment_status(row.get("payment_status"))
    raw_paid = row.get("amount_paid")
    if st == "paid":
        paid = amt
    elif st in ("unpaid", "pending"):
        paid = 0.0
    else:  # partial
        if raw_paid not in (None, ""):
            try:
                paid = min(amt, max(0.0, float(raw_paid)))
            except (TypeError, ValueError):
                paid = 0.0
        else:
            paid = 0.0
    remaining = max(0.0, amt - paid)
    return round(paid, 2), round(remaining, 2), st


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
    Les catégories/sous-catégories explicites ont priorité sur les mots-clés libres
    des notes afin d'éviter les faux positifs (ex. « water » dans une note d'aliment).
    """
    cat = str(row.get("category") or "other").strip().lower()
    subcat = str(row.get("subcategory") or "").strip().lower()
    custom_cat = str(row.get("custom_category") or "").strip()
    title = str(row.get("title") or "").strip().lower()
    desc = str(row.get("description") or row.get("notes") or "").strip().lower()
    head_blob = " ".join(part for part in (cat, subcat, custom_cat.lower(), title) if part)
    blob = " ".join(part for part in (head_blob, desc) if part)

    # 1. Catégories et sous-catégories explicites en priorité
    if cat == "energy" or subcat in _ENERGY_EXPLICIT_SUBCATS:
        if subcat == "solar" or _RE_SOLAR.search(blob):
            return "energy", "solar"
        if subcat in ("fuel", "petroleum") or _RE_FUEL.search(blob):
            return "energy", "fuel"
        return "energy", "other_energy"

    if cat == "custom" or (bool(custom_cat) and cat in ("custom", "other", "")):
        return "custom", (custom_cat or "custom")

    if cat in _LIVESTOCK_EXPLICIT_CATS or subcat in _LIVESTOCK_EXPLICIT_SUBCATS:
        if scope == "crop" or bool(c_code):
            return "crops_seeds", "other_crop"
        return "livestock", (a_code or "cows")

    if (
        scope == "crop"
        or bool(c_code)
        or cat in _CROP_EXPLICIT_CATS
        or subcat in _CROP_EXPLICIT_SUBCATS
    ):
        if cat == "seeds" or subcat == "seeds" or _RE_SEEDS.search(blob):
            return "crops_seeds", "seeds"
        if cat == "inputs" or subcat in ("fertilizer", "phytosanitary", "irrigation") or _RE_INPUTS.search(blob):
            return "crops_seeds", "inputs"
        return "crops_seeds", "other_crop"

    if cat in _OPS_EXPLICIT_CATS or subcat in _OPS_EXPLICIT_SUBCATS:
        if cat == "labor" or subcat in ("wages", "labor") or _RE_LABOR.search(blob):
            return "operations", "labor"
        if cat in ("maintenance", "equipment") or subcat in ("maintenance", "equipment") or _RE_MAINT.search(blob):
            return "operations", "maintenance"
        return "operations", "overhead"

    # 2. Inférence par mots-clés uniquement si la catégorie est générique/ambiguë
    energy_kw_blob = blob if scope == "overhead" else head_blob
    is_solar_kw = bool(_RE_SOLAR.search(energy_kw_blob))
    is_fuel_kw = bool(_RE_FUEL.search(energy_kw_blob))
    is_elec_kw = bool(_RE_ELECTRICITY.search(energy_kw_blob))
    is_water_energy = (scope == "overhead") and bool(_RE_WATER.search(blob))
    if is_solar_kw or is_fuel_kw or is_elec_kw or is_water_energy:
        if is_solar_kw:
            return "energy", "solar"
        if is_fuel_kw:
            return "energy", "fuel"
        return "energy", "other_energy"

    if (scope != "species") and (
        _RE_SEEDS.search(blob) or _RE_INPUTS.search(blob) or _RE_CROPS.search(blob)
    ):
        if _RE_SEEDS.search(blob):
            return "crops_seeds", "seeds"
        if _RE_INPUTS.search(blob):
            return "crops_seeds", "inputs"
        return "crops_seeds", "other_crop"

    ops_blob = blob if scope == "overhead" else head_blob
    if scope == "overhead" or _RE_LABOR.search(ops_blob) or _RE_MAINT.search(ops_blob):
        if _RE_LABOR.search(ops_blob):
            return "operations", "labor"
        if _RE_MAINT.search(ops_blob):
            return "operations", "maintenance"
        return "operations", "overhead"

    return "livestock", (a_code or "cows")


def classify_revenue_stream(
    row: dict,
    *,
    source_table: str = "transactions",
    scope: str = "species",
    a_code: str | None = None,
    c_code: str | None = None,
    linked_production: dict | None = None,
) -> tuple[str, str]:
    """Classe une ligne de recette dans l'un des 4 flux exclusifs.

    Flux canoniques :
    - ``milk`` : paiements du centre laitier + ventes directes de lait
    - ``meat_live_animals`` : ventes de viande + ventes d'animaux vivants (veaux, agneaux, sujets...)
    - ``organic_fertilizer`` : ventes d'engrais organique / fumier / compost / déchets organiques
    - ``crops_other`` : ventes de cultures et autres recettes diverses
    """
    if source_table == "milk_center_payments":
        return "milk", "milk_center"

    cat = str(row.get("category") or "").strip().lower()
    subcat = str(row.get("subcategory") or "").strip().lower()
    custom_cat = str(row.get("custom_category") or "").strip().lower()
    title = str(row.get("title") or "").strip().lower()
    desc = str(row.get("description") or row.get("notes") or "").strip().lower()
    lp = linked_production or {}
    m_key = str(lp.get("metric_key") or "").strip().lower()
    m_type = str(lp.get("metric_type") or "").strip().lower()

    head_blob = " ".join(p for p in (cat, subcat, custom_cat, title, m_key, m_type) if p)
    blob = " ".join(p for p in (head_blob, desc) if p)

    # 1. Lait (ventes directes ou relevé de production laitier)
    if (
        m_key == "milk"
        or cat in ("milk_sale", "milk")
        or subcat in ("milk", "milk_sale")
        or _RE_REV_MILK.search(blob)
    ):
        return "milk", "milk_direct"

    # 2. Engrais organique / fumier / compost (prioritaire avant viande/cultures pour ne pas absorber le fumier animal)
    if (
        m_key == "organic_waste"
        or cat in ("fertilizer_sale", "organic_fertilizer", "compost_sale", "organic_waste", "manure_sale")
        or subcat in ("organic_fertilizer", "compost", "organic_waste", "manure", "fertilizer", "fertilizer_sale")
        or _RE_REV_FERTILIZER.search(blob)
    ):
        return "organic_fertilizer", "organic_fertilizer"

    # 3. Viande & Animaux vivants
    if (
        m_key in ("meat", "live_production")
        or cat in ("animal_sale", "meat_sale", "live_animal_sale", "livestock_sale")
        or subcat in ("meat", "meat_sale", "live_production", "live_animal", "live_animals", "animal_sale")
        or _RE_REV_MEAT.search(blob)
        or _RE_REV_LIVE_ANIMALS.search(blob)
    ):
        is_meat = m_key == "meat" or cat == "meat_sale" or subcat in ("meat", "meat_sale") or bool(_RE_REV_MEAT.search(blob))
        return "meat_live_animals", ("meat" if is_meat else "live_animals")

    # 4. Cultures & Autres revenus
    if (
        scope == "crop"
        or bool(c_code)
        or cat == "crop_sale"
        or subcat in ("crop", "crop_sale", "harvest")
        or _RE_REV_CROPS.search(blob)
    ):
        return "crops_other", "crops"

    return "crops_other", "other_income"


def compute_financial_status(
    *,
    total_revenue: float,
    total_expenses: float,
    net_profit: float,
    margin_pct: float,
    cash_net: float,
    cash_in: float = 0.0,
    cash_out: float = 0.0,
    revenue_streams: list[dict[str, Any]] | None = None,
    domain_distribution: list[dict[str, Any]] | None = None,
    payables_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Évalue l'état de performance financière de la ferme :

    - ``succeeding`` : résultat net > 0, marge >= 10% et trésorerie nette >= 0
    - ``at_risk`` : résultat >= 0 proche du seuil d'équilibre (marge < 10%, résultat nul,
      tension de trésorerie nette < 0 malgré résultat positif, ou aucune écriture)
    - ``failing`` : résultat net < 0 (déficit / perte sur la période)
    """
    rev = round(float(total_revenue or 0.0), 2)
    exp = round(float(total_expenses or 0.0), 2)
    prof = round(float(net_profit or 0.0), 2)
    m_pct = round(float(margin_pct or 0.0), 1)
    c_net = round(float(cash_net or 0.0), 2)
    has_activity = bool(rev > 0 or exp > 0)

    if prof < 0:
        status = "failing"
        reason_code = "net_loss"
        label_fr = "En déficit / En perte"
        label_ar = "في عجز / خسارة مالية"
        badge_fr = "En déficit"
        badge_ar = "في عجز"
    elif not has_activity:
        status = "at_risk"
        reason_code = "no_activity"
        label_fr = "Aucune activité enregistrée"
        label_ar = "لا توجد عمليات مسجلة"
        badge_fr = "À surveiller"
        badge_ar = "تحت المراقبة"
    elif prof == 0 or m_pct < 10.0 or c_net < 0:
        status = "at_risk"
        if prof == 0:
            reason_code = "break_even"
        elif c_net < 0:
            reason_code = "cash_deficit"
        else:
            reason_code = "low_margin"
        label_fr = "À surveiller / Proche du seuil d’équilibre"
        label_ar = "تحت المراقبة / قرب نقطة التعادل"
        badge_fr = "À surveiller"
        badge_ar = "تحت المراقبة"
    else:
        status = "succeeding"
        reason_code = "profitable"
        label_fr = "Exploitation rentable / En réussite"
        label_ar = "المزرعة رابحة / أداء ناجح"
        badge_fr = "Rentable"
        badge_ar = "رابحة"

    rev_drivers = sorted(
        [
            {
                "key": s["key"],
                "label_fr": s["label_fr"],
                "label_ar": s["label_ar"],
                "amount": round(float(s.get("amount") or 0.0), 2),
                "share_pct": round(float(s.get("share_pct") or 0.0), 1),
            }
            for s in (revenue_streams or [])
            if float(s.get("amount") or 0.0) > 0
        ],
        key=lambda x: -x["amount"],
    )
    cost_drivers = sorted(
        [
            {
                "key": d["domain"],
                "label_fr": _DOMAIN_LABELS.get(d["domain"], (d["domain"], d["domain"]))[0],
                "label_ar": _DOMAIN_LABELS.get(d["domain"], (d["domain"], d["domain"]))[1],
                "amount": round(float(d.get("expenses") or 0.0), 2),
                "share_pct": round(float(d.get("share_pct") or 0.0), 1),
            }
            for d in (domain_distribution or [])
            if float(d.get("expenses") or 0.0) > 0
        ],
        key=lambda x: -x["amount"],
    )

    top_rev = rev_drivers[0] if rev_drivers else None
    top_cost = cost_drivers[0] if cost_drivers else None

    pay = payables_summary or {}
    overdue_count = int(pay.get("overdue_count") or 0)

    fr_parts = []
    ar_parts = []
    if top_rev:
        fr_parts.append(f"Moteur de recettes : {top_rev['label_fr']} ({top_rev['amount']:,.0f} DA · {top_rev['share_pct']:.1f}%)".replace(",", " "))
        ar_parts.append(f"أكبر مصدر إيرادات: {top_rev['label_ar']} ({top_rev['amount']:,.0f} دج · {top_rev['share_pct']:.1f}%)".replace(",", " "))
    else:
        fr_parts.append("Aucune recette enregistrée sur la période")
        ar_parts.append("لا توجد إيرادات مسجلة في هذه الفترة")
    if top_cost:
        fr_parts.append(f"Poste de coût principal : {top_cost['label_fr']} ({top_cost['amount']:,.0f} DA · {top_cost['share_pct']:.1f}%)".replace(",", " "))
        ar_parts.append(f"أكبر بند تكاليف: {top_cost['label_ar']} ({top_cost['amount']:,.0f} دج · {top_cost['share_pct']:.1f}%)".replace(",", " "))
    else:
        fr_parts.append("Aucune dépense enregistrée sur la période")
        ar_parts.append("لا توجد مصاريف مسجلة في هذه الفترة")
    if reason_code == "cash_deficit":
        fr_parts.append("Attention : trésorerie encaissée négative")
        ar_parts.append("تنبيه: صافي السيولة النقدية سلبي")
    if overdue_count > 0:
        fr_parts.append(f"{overdue_count} facture(s) en retard")
        ar_parts.append(f"{overdue_count} فاتورة متأخرة")

    return {
        "status": status,
        "reason_code": reason_code,
        "has_activity": has_activity,
        "label_fr": label_fr,
        "label_ar": label_ar,
        "badge_fr": badge_fr,
        "badge_ar": badge_ar,
        "total_revenue": rev,
        "total_expenses": exp,
        "net_profit": prof,
        "margin_pct": m_pct,
        "cash_net": c_net,
        "cash_in": round(float(cash_in or 0.0), 2),
        "cash_out": round(float(cash_out or 0.0), 2),
        "top_revenue_driver": top_rev,
        "top_cost_driver": top_cost,
        "top_revenue_drivers": rev_drivers[:3],
        "top_cost_drivers": cost_drivers[:3],
        "summary_fr": " · ".join(fr_parts),
        "summary_ar": " · ".join(ar_parts),
    }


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
