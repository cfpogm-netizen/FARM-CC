"""Localized event, animal and phase labels."""
from __future__ import annotations

from typing import Any, Callable

from ._common import _loc

_EVENT_TYPE_LABELS: dict[str, tuple[str, str, str]] = {
    "disease": ("Disease", "Maladie", "مرض"),
    "mastitis": ("Mastitis", "Mammite", "التهاب ضرع"),
    "treatment": ("Treatment", "Traitement", "علاج"),
    "vet_visit": ("Vet visit", "Visite vétérinaire", "زيارة بيطرية"),
    "fever": ("Fever", "Fièvre", "حمى"),
    "somatic_cell_count": ("SCC test", "Test cellules (CCS)", "فحص الخلايا الجسدية"),
    "vaccination": ("Vaccination", "Vaccination", "تطعيم"),
    "vaccine": ("Vaccine", "Vaccin", "لقاح"),
    "calving": ("Calving", "Vêlage", "ولادة"),
    "ia": ("Insemination", "Insémination (IA)", "تلقيح اصطناعي"),
    "insemination": ("Insemination", "Insémination (IA)", "تلقيح اصطناعي"),
    "dg": ("Pregnancy check", "Diagnostic gestation (DG)", "تشخيص الحمل"),
    "heat": ("Heat observed", "Chaleur observée", "ملاحظة شبق"),
    "dry": ("Dry-off", "Tarissement", "تجفيف"),
    "dry_off": ("Dry-off", "Tarissement", "تجفيف"),
    "weaning": ("Weaning", "Sevrage", "فطام"),
    "weight": ("Weighing", "Pesée", "وزن"),
    "milk_withdrawal": ("Milk withdrawal", "Délai d'attente lait", "فترة انتظار الحليب"),
    "other": ("Event", "Événement", "حدث"),
}


def localize_event_type(raw_type: Any, lang: str) -> str:
    key = str(raw_type or "other").strip().lower()
    if key in _EVENT_TYPE_LABELS:
        en, fr, ar = _EVENT_TYPE_LABELS[key]
        return _loc(lang, ar, fr, en)
    return str(raw_type or "—")


def localize_animal_kind(raw_kind: Any, lang: str) -> str:
    key = str(raw_kind or "cow").strip().lower()
    if key == "heifer":
        return _loc(lang, "العجلة", "Génisse", "Heifer")
    if key == "calf":
        return _loc(lang, "العجل", "Veau", "Calf")
    return _loc(lang, "البقرة", "Vache", "Cow")


def localize_phase(phase: str, lang: str) -> str:
    mapping = {
        "pregnant": ("حامل", "Gestante", "Pregnant"),
        "dry": ("جافة", "Tarie", "Dry"),
        "inseminated": ("ملقحة", "Inséminée", "Inseminated"),
        "heat": ("في الشبق", "En chaleur", "In heat"),
        "open": ("مفتوحة / حلوب", "Ouverte / En lait", "Open / Lactating"),
    }
    ar, fr, en = mapping.get(phase, (phase, phase, phase))
    return _loc(lang, ar, fr, en)


def _animal_tag_map(db: Any) -> dict[tuple[str, int], str]:
    tags: dict[tuple[str, int], str] = {}
    if db is None:
        return tags
    for tbl, kind in (("cows", "cow"), ("heifers", "heifer"), ("calves", "calf")):
        try:
            for r in db.rows(tbl):
                rid = int(r["id"])
                tags[(kind, rid)] = str(r.get("number") or f"#{rid}")
        except Exception:
            continue
    return tags
