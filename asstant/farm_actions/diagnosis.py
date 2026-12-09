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

import re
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

_KB_SPECIES_MAP: dict[str, str] = {
    "cow": "cow",
    "cows": "cow",
    "sheep": "sheep",
    "chicken": "chicken",
    "turkey": "chicken",
    "pigeons": "chicken",
    "camels": "cow",
}

# Ordered carefully so more specific species (turkey/pigeons/fish/camels) match
# before broad poultry/ruminant patterns. Shared with health_analysis.py.
_SPECIES_DETECT_RE: tuple[tuple[str, str], ...] = (
    ("turkey", r"\b(?:turkeys?|dindes?|dindons?)\b|ديك\s*رومي|الديك\s*الرومي|داندو"),
    ("pigeons", r"\b(?:pigeons?|doves?|colombes?)\b|حمام|حمامة|حمامه"),
    ("fish", r"\b(?:fish(?:es)?|tilapia|carp|trout|catfish|poissons?|aquaculture|pisciculture)\b|سمك|اسماك|أسماك|سمكة|سمكه|حوت"),
    ("camels", r"\b(?:camels?|dromedary|chameaux?|chamelles?|dromadaires?)\b|جمل|جمال|ناقة|ناقه|ابل|إبل"),
    ("sheep", r"\b(?:sheep|lambs?|ewes?|rams?|ovine?s?|moutons?|brebis|agneaux?|ovins?|ch[eè]vr(?:e|es)?|caprins?)\b|خروف|خرفان|خرافي|الخراف|نعجة|نعجه|شاة|شياه|كبش|ماعز|ماعزي|حمل|غنم|أغنام|اغنام"),
    ("chicken", r"\b(?:chickens?|hens?|roosters?|broilers?|layers?|poultry|poulets?|poules?|coqs?|poussins?|volailles?|canards?)\b|دجاج|دجاجة|دجاجه|دواجن|فراخ|كتاكيت|مرز|ديك|عصفور"),
    ("cows", r"\b(?:cows?|cattle|heifers?|calves?|calf|bovins?|vaches?|g[eé]nisses?|veaux?)\b|بقرة|بقره|بقر|أبقار|ابقار|عجلة|عجله|عجل|عجول"),
)

