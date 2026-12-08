"""Generic, domain-agnostic breeding attempt, serial validation, and threshold alert helpers."""
from __future__ import annotations

from typing import Any, Iterable

from .utils import opt_str, parse_iso_date

_STANDARD_STRAW_TOKENS = frozenset({
    "standard", "std", "normal", "normale", "ordinaire", "عادية", "عادي",
})
_SEXED_STRAW_TOKENS = frozenset({
    "sexed", "sexée", "sexee", "sélectionnée par sexe", "selectionnee par sexe",
    "sex-selected", "محددة الجنس", "مختارة الجنس", "مختارة",
})


def normalize_straw_type(
    value: Any,
    allowed: Iterable[str] = ("standard", "sexed"),
    default: str = "standard",
) -> str:
    """Normalize straw classification into an allowed key without domain hardcoding."""
    allowed_set = tuple(str(x).strip().lower() for x in allowed if str(x).strip()) or ("standard", "sexed")
    fallback = str(default or allowed_set[0]).strip().lower()
    raw = str(value or "").strip().lower()
    if not raw:
        return fallback
    if raw in _STANDARD_STRAW_TOKENS and "standard" in allowed_set:
        return "standard"
    if raw in _SEXED_STRAW_TOKENS and "sexed" in allowed_set:
        return "sexed"
    if raw in allowed_set:
        return raw
    raise ValueError("Type de paillette invalide (standard ou sexée attendue).")


def validate_insemination_entry(
    data: dict | None,
    *,
    require_straw_serial: bool = True,
    allowed_straw_types: Iterable[str] = ("standard", "sexed"),
    default_straw_type: str = "standard",
) -> dict[str, Any]:
    """Validate and normalize one insemination record payload."""
    payload = dict(data or {})
    parsed_date = parse_iso_date(payload.get("event_date"))
    if parsed_date is None:
        raise ValueError("La date d'insémination est obligatoire.")
    straw_serial = str(payload.get("straw_serial") or "").strip()
    if require_straw_serial and not straw_serial:
        raise ValueError("Le numéro de série de la paillette est obligatoire.")
    straw_type = normalize_straw_type(
        payload.get("straw_type"),
        allowed=allowed_straw_types,
        default=default_straw_type,
    )
    sire = opt_str(payload.get("sire")) or (straw_serial or None)
    inseminator = opt_str(payload.get("inseminator"))
    details = opt_str(payload.get("details"))
    raw_fertile = payload.get("is_fertile")
    if isinstance(raw_fertile, str):
        is_fertile = raw_fertile.strip().lower() in {"1", "true", "yes", "oui"}
    else:
        is_fertile = bool(raw_fertile)
    return {
        "event_date": parsed_date.isoformat(),
        "straw_serial": straw_serial or None,
        "straw_type": straw_type,
        "sire": sire,
        "inseminator": inseminator,
        "details": details,
        "is_fertile": is_fertile,
    }


def summarize_insemination_attempts(
    records: Iterable[dict] | None,
    *,
    gestation_confirmed: bool = False,
    threshold: int = 4,
) -> dict[str, Any]:
    """Count consecutive unsuccessful attempts and evaluate repeat-attempt alert threshold."""
    rows = sorted(
        [dict(r) for r in (records or []) if isinstance(r, dict)],
        key=lambda r: (str(r.get("event_date") or ""), int(r.get("id") or 0)),
    )
    limit = max(1, int(threshold or 4))
    cycle_attempts = 0
    last_fertile = False
    for row in rows:
        cycle_attempts += 1
        if bool(row.get("is_fertile")):
            cycle_attempts = 0
            last_fertile = True
        else:
            last_fertile = False

    is_pregnant = bool(gestation_confirmed or (rows and last_fertile))
    unsuccessful = 0 if is_pregnant else cycle_attempts
    return {
        "total_count": len(rows),
        "attempt_count": len(rows) if is_pregnant and cycle_attempts == 0 else cycle_attempts,
        "unsuccessful_count": unsuccessful,
        "threshold": limit,
        "pregnant": is_pregnant,
        "alert_triggered": (not is_pregnant) and (unsuccessful >= limit),
    }
