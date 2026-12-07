"""Disease-diagnosis actions backed by the offline health engine.

The engine lives in ``server/asstant/dataset/health_system/health_engine`` (vet
knowledge base + trained per-species TF-IDF/SGD pipelines, see ``plan.md``).
Handlers degrade gracefully when the engine (or its model files) are missing:
they answer with a localized "engine unavailable" template instead of raising.

Two actions:

* :func:`diagnose_disease` — free-text symptoms → top-3 KB-grounded diseases
  (urgency ladder + vet disclaimer), with per-cow withdrawal context when a
  cow id is in the entities.
* :func:`confirm_diagnosis` — a confirmation message → KB full-text match →
  ``learn_from_case`` (incremental, KB-safe) + a farm ``disease`` health event
  when a cow is identified.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from ._common import _detect_lang, _find_cow_row, _render

_ROOT_DIR = Path(__file__).resolve().parent.parent.parent  # server/
_HEALTH_SYSTEM_DIR = _ROOT_DIR / "asstant" / "dataset" / "health_system"

_ENGINE = None
_ENGINE_FAILED = False


def _engine() -> Any | None:
    """Lazily import the health engine package (cached). None when unavailable."""
    global _ENGINE, _ENGINE_FAILED
    if _ENGINE is not None:
        return _ENGINE
    if _ENGINE_FAILED:
        return None
    if _HEALTH_SYSTEM_DIR.is_dir() and str(_HEALTH_SYSTEM_DIR) not in sys.path:
        sys.path.insert(0, str(_HEALTH_SYSTEM_DIR))
    try:
        import health_engine  # noqa: WPS433 — package name, see health_system/tests
    except Exception:
        _ENGINE_FAILED = True
        return None
    _ENGINE = health_engine
    return _ENGINE


# ------------------------------------------------------------------ helpers

_SPECIES_KEYWORDS: dict[str, list[str]] = {
    "sheep": [
        "mouton", "moutons", "brebis", "agneau", "agneaux", "chèvre", "chèvres",
        "caprin", "caprine", "ovins", "ovicole",
        "خروف", "خرفان", "كبش", "نعجة", "شاة", "شياه", "ماعز", "ماعزي", "حمل",
        "خرافي", "الخراف", "غنم",
    ],
    "chicken": [
        "poulet", "poulets", "poule", "poules", "volaille", "canard", "canards",
        "dinde", "dindon", "batterie",
        "دجاج", "مرز", "طير", "طائر", "ديك", "عصفور",
    ],
}

_SPECIES_LABELS: dict[str, dict[str, str]] = {
    "cow": {"fr": "vache", "ar": "بقرة", "en": "cow"},
    "sheep": {"fr": "mouton/chèvre", "ar": "خروف/ماعز", "en": "sheep/goat"},
    "chicken": {"fr": "volaille", "ar": "دجاجة", "en": "chicken"},
}

_URGENCY_LABELS: dict[str, dict[str, str]] = {
    "low": {"fr": "faible", "ar": "منخفضة"},
    "medium": {"fr": "moyenne", "ar": "متوسطة"},
    "high": {"fr": "élevée", "ar": "مرتفعة"},
    "critical_notifiable": {
        "fr": "critique — à déclaration obligatoire",
        "ar": "حرجة — يجب التبليغ",
    },
}

_DISCLAIMERS: dict[str, str] = {
    "fr": "Diagnostic indicatif — ne remplace pas l'avis d'un vétérinaire.",
    "ar": "تشخيص استرشادي — لا يغني عن استشارة طبيب بيطري.",
    "en": "Indicative diagnosis — does not replace a veterinarian's advice.",
}

#: Localized disease-name tokens → English KB tokens. The vet KB (and the
#: trained pipelines) are English, so confirmation messages in FR/AR are
#: enriched with the matching KB vocabulary before search/diagnosis.
_DISEASE_TOKEN_ALIASES: dict[str, str] = {
    # French
    "mammite": "mastitis",
    "mammites": "mastitis",
    "fièvre aphteuse": "foot and mouth disease",
    "fièvre aptheuse": "foot and mouth disease",
    "fièvre de lait": "milk fever hypocalcemia",
    "charbon": "anthrax",
    "clavel": "sheep pox",
    "coccidiose": "coccidiosis",
    "coccidienne": "coccidiosis",
    "diarrhée": "diarrhea",
    "diarrhee": "diarrhea",
    "boiterie": "lameness",
    "fièvre": "fever",
    "fevre": "fever",
    "toux": "cough",
    "abcès": "abscess",
    "metrite": "metritis",
    "leucose": "leukosis",
    # Arabic
    "التهاب الضرع": "mastitis",
    "الحمى القلاعية": "foot and mouth disease",
    "الجلد العقدي": "lumpy skin disease",
    "الجدري": "sheep pox",
    "الكوكسيديا": "coccidiosis",
    "الأسهال": "diarrhea",
    "الحمّى": "fever",
    "الحمى": "fever",
    "العرج": "lameness",
    "السل": "tuberculosis",
}


def _kb_query(message: str) -> str:
    """Append English KB vocabulary to a localized symptom/disease message."""
    low = message.lower()
    extra = [eng for tok, eng in _DISEASE_TOKEN_ALIASES.items() if tok in low and eng not in low]
    return f"{message} {' '.join(extra)}".strip()


def _detect_species(message: str) -> str:
    low = message.lower()
    for species in ("sheep", "chicken"):
        if any(k in low for k in _SPECIES_KEYWORDS[species]):
            return species
    return "cow"


def _species_label(species: str, lang: str) -> str:
    return _SPECIES_LABELS.get(species, _SPECIES_LABELS["cow"]).get(lang, species)


def _urgency_label(level: str, lang: str) -> str:
    return _URGENCY_LABELS.get(level, _URGENCY_LABELS["medium"]).get(lang, level)


def _snippet(text: str | None, limit: int = 160) -> str:
    t = " ".join(str(text or "").split())
    return t[:limit].rstrip() + ("…" if len(t) > limit else "")


def _engine_paths(context: dict[str, Any]) -> dict[str, Any]:
    """Optional overrides (tests, dev): custom engine DB / model locations."""
    out: dict[str, Any] = {}
    if context.get("health_db_path"):
        out["db_path"] = context["health_db_path"]
    if context.get("health_models_dir"):
        out["models_dir"] = context["health_models_dir"]
    return out


def _resolve_today(context: dict[str, Any]):
    from ._common import _resolve_today as _rt
    return _rt(context)


# ------------------------------------------------------------------ actions

def diagnose_disease(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Top-3 probable diseases for the described symptoms (health engine)."""
    db = context.get("db")
    lang = _detect_lang(context)
    message = str(context.get("message") or "").strip()
    eng = _engine()
    if eng is None:
        return _render(intent_meta, "engine_unavailable", lang, {}), {
            "action": "disease_diagnosis",
            "state": "engine_unavailable",
        }

    species = _detect_species(message)
    try:
        results = eng.diagnose(species, notes=_kb_query(message), top_k=3, **_engine_paths(context))
    except ValueError:
        results = []
    if not results:
        return _render(intent_meta, "no_match", lang, {"species": _species_label(species, lang)}), {
            "action": "disease_diagnosis",
            "state": "no_match",
            "species": species,
        }

    # Per-cow context: active milk-withdrawal (do not treat / do not milk)
    cow_note = ""
    cow_number: str | None = str(entities.get("cow_id") or "") or None
    if db is not None and entities.get("cow_id"):
        cow = _find_cow_row(db, entities["cow_id"])
        if cow is not None:
            cow_number = str(cow["number"])
            try:
                wd = [
                    e for e in db.active_withdrawals(_resolve_today(context))
                    if e.get("animal_type") == "cow" and int(e.get("animal_id") or 0) == int(cow["id"])
                ]
                if wd:
                    until = str(wd[0].get("withdrawal_until") or "—")
                    cow_note = {
                        "fr": f"⏳ Vache {cow_number} : délai d'attente lait actif jusqu'au {until} — ne pas traite ce lait pour la vente.",
                        "ar": f"⏳ البقرة {cow_number} : فترة انتظار حليب سارية حتى {until} — لا تُلقي هذا الحليب للبيع.",
                    }.get(lang, "")
            except Exception:
                cow_note = ""

    lines = "\n".join(
        f"{i}. {r.disease_name} — {round(r.confidence * 100)} % — urgence : {_urgency_label(r.urgency_level, lang)}"
        for i, r in enumerate(results, 1)
    )
    values = {
        "count": len(results),
        "species": _species_label(species, lang),
        "lines": lines,
        "top1": results[0].disease_name,
        "treat1": _snippet(results[0].treatment_methods),
        "cow_note": f"\n{cow_note}" if cow_note else "",
        "disclaimer": _DISCLAIMERS.get(lang, _DISCLAIMERS["en"]),
    }
    data: dict[str, Any] = {
        "action": "disease_diagnosis",
        "state": "results",
        "species": species,
        "cow_id": cow_number,
        "results": [
            {
                "disease_id": r.disease_id,
                "disease_name": r.disease_name,
                "confidence": r.confidence,
                "urgency_level": r.urgency_level,
                "treatment_methods": r.treatment_methods,
            }
            for r in results
        ],
        "disclaimer": values["disclaimer"],
        "notifiable": any(r.urgency_level == "critical_notifiable" for r in results),
    }
    return _render(intent_meta, "results", lang, values), data