_SPECIES_LABELS: dict[str, dict[str, str]] = {
    "cow": {"fr": "vache", "ar": "بقرة", "en": "cow"},
    "cows": {"fr": "vache", "ar": "بقرة", "en": "cow"},
    "sheep": {"fr": "mouton/chèvre", "ar": "خروف/ماعز", "en": "sheep/goat"},
    "chicken": {"fr": "volaille", "ar": "دجاجة", "en": "chicken"},
    "turkey": {"fr": "dinde", "ar": "ديك رومي", "en": "turkey"},
    "pigeons": {"fr": "pigeon", "ar": "حمام", "en": "pigeon"},
    "camels": {"fr": "chameau/dromadaire", "ar": "إبل", "en": "camel"},
    "fish": {"fr": "poisson", "ar": "سمك", "en": "fish"},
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


def _normalize_diag_species(code: str) -> str:
    c = str(code or "").strip().lower()
    if c in ("cow", "cows", "heifer", "calf"):
        return "cow"
    return c or "cow"


def _detect_species(
    message: str,
    entities: dict[str, Any] | None = None,
    db: Any = None,
) -> str:
    if entities:
        sp_ent = str(entities.get("species") or "").strip().lower()
        if sp_ent:
            return _normalize_diag_species(sp_ent)
    low = str(message or "").lower()
    for code, pat in _SPECIES_DETECT_RE:
        if re.search(pat, low, re.IGNORECASE):
            return _normalize_diag_species(code)
    if db is not None and low:
        try:
            rows = db.con.execute(
                "SELECT code, name, name_fr, name_ar FROM animal_types WHERE enabled=1"
            ).fetchall()
            for r in rows:
                c = _normalize_diag_species(r["code"])
                tokens = [str(r["code"] or "").lower(), str(r["name"] or "").lower(),
                          str(r["name_fr"] or "").lower(), str(r["name_ar"] or "").lower()]
                if any(tok and len(tok) >= 2 and tok in low for tok in tokens):
                    return c
        except Exception:
            pass
    return "cow"


def _species_label(species: str, lang: str, db: Any = None) -> str:
    lbl = _SPECIES_LABELS.get(species)
    if lbl:
        return lbl.get(lang, lbl.get("en", species))
    if db is not None:
        try:
            row = db.con.execute(
                "SELECT name, name_fr, name_ar FROM animal_types WHERE LOWER(code)=LOWER(?)",
                (species,),
            ).fetchone()
            if row:
                return row["name_ar"] if lang == "ar" else row["name_fr"] if lang == "fr" else row["name"]
        except Exception:
            pass
    return species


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


def _find_species_animal_row(db: Any, species: str, ref: Any) -> Any:
    raw = str(ref or "").strip()
    if not raw or db is None:
        return None
    try:
        return db.con.execute(
            "SELECT * FROM species_animals WHERE LOWER(animal_type_code)=LOWER(?) "
            "AND (LOWER(tag_or_batch)=LOWER(?) OR LOWER(COALESCE(name,''))=LOWER(?) OR CAST(id AS TEXT)=?) "
            "LIMIT 1",
            (species, raw, raw, raw),
        ).fetchone()
    except Exception:
        return None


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

    species = _detect_species(message, entities, db=db)
    kb_species = _KB_SPECIES_MAP.get(species)
    if kb_species:
        try:
            results = eng.diagnose(kb_species, notes=_kb_query(message), top_k=3, **_engine_paths(context))
        except ValueError:
            results = []
    else:
        results = []

    if not results:
        return _render(intent_meta, "no_match", lang, {"species": _species_label(species, lang, db=db)}), {
            "action": "disease_diagnosis",
            "state": "no_match",
            "species": species,
        }

    # Per-animal context: active milk/meat withdrawal
    cow_note = ""
    animal_ref = entities.get("cow_id") or entities.get("animal_id") or entities.get("tag")
    cow_number: str | None = str(animal_ref or "") or None
    today_d = _resolve_today(context)
    if db is not None and species == "cow" and animal_ref:
        cow = _find_cow_row(db, animal_ref)
        if cow is not None:
            cow_number = str(cow["number"])
            try:
                wd = [
                    e for e in db.active_withdrawals(today_d)
                    if e.get("animal_type") == "cow" and int(e.get("animal_id") or 0) == int(cow["id"])
                ]
                if wd:
                    until = str(wd[0].get("withdrawal_until") or "—")
                    cow_note = {
                        "fr": f"⏳ Vache {cow_number} : délai d'attente lait actif jusqu'au {until} — ne pas traite ce lait pour la vente.",
                        "ar": f"⏳ البقرة {cow_number} : فترة انتظار حليب سارية حتى {until} — لا تُلقي هذا الحليب للبيع.",
                    }.get(lang, f"⏳ Cow {cow_number}: active milk withdrawal until {until}.")
            except Exception:
                cow_note = ""
    elif db is not None and species != "cow":
        sa = _find_species_animal_row(db, species, animal_ref) if animal_ref else None
        if sa is not None:
            cow_number = str(sa["tag_or_batch"] or sa["name"] or sa["id"])
        try:
            sql = (
                "SELECT withdrawal_until FROM species_health_logs "
                "WHERE LOWER(animal_type_code)=LOWER(?) "
                "AND withdrawal_until IS NOT NULL AND withdrawal_until != '' AND withdrawal_until >= ?"
            )
            params: list[Any] = [species, today_d.isoformat()]
            if sa is not None:
                sql += " AND animal_ref_id=?"
                params.append(int(sa["id"]))
            sql += " ORDER BY withdrawal_until DESC LIMIT 1"
            row_wd = db.con.execute(sql, tuple(params)).fetchone()
            if row_wd:
                until = str(row_wd["withdrawal_until"])
                sp_lbl = _species_label(species, lang, db=db)
                ref_lbl = f" {cow_number}" if cow_number else ""
                cow_note = {
                    "fr": f"⏳ {sp_lbl}{ref_lbl} : délai d'attente actif jusqu'au {until}.",
                    "ar": f"⏳ {sp_lbl}{ref_lbl} : فترة انتظار سارية حتى {until}.",
                }.get(lang, f"⏳ {sp_lbl}{ref_lbl}: active withdrawal until {until}.")
        except Exception:
            cow_note = ""

    lines = "\n".join(
        f"{i}. {r.disease_name} — {round(r.confidence * 100)} % — urgence : {_urgency_label(r.urgency_level, lang)}"
        for i, r in enumerate(results, 1)
    )
    values = {
        "count": len(results),
        "species": _species_label(species, lang, db=db),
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
    """Log a confirmed diagnosis: incremental learning + farm health event / species_health_logs."""
    db = context.get("db")
    lang = _detect_lang(context)
    message = str(context.get("message") or "").strip()
    eng = _engine()
    if eng is None:
        return _render(intent_meta, "engine_unavailable", lang, {}), {
            "action": "confirm_diagnosis",
            "state": "engine_unavailable",
        }

    species = _detect_species(message, entities, db=db)
    kb_species = _KB_SPECIES_MAP.get(species)
    matches = []
    if kb_species:
        try:
            matches = eng.search_kb(_kb_query(message), species=kb_species, limit=3, db_path=_engine_paths(context).get("db_path"))
        except Exception:
            matches = []
    target = matches[0] if matches else None
    if target is None:
        return _render(intent_meta, "no_match", lang, {"species": _species_label(species, lang, db=db)}), {
            "action": "confirm_diagnosis",
            "state": "no_match",
            "species": species,
        }

    # 1) incremental learning (KB rows are never modified; case is audited)
    case_id: int | None = None
    cow_row = None
    species_animal_row = None
    cow_number: str | None = None
    animal_ref = entities.get("cow_id") or entities.get("animal_id") or entities.get("tag")
    if db is not None and animal_ref:
        if species == "cow":
            cow_row = _find_cow_row(db, animal_ref)
            if cow_row is not None:
                cow_number = str(cow_row["number"])
        else:
            species_animal_row = _find_species_animal_row(db, species, animal_ref)
            if species_animal_row is not None:
                cow_number = str(species_animal_row["tag_or_batch"] or species_animal_row["name"] or species_animal_row["id"])
    try:
        case_id = eng.learn_from_case(
            kb_species,
            None,
            target.id,
            notes=message,
            animal_id=cow_number,
            db_path=_engine_paths(context).get("db_path"),
            models_dir=_engine_paths(context).get("models_dir"),
        )
    except ValueError:
        case_id = None

    # 2) farm health event ("disease") or non-cattle species_health_logs row
    event_id: int | None = None
    species_health_log_id: int | None = None
    today_d = _resolve_today(context)
    if db is not None and species == "cow" and cow_row is not None:
        try:
            event_id = db.add_health_event(
                "cow",
                int(cow_row["id"]),
                "disease",
                today_d,
                details=f"{target.name} — confirmé via l'assistant",
                user="assistant",
            )
        except Exception:
            event_id = None
    elif db is not None and species != "cow":
        try:
            ref_id = int(species_animal_row["id"]) if species_animal_row is not None else None
            pen_id = species_animal_row["pen_id"] if species_animal_row is not None else None
            cur = db.con.execute(
                "INSERT INTO species_health_logs("
                "animal_type_code, animal_ref_id, pen_id, event_type, event_date, title, treatment, notes"
                ") VALUES(?,?,?,?,?,?,?,?)",
                (
                    species,
                    ref_id,
                    int(pen_id) if pen_id is not None else None,
                    "disease",
                    today_d.isoformat(),
                    target.name,
                    _snippet(target.treatment_methods, 240) or None,
                    f"{target.name} — confirmé via l'assistant",
                ),
            )
            db.con.commit()
            species_health_log_id = int(cur.lastrowid)
        except Exception:
            species_health_log_id = None

    notifiable = target.urgency_level == "critical_notifiable"
    notif = {
        "fr": " ⚠️ Maladie à déclaration obligatoire : notifiez les services vétérinaires et isolez l'animal.",
        "ar": " ⚠️ مرض قابل للتبليغ: بلّغ المصالح البيطرية وعزل الحيوان.",
    }.get(lang, "")
    values = {
        "disease": target.name,
        "cow_note": f" ({_species_label(species, lang, db=db)} {cow_number})" if cow_number and lang != "ar" else (f" ({_species_label(species, lang, db=db)} {cow_number})" if cow_number and lang == "ar" else ""),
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
        "species_health_log_id": species_health_log_id,
        "cow_id": cow_number,
        "urgency_level": target.urgency_level,
        "notifiable": notifiable,
    }