def confirm_diagnosis(
    entities: dict[str, Any],
    intent_meta: dict[str, Any],
    context: dict[str, Any],
) -> tuple[str, dict[str, Any]]:
    """Log a confirmed diagnosis: incremental learning + optional farm event."""
    db = context.get("db")
    lang = _detect_lang(context)
    message = str(context.get("message") or "").strip()
    eng = _engine()
    if eng is None:
        return _render(intent_meta, "engine_unavailable", lang, {}), {
            "action": "confirm_diagnosis",
            "state": "engine_unavailable",
        }

    species = _detect_species(message)
    try:
        matches = eng.search_kb(_kb_query(message), species=species, limit=3, db_path=_engine_paths(context).get("db_path"))
    except Exception:
        matches = []
    target = matches[0] if matches else None
    if target is None:
        return _render(intent_meta, "no_match", lang, {"species": _species_label(species, lang)}), {
            "action": "confirm_diagnosis",
            "state": "no_match",
            "species": species,
        }

    # 1) incremental learning (KB rows are never modified; case is audited)
    case_id: int | None = None
    cow_row = None
    cow_number: str | None = None
    if db is not None and entities.get("cow_id") and species == "cow":
        cow_row = _find_cow_row(db, entities["cow_id"])
        if cow_row is not None:
            cow_number = str(cow_row["number"])
    try:
        case_id = eng.learn_from_case(
            species,
            None,
            target.id,
            notes=message,
            animal_id=cow_number,
            db_path=_engine_paths(context).get("db_path"),
            models_dir=_engine_paths(context).get("models_dir"),
        )
    except ValueError:
        case_id = None

    # 2) farm health event ("disease") so the existing withdrawal / SCC /
    #    heartbeat pipelines see the confirmed case
    event_id: int | None = None
    if db is not None and cow_row is not None:
        try:
            event_id = db.add_health_event(
                "cow",
                int(cow_row["id"]),
                "disease",
                _resolve_today(context),
                details=f"{target.name} — confirmé via l'assistant",
                user="assistant",
            )
        except Exception:
            event_id = None

    notifiable = target.urgency_level == "critical_notifiable"
    notif = {
        "fr": " ⚠️ Maladie à déclaration obligatoire : notifiez les services vétérinaires et isolez l'animal.",
        "ar": " ⚠️ مرض قابل للتبليغ: بلّغ المصالح البيطرية وعزل الحيوان.",
    }.get(lang, "")
    values = {
        "disease": target.name,
        "cow_note": f" (vache {cow_number})" if cow_number and lang != "ar" else (f" (البقرة {cow_number})" if cow_number and lang == "ar" else ""),
        "case": "—" if case_id is None else str(case_id),
        "notif": notif if notifiable else "",
    }
    return _render(intent_meta, "confirmed", lang, values), {
        "action": "confirm_diagnosis",
        "state": "confirmed",
        "disease_id": target.id,
        "disease_name": target.name,
        "species": species,
        "case_id": case_id,
        "event_id": event_id,
        "cow_id": cow_number,
        "urgency_level": target.urgency_level,
        "notifiable": notifiable,
    }
