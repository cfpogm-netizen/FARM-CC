"""Soil analyses laboratory service: storage, sensor ingestion, diagnostics, before/after comparison, and AI Office reports."""
from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

CHEMICAL_METRICS: tuple[dict[str, Any], ...] = (
    {
        "key": "nitrogen_ppm",
        "short": "N",
        "group": "chemical",
        "unit": "ppm",
        "label_fr": "Azote (N)",
        "label_ar": "النيتروجين (N)",
        "label_en": "Nitrogen (N)",
        "opt_min": 30.0,
        "opt_max": 80.0,
        "crit_min": 18.0,
        "crit_max": 140.0,
        "min_valid": 0.0,
        "max_valid": 1000.0,
        "color": "#16a34a",
    },
    {
        "key": "phosphorus_ppm",
        "short": "P",
        "group": "chemical",
        "unit": "ppm",
        "label_fr": "Phosphore (P)",
        "label_ar": "الفوسفور (P)",
        "label_en": "Phosphorus (P)",
        "opt_min": 20.0,
        "opt_max": 55.0,
        "crit_min": 10.0,
        "crit_max": 120.0,
        "min_valid": 0.0,
        "max_valid": 1000.0,
        "color": "#ea580c",
    },
    {
        "key": "potassium_ppm",
        "short": "K",
        "group": "chemical",
        "unit": "ppm",
        "label_fr": "Potassium (K)",
        "label_ar": "البوتاسيوم (K)",
        "label_en": "Potassium (K)",
        "opt_min": 120.0,
        "opt_max": 260.0,
        "crit_min": 75.0,
        "crit_max": 450.0,
        "min_valid": 0.0,
        "max_valid": 2500.0,
        "color": "#9333ea",
    },
    {
        "key": "ph",
        "short": "pH",
        "group": "chemical",
        "unit": "pH",
        "label_fr": "pH (Acidité / Alcalinité)",
        "label_ar": "درجة الحموضة (pH)",
        "label_en": "pH (Hydrogen Ion Activity)",
        "opt_min": 6.2,
        "opt_max": 7.5,
        "crit_min": 5.3,
        "crit_max": 8.3,
        "min_valid": 0.0,
        "max_valid": 14.0,
        "color": "#0d9488",
    },
    {
        "key": "ec_ds_m",
        "short": "EC",
        "group": "chemical",
        "unit": "dS/m",
        "label_fr": "Conductivité électrique (EC / Sels)",
        "label_ar": "الموصلية الكهربائية (EC / الأملاح)",
        "label_en": "EC (Electrical Conductivity / Salts)",
        "opt_min": 0.4,
        "opt_max": 1.8,
        "crit_min": 0.1,
        "crit_max": 3.0,
        "min_valid": 0.0,
        "max_valid": 30.0,
        "color": "#d97706",
    },
)

PHYSICAL_METRICS: tuple[dict[str, Any], ...] = (
    {
        "key": "vwc_pct",
        "short": "VWC",
        "group": "physical",
        "unit": "%",
        "label_fr": "Humidité volumique (VWC %)",
        "label_ar": "الرطوبة الحجمية (VWC %)",
        "label_en": "Volumetric Water Content (VWC %)",
        "opt_min": 22.0,
        "opt_max": 38.0,
        "crit_min": 13.0,
        "crit_max": 48.0,
        "min_valid": 0.0,
        "max_valid": 100.0,
        "color": "#2563eb",
    },
    {
        "key": "matric_potential_kpa",
        "short": "Tension",
        "group": "physical",
        "unit": "kPa",
        "label_fr": "Tension hydrique / Potentiel matriciel",
        "label_ar": "شد رطوبة التربة / الجهد المصفوفي",
        "label_en": "Soil Water Tension / Matric Potential",
        "opt_min": -35.0,
        "opt_max": -10.0,
        "crit_min": -70.0,
        "crit_max": -3.0,
        "min_valid": -2000.0,
        "max_valid": 500.0,
        "color": "#0284c7",
    },
    {
        "key": "soil_temp_c",
        "short": "Temp",
        "group": "physical",
        "unit": "°C",
        "label_fr": "Température du sol",
        "label_ar": "حرارة التربة",
        "label_en": "Soil Temperature",
        "opt_min": 15.0,
        "opt_max": 26.0,
        "crit_min": 8.0,
        "crit_max": 34.0,
        "min_valid": -30.0,
        "max_valid": 75.0,
        "color": "#dc2626",
    },
)

ALL_SOIL_METRICS: tuple[dict[str, Any], ...] = CHEMICAL_METRICS + PHYSICAL_METRICS
METRIC_BY_KEY: dict[str, dict[str, Any]] = {m["key"]: m for m in ALL_SOIL_METRICS}

SOIL_EVENT_TAGS: tuple[str, ...] = (
    "routine",
    "baseline",
    "before",
    "after",
    "irrigation",
    "fertilization",
    "amendment",
    "compost",
)

SOIL_SOURCES: tuple[str, ...] = ("manual", "lab", "sensor_api", "import")


def _loc(lang: str, ar: str, fr: str, en: str) -> str:
    if lang == "ar":
        return ar
    if lang == "en":
        return en
    return fr


def _metric_label(spec: dict[str, Any], lang: str) -> str:
    if lang == "ar":
        return spec["label_ar"]
    if lang == "en":
        return spec["label_en"]
    return spec["label_fr"]


def _to_float_or_none(val: Any, min_v: float | None = None, max_v: float | None = None, name: str = "") -> float | None:
    if val in (None, "", "null", "None", "—", "-"):
        return None
    try:
        num = float(str(val).strip().replace(",", "."))
    except (TypeError, ValueError):
        raise ValueError(f"Valeur numérique invalide pour {name or 'champ'}.") from None
    if min_v is not None and num < min_v:
        raise ValueError(f"{name or 'Valeur'} doit être >= {min_v}.")
    if max_v is not None and num > max_v:
        raise ValueError(f"{name or 'Valeur'} doit être <= {max_v}.")
    return round(num, 3)


def _normalize_reading_at(raw: Any) -> str:
    s = str(raw or "").strip()
    if not s:
        return datetime.now().strftime("%Y-%m-%dT%H:%M")
    s_norm = s.replace(" ", "T")
    # Accept YYYY-MM-DD or YYYY-MM-DDTHH:MM(:SS)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s_norm):
        return f"{s_norm}T08:00"
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2})?", s_norm):
        return s_norm[:16]
    try:
        dt = datetime.fromisoformat(s_norm.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        raise ValueError("Date/heure d'analyse invalide (format attendu : AAAA-MM-JJ ou AAAA-MM-JJTHH:MM).") from None


def _normalize_event_tag(raw: Any) -> str:
    tag = str(raw or "routine").strip().lower()
    aliases = {
        "avant": "before",
        "قبل": "before",
        "apres": "after",
        "après": "after",
        "بعد": "after",
        "reference": "baseline",
        "référence": "baseline",
        "مرجع": "baseline",
        "arrosage": "irrigation",
        "ري": "irrigation",
        "engrais": "fertilization",
        "تسميد": "fertilization",
        "amendement": "amendment",
        "اصلاح": "amendment",
        "compost": "compost",
        "سماد عضوي": "compost",
        "routine": "routine",
        "روتين": "routine",
    }
    tag = aliases.get(tag, tag)
    return tag if tag in SOIL_EVENT_TAGS else "routine"


def _row_to_dict(row: Any) -> dict[str, Any]:
    d = dict(row)
    ec = d.get("ec_ds_m")
    d["tds_ppm_est"] = round(float(ec) * 640.0, 0) if ec is not None else None
    return d


def list_soil_analyses(
    db: Any,
    zone_code: str = "",
    date_from: str = "",
    date_to: str = "",
    event_tag: str = "",
    limit: int = 500,
) -> list[dict[str, Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    zc = str(zone_code or "").strip()
    if zc and zc.lower() != "all":
        clauses.append("LOWER(zone_code)=LOWER(?)")
        params.append(zc)
    df = str(date_from or "").strip()
    if df:
        clauses.append("substr(reading_at, 1, 10) >= ?")
        params.append(df[:10])
    dt = str(date_to or "").strip()
    if dt:
        clauses.append("substr(reading_at, 1, 10) <= ?")
        params.append(dt[:10])
    et = str(event_tag or "").strip().lower()
    if et and et != "all":
        clauses.append("LOWER(event_tag)=?")
        params.append(_normalize_event_tag(et))

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    lim = max(1, min(2000, int(limit or 500)))
    rows = db.con.execute(
        f"SELECT * FROM soil_analyses {where} ORDER BY reading_at DESC, id DESC LIMIT ?",
        (*params, lim),
    ).fetchall()
    return [_row_to_dict(r) for r in rows]


def save_soil_analysis(db: Any, data: dict[str, Any]) -> dict[str, Any]:
    d = dict(data or {})
    zone_code = str(d.get("zone_code") or d.get("zone") or d.get("plot") or d.get("field_name") or "PLOT-1").strip()
    if not zone_code:
        zone_code = "PLOT-1"
    sensor_id = str(d.get("sensor_id") or d.get("sensor") or "").strip()
    field_name = str(d.get("field_name") or "").strip()
    crop_type_code = str(d.get("crop_type_code") or d.get("crop") or "").strip()
    reading_at = _normalize_reading_at(d.get("reading_at") or d.get("timestamp") or d.get("date"))
    event_tag = _normalize_event_tag(d.get("event_tag") or d.get("tag") or d.get("event"))
    intervention_ref = str(d.get("intervention_ref") or d.get("batch_ref") or "").strip()
    source = str(d.get("source") or "manual").strip().lower()
    if source not in SOIL_SOURCES:
        source = "manual"
    notes = str(d.get("notes") or "").strip() or None

    vals: dict[str, float | None] = {}
    for spec in ALL_SOIL_METRICS:
        k = spec["key"]
        vals[k] = _to_float_or_none(d.get(k), spec["min_valid"], spec["max_valid"], k)

    # Allow TDS ppm fallback if EC dS/m is omitted
    if vals["ec_ds_m"] is None and d.get("tds_ppm") not in (None, ""):
        tds = _to_float_or_none(d.get("tds_ppm"), 0.0, 25000.0, "tds_ppm")
        if tds is not None:
            vals["ec_ds_m"] = round(tds / 640.0, 3)

    if not any(vals[m["key"]] is not None for m in ALL_SOIL_METRICS):
        raise ValueError("Saisissez au moins une mesure chimique (N, P, K, pH, EC) ou physique (VWC, tension, température).")

    row_id = d.get("id")
    if row_id not in (None, "", 0, "0"):
        rid = int(row_id)
        existing = db.con.execute("SELECT id FROM soil_analyses WHERE id=?", (rid,)).fetchone()
        if not existing:
            raise ValueError("Relevé de sol introuvable.")
        db.con.execute(
            """
            UPDATE soil_analyses SET
              zone_code=?, sensor_id=?, field_name=?, crop_type_code=?,
              reading_at=?, event_tag=?, intervention_ref=?, source=?,
              nitrogen_ppm=?, phosphorus_ppm=?, potassium_ppm=?, ph=?, ec_ds_m=?,
              vwc_pct=?, matric_potential_kpa=?, soil_temp_c=?, notes=?
            WHERE id=?
            """,
            (
                zone_code, sensor_id, field_name, crop_type_code,
                reading_at, event_tag, intervention_ref, source,
                vals["nitrogen_ppm"], vals["phosphorus_ppm"], vals["potassium_ppm"],
                vals["ph"], vals["ec_ds_m"],
                vals["vwc_pct"], vals["matric_potential_kpa"], vals["soil_temp_c"],
                notes, rid,
            ),
        )
        db.con.commit()
    else:
        cur = db.con.execute(
            """
            INSERT INTO soil_analyses(
              zone_code, sensor_id, field_name, crop_type_code,
              reading_at, event_tag, intervention_ref, source,
              nitrogen_ppm, phosphorus_ppm, potassium_ppm, ph, ec_ds_m,
              vwc_pct, matric_potential_kpa, soil_temp_c, notes
            ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                zone_code, sensor_id, field_name, crop_type_code,
                reading_at, event_tag, intervention_ref, source,
                vals["nitrogen_ppm"], vals["phosphorus_ppm"], vals["potassium_ppm"],
                vals["ph"], vals["ec_ds_m"],
                vals["vwc_pct"], vals["matric_potential_kpa"], vals["soil_temp_c"],
                notes,
            ),
        )
        db.con.commit()
        rid = int(cur.lastrowid)

    saved = db.con.execute("SELECT * FROM soil_analyses WHERE id=?", (rid,)).fetchone()
    return _row_to_dict(saved)


def delete_soil_analysis(db: Any, row_id: int) -> bool:
    rid = int(row_id)
    if not db.con.execute("SELECT 1 FROM soil_analyses WHERE id=?", (rid,)).fetchone():
        raise ValueError("Relevé de sol introuvable.")
    db.con.execute("DELETE FROM soil_analyses WHERE id=?", (rid,))
    db.con.commit()
    return True


_CSV_ALIAS_MAP: dict[str, str] = {
    "zone": "zone_code",
    "zone_code": "zone_code",
    "plot": "zone_code",
    "parcelle": "zone_code",
    "sensor": "sensor_id",
    "sensor_id": "sensor_id",
    "capteur": "sensor_id",
    "field": "field_name",
    "field_name": "field_name",
    "crop": "crop_type_code",
    "crop_type_code": "crop_type_code",
    "date": "reading_at",
    "timestamp": "reading_at",
    "reading_at": "reading_at",
    "datetime": "reading_at",
    "tag": "event_tag",
    "event": "event_tag",
    "event_tag": "event_tag",
    "intervention": "intervention_ref",
    "intervention_ref": "intervention_ref",
    "source": "source",
    "n": "nitrogen_ppm",
    "nitrogen": "nitrogen_ppm",
    "nitrogen_ppm": "nitrogen_ppm",
    "azote": "nitrogen_ppm",
    "p": "phosphorus_ppm",
    "phosphorus": "phosphorus_ppm",
    "phosphorus_ppm": "phosphorus_ppm",
    "phosphore": "phosphorus_ppm",
    "k": "potassium_ppm",
    "potassium": "potassium_ppm",
    "potassium_ppm": "potassium_ppm",
    "ph": "ph",
    "ec": "ec_ds_m",
    "ec_ds_m": "ec_ds_m",
    "salinity": "ec_ds_m",
    "tds": "tds_ppm",
    "tds_ppm": "tds_ppm",
    "vwc": "vwc_pct",
    "vwc_pct": "vwc_pct",
    "moisture": "vwc_pct",
    "humidite": "vwc_pct",
    "tension": "matric_potential_kpa",
    "matric_potential": "matric_potential_kpa",
    "matric_potential_kpa": "matric_potential_kpa",
    "water_tension": "matric_potential_kpa",
    "temp": "soil_temp_c",
    "temperature": "soil_temp_c",
    "soil_temp": "soil_temp_c",
    "soil_temp_c": "soil_temp_c",
    "notes": "notes",
    "note": "notes",
}


def _normalize_ingest_item(raw: dict[str, Any], default_source: str = "sensor_api") -> dict[str, Any]:
    out: dict[str, Any] = {"source": default_source}
    for k, v in raw.items():
        lk = str(k or "").strip().lower().replace(" ", "_")
        mapped = _CSV_ALIAS_MAP.get(lk, k)
        out[mapped] = v
    if not raw.get("source"):
        out["source"] = default_source
    return out


def ingest_soil_readings(db: Any, payload: Any) -> dict[str, Any]:
    """Ingest one or many sensor/lab readings from JSON dicts, list, or CSV text."""
    records: list[dict[str, Any]] = []
    default_source = "sensor_api"

    if isinstance(payload, str):
        txt = payload.strip()
        if not txt:
            raise ValueError("Charge utile capteur vide.")
        if txt.startswith("{") or txt.startswith("["):
            return ingest_soil_readings(db, json.loads(txt))
        payload = {"csv": txt, "source": "import"}

    if isinstance(payload, list):
        records = [dict(r) for r in payload if isinstance(r, dict)]
    elif isinstance(payload, dict):
        if payload.get("source") in SOIL_SOURCES:
            default_source = str(payload["source"])
        csv_text = payload.get("csv") or payload.get("raw_text")
        if isinstance(csv_text, str) and csv_text.strip():
            s = csv_text.strip()
            if s.startswith("{") or s.startswith("["):
                parsed = json.loads(s)
                return ingest_soil_readings(db, parsed)
            default_source = str(payload.get("source") or "import")
            reader = csv.DictReader(io.StringIO(s))
            for row in reader:
                if any(str(v or "").strip() for v in row.values()):
                    records.append(dict(row))
        elif isinstance(payload.get("readings"), list):
            records = [dict(r) for r in payload["readings"] if isinstance(r, dict)]
        else:
            records = [payload]
    else:
        raise ValueError("Format d'importation non pris en charge.")

    if not records:
        raise ValueError("Aucun relevé valide trouvé dans les données fournies.")

    saved_rows: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []
    inserted = 0
    updated = 0

    for idx, rec in enumerate(records, 1):
        try:
            norm = _normalize_ingest_item(rec, default_source=default_source)
            is_update = bool(norm.get("id") not in (None, "", 0, "0"))
            saved = save_soil_analysis(db, norm)
            saved_rows.append(saved)
            if is_update:
                updated += 1
            else:
                inserted += 1
        except Exception as exc:  # noqa: BLE001
            errors.append({"index": idx, "error": str(exc)})

    if not saved_rows and errors:
        raise ValueError(errors[0]["error"])

    return {
        "ok": True,
        "inserted": inserted,
        "updated": updated,
        "imported": len(saved_rows),
        "error_count": len(errors),
        "errors": errors[:20],
        "ids": [r["id"] for r in saved_rows],
        "readings": saved_rows,
    }


def _evaluate_metric(spec: dict[str, Any], raw_val: Any, lang: str = "fr") -> dict[str, Any]:
    key = spec["key"]
    label = _metric_label(spec, lang)
    if raw_val is None:
        return {
            "key": key,
            "short": spec["short"],
            "group": spec["group"],
            "label": label,
            "unit": spec["unit"],
            "value": None,
            "status": "missing",
            "status_label": _loc(lang, "غير مقاس", "Non mesuré", "Not measured"),
            "opt_min": spec["opt_min"],
            "opt_max": spec["opt_max"],
            "advice": "",
        }

    val = float(raw_val)
    # Handle positive suction convention on matric potential gracefully:
    # if a tensiometer reports +22 (cbar/kPa tension), treat -val as canonical matric potential.
    eff_val = -val if (key == "matric_potential_kpa" and val > 0) else val
    opt_lo, opt_hi = float(spec["opt_min"]), float(spec["opt_max"])
    crit_lo, crit_hi = float(spec["crit_min"]), float(spec["crit_max"])

    if opt_lo <= eff_val <= opt_hi:
        status = "optimal"
        status_lbl = _loc(lang, "مثالي", "Optimal", "Optimal")
        advice = _loc(lang, "ضمن النطاق المثالي.", "Dans la plage optimale.", "Within optimal range.")
    elif eff_val < crit_lo:
        status = "critical_low"
        status_lbl = _loc(lang, "نقص حاد", "Déficit critique", "Critical low")
    elif eff_val < opt_lo:
        status = "low"
        status_lbl = _loc(lang, "منخفض", "Faible", "Low")
    elif eff_val > crit_hi:
        status = "critical_high"
        status_lbl = _loc(lang, "ارتفاع حرج", "Excès critique", "Critical high")
    else:
        status = "high"
        status_lbl = _loc(lang, "مرتفع", "Élevé", "High")

    if status != "optimal":
        advice = _metric_advice(key, status, eff_val, lang)

    return {
        "key": key,
        "short": spec["short"],
        "group": spec["group"],
        "label": label,
        "unit": spec["unit"],
        "value": round(val, 3),
        "effective_value": round(eff_val, 3),
        "status": status,
        "status_label": status_lbl,
        "opt_min": opt_lo,
        "opt_max": opt_hi,
        "advice": advice,
    }


def _metric_advice(key: str, status: str, val: float, lang: str) -> str:
    low = status in ("low", "critical_low")
    if key == "nitrogen_ppm":
        return (
            _loc(lang, "نقص النيتروجين: أضف سمادًا نيتروجينيًا متوازنًا أو سمادًا عضويًا لتحفيز النمو الخضري.",
                 "Déficit en azote : apporter une fertilisation azotée fractionnée ou du compost mûr.",
                 "Nitrogen deficit: apply split nitrogen fertilizer or mature compost to boost vegetative growth.")
            if low else
            _loc(lang, "فائض نيتروجين: أوقف التسميد الآزوتي لتجنب النمو المفرط أو غسيل النترات.",
                 "Excès d'azote : suspendre les apports azotés pour éviter le lessivage et la verse.",
                 "Excess nitrogen: pause N applications to prevent nitrate leaching and excessive lush growth.")
        )
    if key == "phosphorus_ppm":
        return (
            _loc(lang, "نقص الفوسفور: ادعم الجذور بسماد فوسفاتي (MAP/DAP أو فوسفات طبيعي) عند الزرع.",
                 "Carence en phosphore : enrichir au semis (MAP/DAP ou phosphate naturel) pour l'enracinement.",
                 "Phosphorus deficit: apply starter phosphate (MAP/DAP or rock phosphate) for root development.")
            if low else
            _loc(lang, "فوسفور مرتفع: خفّض الإضافات الفوسفاتية وراقب امتصاص الزنك والحديد.",
                 "Phosphore élevé : réduire les apports P et surveiller le blocage du zinc/fer.",
                 "High phosphorus: pause P additions and watch for zinc/iron antagonism.")
        )
    if key == "potassium_ppm":
        return (
            _loc(lang, "نقص البوتاسيوم: أضف سلفات البوتاسيوم لتحسين مقاومة الجفاف وجودة الأعلاف.",
                 "Carence en potassium : apporter du sulfate de potasse pour la résistance hydrique et la qualité.",
                 "Potassium deficit: apply potassium sulfate to strengthen drought tolerance and forage quality.")
            if low else
            _loc(lang, "بوتاسيوم مرتفع: تجنّب الإفراط في K لأنه قد يقلل امتصاص المغنيسيوم والكالسيوم.",
                 "Potassium élevé : limiter K pour éviter l'antagonisme avec Mg et Ca.",
                 "High potassium: avoid further K to prevent magnesium/calcium uptake antagonism.")
        )
    if key == "ph":
        return (
            _loc(lang, "تربة حامضية: أضف الجير الزراعي (CaCO3) لرفع pH نحو 6.5–7.2 وتحسين امتصاص العناصر.",
                 "Sol acide : chauler (CaCO3 / dolomie) pour remonter le pH vers 6,5–7,2.",
                 "Acidic soil: apply agricultural lime to raise pH toward 6.5–7.2 and unlock nutrients.")
            if low else
            _loc(lang, "تربة قلوية: أضف كبريت زراعي ومادة عضوية وحسّن توفر الفوسفور والحديد.",
                 "Sol alcalin : incorporer du soufre agricole et de la matière organique ; surveiller Fe/P.",
                 "Alkaline soil: incorporate elemental sulfur and organic matter to improve P and micronutrient uptake.")
        )
    if key == "ec_ds_m":
        return (
            _loc(lang, "ملوحة منخفضة جدًا: قد يدل على فقر في الأملاح المغذية، أضف تغذية متوازنة.",
                 "Conductivité très basse : sol pauvre en ions nutritifs, renforcer la fertilisation équilibrée.",
                 "Very low EC: low soluble nutrient reserve; apply balanced fertilization.")
            if low else
            _loc(lang, "ملوحة مرتفعة (EC): قم بغسيل التربة بماء منخفض الملوحة وحسّن الصرف وأضف الجبس الزراعي إذا لزم.",
                 "Salinité élevée (EC) : programmer un lessivage doux, vérifier le drainage et envisager du gypse.",
                 "High salinity (EC): apply leaching irrigation with low-EC water, check drainage, and consider gypsum.")
        )
    if key == "vwc_pct":
        return (
            _loc(lang, "رطوبة منخفضة (VWC): التربة جافة، يُنصح بجدولة ري عاجلة.",
                 "Humidité volumique basse : stress hydrique probable, déclencher une irrigation.",
                 "Low moisture (VWC): soil is dry; schedule irrigation promptly.")
            if low else
            _loc(lang, "رطوبة زائدة/تشبع: أوقف الري مؤقتًا وتأكد من التهوية والصرف لتفادي اختناق الجذور.",
                 "Excès d'eau / saturation : suspendre l'irrigation et vérifier le drainage racinaire.",
                 "Excess moisture / saturation: pause irrigation and inspect drainage to avoid root hypoxia.")
        )
    if key == "matric_potential_kpa":
        return (
            _loc(lang, "شد مائي مرتفع (جهد منخفض جدًا): الجذور تجد صعوبة في سحب الماء، ابدأ الري.",
                 "Tension hydrique forte : les racines peinent à extraire l'eau, irriguer rapidement.",
                 "High soil water tension (dry): roots face water extraction stress; initiate irrigation.")
            if low else
            _loc(lang, "تربة مشبعة تقريبًا (جهد قريب من الصفر): خفف الري لتحسين أكسجة الجذور.",
                 "Potentiel proche de zéro (sol saturé) : espacer les arrosages pour réoxygéner les racines.",
                 "Near-zero tension (saturated): delay irrigation so root zone aeration recovers.")
        )
    if key == "soil_temp_c":
        return (
            _loc(lang, "تربة باردة: النشاط الميكروبي والإنبات بطيئان، أجّل البذر الحساس للحرارة.",
                 "Sol froid : activité biologique et germination ralenties ; différer les semis exigeants.",
                 "Cold soil: slow microbial and root activity; delay warm-season seeding.")
            if low else
            _loc(lang, "حرارة تربة مرتفعة: استعمل التغطية العضوية (Mulch) والري الليلي لتبريد الجذور.",
                 "Sol chaud : pailler (mulch) et privilégier l'irrigation tôt le matin ou le soir.",
                 "High soil temperature: apply surface mulch and irrigate early morning or evening to cool roots.")
        )
    return ""


def diagnose_soil_reading(row: dict[str, Any] | None, lang: str = "fr") -> dict[str, Any]:
    if not row:
        return {
            "has_data": False,
            "score": None,
            "grade": "no_data",
            "grade_label": _loc(lang, "لا توجد بيانات", "Aucune donnée", "No data"),
            "chemical": [],
            "physical": [],
            "needs": [],
            "good_for": [],
            "bad_for": [],
            "summary": _loc(
                lang,
                "لم يتم تسجيل أي تحليل للتربة بعد. أضف قراءة يدوية أو استورد بيانات المستشعر لبدء التشخيص.",
                "Aucune analyse de sol enregistrée pour le moment. Ajoutez un relevé ou importez des mesures capteur.",
                "No soil reading recorded yet. Add a manual reading or import sensor measurements to diagnose.",
            ),
        }

    chem_evals = [_evaluate_metric(spec, row.get(spec["key"]), lang=lang) for spec in CHEMICAL_METRICS]
    phys_evals = [_evaluate_metric(spec, row.get(spec["key"]), lang=lang) for spec in PHYSICAL_METRICS]
    all_evals = chem_evals + phys_evals
    measured = [e for e in all_evals if e["status"] != "missing"]

    if not measured:
        score = None
        grade = "no_data"
    else:
        pts_map = {
            "optimal": 100.0,
            "low": 68.0,
            "high": 68.0,
            "critical_low": 30.0,
            "critical_high": 30.0,
        }
        score = round(sum(pts_map.get(e["status"], 60.0) for e in measured) / len(measured), 1)
        has_crit = any(e["status"] in ("critical_low", "critical_high") for e in measured)
        if score >= 85 and not has_crit:
            grade = "optimal"
        elif score >= 62:
            grade = "attention"
        else:
            grade = "critical"

    grade_labels = {
        "optimal": _loc(lang, "جيد جدًا / متوازن", "Bon / Équilibré", "Good / Balanced"),
        "attention": _loc(lang, "يحتاج تعديلًا", "À corriger", "Needs attention"),
        "critical": _loc(lang, "حالة حرجة", "Critique", "Critical"),
        "no_data": _loc(lang, "لا توجد بيانات", "Aucune donnée", "No data"),
    }

    needs: list[str] = []
    for e in all_evals:
        if e["status"] not in ("missing", "optimal") and e["advice"]:
            needs.append(f"{e['label']} ({e['status_label']}): {e['advice']}")

    # Crop / farm suitability matrix
    by_k = {e["key"]: e for e in all_evals}
    ec_v = by_k["ec_ds_m"]["effective_value"] if by_k["ec_ds_m"]["value"] is not None else None
    ph_v = by_k["ph"]["effective_value"] if by_k["ph"]["value"] is not None else None
    n_v = by_k["nitrogen_ppm"]["effective_value"] if by_k["nitrogen_ppm"]["value"] is not None else None
    vwc_v = by_k["vwc_pct"]["effective_value"] if by_k["vwc_pct"]["value"] is not None else None
    mp_v = by_k["matric_potential_kpa"]["effective_value"] if by_k["matric_potential_kpa"]["value"] is not None else None

    good_for: list[str] = []
    bad_for: list[str] = []

    if ec_v is not None and ec_v > 2.5:
        good_for.append(_loc(
            lang,
            "الشعير والذرة الرفيعة (السورغو) والأعلاف المتحملة نسبيًا للملوحة",
            "Orge, sorgho et fourrages rustiques tolérant une salinité modérée",
            "Barley, sorghum, and salt-tolerant forage crops",
        ))
        bad_for.append(_loc(
            lang,
            "المحاصيل الحساسة للملوحة (الذرة الشامية، البرسيم الحساس، البقوليات) بسبب EC المرتفع",
            "Cultures sensibles au sel (maïs, légumineuses jeunes, trèfle) en raison d'une EC élevée",
            "Salt-sensitive crops (corn, young legumes, clover) due to elevated EC",
        ))
    else:
        if (ph_v is None or 6.3 <= ph_v <= 7.8):
            good_for.append(_loc(
                lang,
                "الفصة (البرسيم الحجازي)، الذرة العلفية، الشوفان والقمح العلفى",
                "Luzerne, maïs fourrager, avoine, blé et mélanges fourragers équilibrés",
                "Alfalfa, silage corn, oats, wheat, and balanced forage mixes",
            ))

    if ph_v is not None:
        if ph_v < 5.8:
            good_for.append(_loc(
                lang,
                "الشوفان وبعض الأعلاف المتحملة للحموضة (قبل إضافة الجير)",
                "Avoine et graminées tolérantes à l'acidité (avant chaulage)",
                "Oats and acid-tolerant grasses (prior to liming)",
            ))
            bad_for.append(_loc(
                lang,
                "الفصة والبقوليات التي تتطلب pH متعادلًا (6.4 – 7.5)",
                "Luzerne et légumineuses exigeant un pH neutre (6,4 – 7,5)",
                "Alfalfa and legumes requiring near-neutral pH (6.4–7.5)",
            ))
        elif ph_v > 8.1:
            bad_for.append(_loc(
                lang,
                "المحاصيل الحساسة لنقص الحديد والفوسفور في التربة شديدة القلوية",
                "Cultures sensibles aux carences en fer/phosphore en sol très alcalin",
                "Crops sensitive to iron/phosphorus lockup in strongly alkaline soil",
            ))

    if (vwc_v is not None and vwc_v < 15.0) or (mp_v is not None and mp_v < -60.0):
        bad_for.append(_loc(
            lang,
            "البذر السطحي والمحاصيل الشرهة للماء قبل تعديل الرطوبة والري",
            "Semis superficiels et cultures exigeantes en eau avant réhumidification",
            "Shallow seeding and high-water-demand crops before restoring soil moisture",
        ))
    elif (vwc_v is not None and vwc_v > 46.0) or (mp_v is not None and mp_v > -4.0):
        bad_for.append(_loc(
            lang,
            "الفصة والمحاصيل الحساسة لتغدق الجذور ونقص التهوية",
            "Luzerne et cultures sensibles à l'asphyxie racinaire / excès d'eau",
            "Alfalfa and deep-rooted crops sensitive to waterlogging / root hypoxia",
        ))

    if n_v is not None and n_v < 25.0:
        bad_for.append(_loc(
            lang,
            "محاصيل الأعلاف الغنية بالبروتين دون دعم نيتروجيني مسبق",
            "Fourrages à fort rendement vert (maïs, sorgho) sans apport azoté préalable",
            "High-biomass grasses (corn, sorghum) without supplemental nitrogen",
        ))

    if not good_for:
        good_for.append(_loc(
            lang,
            "ملائمة لأغلب المحاصيل العلفية الأساسية مع تطبيق التصحيحات الموصى بها",
            "Adaptée aux cultures fourragères courantes après ajustement des points signalés",
            "Suitable for standard forage crops after addressing flagged parameters",
        ))
    if not bad_for and grade == "optimal":
        bad_for.append(_loc(
            lang,
            "لا توجد قيود زراعية كبرى في هذه القراءة",
            "Aucune contre-indication majeure détectée sur ce relevé",
            "No major agronomic limitations detected on this reading",
        ))

    zone = row.get("zone_code") or "PLOT-1"
    r_at = str(row.get("reading_at") or "")[:16].replace("T", " ")
    if not needs:
        summary = _loc(
            lang,
            f"تربة المنطقة {zone} ({r_at}) متوازنة بدرجة تقييم {score}/100؛ العناصر الكيميائية والفيزيائية في النطاق المثالي.",
            f"Le sol de la zone {zone} ({r_at}) est équilibré (score {score}/100) ; paramètres chimiques et physiques optimaux.",
            f"Soil in zone {zone} ({r_at}) is well balanced (score {score}/100); chemical and physical parameters are within target ranges.",
        )
    else:
        top_issues = "; ".join(e["label"] for e in all_evals if e["status"] not in ("missing", "optimal"))[:240]
        summary = _loc(
            lang,
            f"تقييم تربة {zone} ({r_at}): {score}/100 ({grade_labels[grade]}). النقاط المطلوب معالجتها: {top_issues}.",
            f"Diagnostic sol {zone} ({r_at}) : {score}/100 ({grade_labels[grade]}). Points à ajuster : {top_issues}.",
            f"Soil diagnosis for {zone} ({r_at}): {score}/100 ({grade_labels[grade]}). Parameters to address: {top_issues}.",
        )

    return {
        "has_data": True,
        "score": score,
        "grade": grade,
        "grade_label": grade_labels[grade],
        "chemical": chem_evals,
        "physical": phys_evals,
        "by_key": {e["key"]: e for e in all_evals},
        "needs": needs,
        "good_for": good_for,
        "bad_for": bad_for,
        "summary": summary,
    }


def _select_comparison_pair(
    db: Any,
    before_id: int | None = None,
    after_id: int | None = None,
    zone_code: str = "",
    intervention_ref: str = "",
    before_date: str = "",
    after_date: str = "",
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    if before_id and after_id:
        rb = db.con.execute("SELECT * FROM soil_analyses WHERE id=?", (int(before_id),)).fetchone()
        ra = db.con.execute("SELECT * FROM soil_analyses WHERE id=?", (int(after_id),)).fetchone()
        return (_row_to_dict(rb) if rb else None, _row_to_dict(ra) if ra else None)

    clauses: list[str] = []
    params: list[Any] = []
    zc = str(zone_code or "").strip()
    if zc and zc.lower() != "all":
        clauses.append("LOWER(zone_code)=LOWER(?)")
        params.append(zc)
    iref = str(intervention_ref or "").strip()
    if iref:
        clauses.append("LOWER(intervention_ref)=LOWER(?)")
        params.append(iref)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    if before_date and after_date:
        rb = db.con.execute(
            f"SELECT * FROM soil_analyses {where + (' AND ' if where else 'WHERE ')}substr(reading_at,1,10)<=? "
            "ORDER BY reading_at DESC, id DESC LIMIT 1",
            (*params, before_date[:10]),
        ).fetchone()
        ra = db.con.execute(
            f"SELECT * FROM soil_analyses {where + (' AND ' if where else 'WHERE ')}substr(reading_at,1,10)<=? "
            "ORDER BY reading_at DESC, id DESC LIMIT 1",
            (*params, after_date[:10]),
        ).fetchone()
        return (_row_to_dict(rb) if rb else None, _row_to_dict(ra) if ra else None)

    rows = [
        _row_to_dict(r)
        for r in db.con.execute(
            f"SELECT * FROM soil_analyses {where} ORDER BY reading_at ASC, id ASC",
            tuple(params),
        ).fetchall()
    ]
    if len(rows) < 2:
        return (rows[0] if rows else None, None)

    # Prefer explicit before/baseline vs after pair when tagged
    before_cand = next((r for r in reversed(rows[:-1]) if r["event_tag"] in ("before", "baseline")), None)
    after_cand = next((r for r in reversed(rows) if r["event_tag"] == "after"), None)
    if before_cand and after_cand and before_cand["id"] != after_cand["id"] and before_cand["reading_at"] <= after_cand["reading_at"]:
        return before_cand, after_cand

    return rows[-2], rows[-1]


def _is_closer_to_optimal(spec: dict[str, Any], b_val: float, a_val: float) -> str:
    opt_mid = (float(spec["opt_min"]) + float(spec["opt_max"])) / 2.0
    opt_lo, opt_hi = float(spec["opt_min"]), float(spec["opt_max"])

    def dist(v: float) -> float:
        eff = -v if (spec["key"] == "matric_potential_kpa" and v > 0) else v
        if opt_lo <= eff <= opt_hi:
            return 0.0
        return min(abs(eff - opt_lo), abs(eff - opt_hi))

    db_dist = dist(b_val)
    da_dist = dist(a_val)
    if abs(a_val - b_val) < 1e-6:
        return "stable"
    if da_dist < db_dist - 1e-6:
        return "improved"
    if da_dist > db_dist + 1e-6:
        return "worsened"
    if db_dist == 0.0 and da_dist == 0.0:
        return "stable"
    return "improved" if abs(a_val - opt_mid) < abs(b_val - opt_mid) else "changed"


def compare_soil_readings(
    db: Any,
    before_id: int | None = None,
    after_id: int | None = None,
    zone_code: str = "",
    intervention_ref: str = "",
    before_date: str = "",
    after_date: str = "",
    lang: str = "fr",
) -> dict[str, Any]:
    before_row, after_row = _select_comparison_pair(
        db,
        before_id=before_id,
        after_id=after_id,
        zone_code=zone_code,
        intervention_ref=intervention_ref,
        before_date=before_date,
        after_date=after_date,
    )
    if not before_row or not after_row:
        return {
            "ok": False,
            "before": before_row,
            "after": after_row,
            "deltas": [],
            "improved_count": 0,
            "worsened_count": 0,
            "stable_count": 0,
            "score_before": None,
            "score_after": None,
            "score_delta": None,
            "summary": _loc(
                lang,
                "يجب توفر قراءتين على الأقل لإجراء مقارنة قبل وبعد.",
                "Au moins deux relevés sont nécessaires pour comparer Avant / Après.",
                "At least two soil readings are required for a Before / After comparison.",
            ),
        }

    diag_b = diagnose_soil_reading(before_row, lang=lang)
    diag_a = diagnose_soil_reading(after_row, lang=lang)

    deltas: list[dict[str, Any]] = []
    improved = 0
    worsened = 0
    stable = 0

    for spec in ALL_SOIL_METRICS:
        k = spec["key"]
        bv = before_row.get(k)
        av = after_row.get(k)
        sb = diag_b["by_key"][k]["status"]
        sa = diag_a["by_key"][k]["status"]
        delta = round(float(av) - float(bv), 3) if (bv is not None and av is not None) else None
        pct = round(((float(av) - float(bv)) / abs(float(bv))) * 100.0, 1) if (bv not in (None, 0) and av is not None) else None
        trend = "missing"
        if bv is not None and av is not None:
            trend = _is_closer_to_optimal(spec, float(bv), float(av))
            if trend == "improved":
                improved += 1
            elif trend == "worsened":
                worsened += 1
            else:
                stable += 1

        deltas.append({
            "key": k,
            "short": spec["short"],
            "group": spec["group"],
            "label": _metric_label(spec, lang),
            "unit": spec["unit"],
            "before": bv,
            "after": av,
            "delta": delta,
            "pct_change": pct,
            "status_before": sb,
            "status_after": sa,
            "trend": trend,
        })

    sb_score = diag_b.get("score")
    sa_score = diag_a.get("score")
    score_delta = round(float(sa_score) - float(sb_score), 1) if (sb_score is not None and sa_score is not None) else None
    b_lbl = f"{before_row['zone_code']} ({str(before_row['reading_at'])[:16].replace('T', ' ')})"
    a_lbl = f"{after_row['zone_code']} ({str(after_row['reading_at'])[:16].replace('T', ' ')})"

    if score_delta is not None and score_delta > 0:
        verdict = "improved"
    elif score_delta is not None and score_delta < 0:
        verdict = "worsened"
    elif improved > worsened:
        verdict = "improved"
    elif worsened > improved:
        verdict = "worsened"
    else:
        verdict = "stable"

    delta_txt = f"{score_delta:+.1f}" if score_delta is not None else "—"
    summary = _loc(
        lang,
        f"مقارنة قبل ({b_lbl}) مقابل بعد ({a_lbl}): التقييم {sb_score} -> {sa_score} ({delta_txt})، تحسّن {improved} مؤشرًا وتراجع {worsened}.",
        f"Comparaison Avant ({b_lbl}) vs Après ({a_lbl}) : score {sb_score} -> {sa_score} ({delta_txt}), {improved} amélioration(s), {worsened} dégradation(s).",
        f"Before ({b_lbl}) vs After ({a_lbl}): score {sb_score} -> {sa_score} ({delta_txt}), {improved} improved, {worsened} worsened.",
    )

    return {
        "ok": True,
        "before": before_row,
        "after": after_row,
        "diagnostics_before": diag_b,
        "diagnostics_after": diag_a,
        "deltas": deltas,
        "improved_count": improved,
        "worsened_count": worsened,
        "stable_count": stable,
        "score_before": sb_score,
        "score_after": sa_score,
        "score_delta": score_delta,
        "verdict": verdict,
        "summary": summary,
    }


def soil_overview(
    db: Any,
    zone_code: str = "",
    date_from: str = "",
    date_to: str = "",
    event_tag: str = "",
    lang: str = "fr",
) -> dict[str, Any]:
    zones_rows = db.con.execute(
        "SELECT zone_code, COUNT(*) AS n, MAX(reading_at) AS last_at "
        "FROM soil_analyses GROUP BY zone_code ORDER BY zone_code ASC"
    ).fetchall()
    zones = [{"zone_code": str(r["zone_code"]), "count": int(r["n"]), "last_at": str(r["last_at"] or "")} for r in zones_rows]

    crop_rows = db.con.execute("SELECT code, name_fr, name_ar, name FROM crop_types ORDER BY sort_order ASC, code ASC").fetchall()
    crops = [dict(r) for r in crop_rows]

    readings = list_soil_analyses(
        db,
        zone_code=zone_code,
        date_from=date_from,
        date_to=date_to,
        event_tag=event_tag,
        limit=500,
    )
    latest = readings[0] if readings else None
    diagnostics = diagnose_soil_reading(latest, lang=lang)

    # Trend series sorted chronologically ascending for smooth charts
    chrono = list(reversed(readings))
    trend_series: dict[str, list[dict[str, Any]]] = {m["key"]: [] for m in ALL_SOIL_METRICS}
    for r in chrono:
        for m in ALL_SOIL_METRICS:
            k = m["key"]
            v = r.get(k)
            if v is not None:
                trend_series[k].append({
                    "id": r["id"],
                    "reading_at": r["reading_at"],
                    "zone_code": r["zone_code"],
                    "event_tag": r["event_tag"],
                    "value": float(v),
                })

    default_comp = compare_soil_readings(db, zone_code=zone_code, lang=lang)

    total_count = int(db.con.execute("SELECT COUNT(*) FROM soil_analyses").fetchone()[0] or 0)
    sensor_count = int(db.con.execute(
        "SELECT COUNT(DISTINCT sensor_id) FROM soil_analyses WHERE sensor_id IS NOT NULL AND TRIM(sensor_id) != ''"
    ).fetchone()[0] or 0)

    from . import soil_devices as _sd
    sensors = _sd.list_soil_sensors(db)
    page_elements = _sd.list_soil_page_elements(db, include_hidden=True)
    recent_audit = _sd.list_soil_audit_logs(db, limit=25)

    return {
        "zones": zones,
        "crops": crops,
        "readings": readings,
        "latest": latest,
        "diagnostics": diagnostics,
        "default_compare": default_comp,
        "trend_series": trend_series,
        "sensors": sensors,
        "page_elements": page_elements,
        "recent_audit": recent_audit,
        "summary": {
            "total_readings": total_count,
            "filtered_readings": len(readings),
            "zones_count": len(zones),
            "sensors_count": max(sensor_count, len(sensors)),
            "registered_sensors_count": len(sensors),
            "page_elements_count": len(page_elements),
            "latest_at": latest["reading_at"] if latest else None,
            "latest_zone": latest["zone_code"] if latest else None,
            "score": diagnostics.get("score"),
            "grade": diagnostics.get("grade"),
        },
        "event_tags": list(SOIL_EVENT_TAGS),
        "metrics_spec": {
            "chemical": [dict(m) for m in CHEMICAL_METRICS],
            "physical": [dict(m) for m in PHYSICAL_METRICS],
        },
    }


def generate_soil_lab_report(
    db: Any,
    zone_code: str = "",
    before_id: int | None = None,
    after_id: int | None = None,
    lang: str = "fr",
    save_to_office: bool = True,
    office_root: Path | None = None,
) -> dict[str, Any]:
    ov = soil_overview(db, zone_code=zone_code, lang=lang)
    latest = ov.get("latest")
    diag = ov.get("diagnostics") or {}
    comp = compare_soil_readings(
        db,
        before_id=before_id,
        after_id=after_id,
        zone_code=zone_code,
        lang=lang,
    )

    zone_lbl = zone_code or (latest["zone_code"] if latest else _loc(lang, "كل المناطق", "Toutes zones", "All zones"))
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    title = _loc(
        lang,
        f"تقرير مخبر التربة — {zone_lbl}",
        f"Rapport laboratoire du sol — {zone_lbl}",
        f"Soil Laboratory Report — {zone_lbl}",
    )

    lines = [
        f"# {title}",
        "",
        f"- **Date** : {today_str}",
        f"- **Zone / Parcelle** : `{zone_lbl}`",
        f"- **Score global** : {diag.get('score') if diag.get('score') is not None else '—'}/100 ({diag.get('grade_label') or '—'})",
        "",
        f"## {_loc(lang, '1. التشخيص العام', '1. Synthèse agronomique', '1. Agronomic Summary')}",
        "",
        str(diag.get("summary") or ""),
        "",
        f"## {_loc(lang, '2. العناصر الكيميائية والمغذيات (ما تحتاجه التربة)', '2. Éléments chimiques & nutriments (besoins du sol)', '2. Chemical Elements & Nutrients (What the soil needs)')}",
        "",
        "| Paramètre | Valeur | Cible optimale | Statut | Conseil |",
        "| --- | --- | --- | --- | --- |",
    ]
    for e in diag.get("chemical") or []:
        val_txt = f"{e['value']} {e['unit']}" if e["value"] is not None else "—"
        lines.append(f"| {e['label']} | {val_txt} | {e['opt_min']} – {e['opt_max']} {e['unit']} | {e['status_label']} | {e['advice'] or '—'} |")

    lines.extend([
        "",
        f"## {_loc(lang, '3. العناصر الفيزيائية والبيئية (كيف حال التربة)', '3. Éléments physiques & environnement (état du sol)', '3. Physical & Environmental Elements (How the soil is doing)')}",
        "",
        "| Paramètre | Valeur | Cible optimale | Statut | Conseil |",
        "| --- | --- | --- | --- | --- |",
    ])
    for e in diag.get("physical") or []:
        val_txt = f"{e['value']} {e['unit']}" if e["value"] is not None else "—"
        lines.append(f"| {e['label']} | {val_txt} | {e['opt_min']} – {e['opt_max']} {e['unit']} | {e['status_label']} | {e['advice'] or '—'} |")

    lines.extend([
        "",
        f"## {_loc(lang, '4. ملاءمة التربة والاحتياجات', '4. Aptitude culturale & besoins', '4. Suitability & Soil Needs')}",
        "",
        f"### {_loc(lang, 'مناسبة لـ', 'Adaptée pour', 'Good for')}",
    ])
    for item in diag.get("good_for") or []:
        lines.append(f"- {item}")
    lines.extend(["", f"### {_loc(lang, 'غير مناسبة / محاذير لـ', 'Déconseillée pour / risques', 'Bad for / risks')}"])
    for item in diag.get("bad_for") or []:
        lines.append(f"- {item}")
    lines.extend(["", f"### {_loc(lang, 'التدخلات والاحتياجات الموصى بها', 'Interventions et apports recommandés', 'Recommended interventions & needs')}"])
    if diag.get("needs"):
        for item in diag["needs"]:
            lines.append(f"- {item}")
    else:
        lines.append(f"- {_loc(lang, 'الاستمرار في المراقبة الدورية فقط.', 'Maintenir la surveillance périodique.', 'Maintain routine monitoring.')}")

    if comp.get("ok"):
        lines.extend([
            "",
            f"## {_loc(lang, '5. مقارنة قبل / بعد', '5. Comparaison Avant / Après', '5. Before / After Comparison')}",
            "",
            str(comp.get("summary") or ""),
            "",
            "| Paramètre | Avant | Après | Variation | Tendance |",
            "| --- | --- | --- | --- | --- |",
        ])
        for d_row in comp.get("deltas") or []:
            bv = f"{d_row['before']} {d_row['unit']}" if d_row["before"] is not None else "—"
            av = f"{d_row['after']} {d_row['unit']}" if d_row["after"] is not None else "—"
            dv = f"{d_row['delta']:+.2f} {d_row['unit']}" if d_row["delta"] is not None else "—"
            lines.append(f"| {d_row['label']} | {bv} | {av} | {dv} | {d_row['trend']} |")

    md_text = "\n".join(lines).strip() + "\n"
    slug = re.sub(r"[^a-z0-9_]+", "_", str(zone_code or "all").lower()).strip("_") or "all"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"soil_lab_{slug}_{stamp}.md"

    office_info = None
    if save_to_office:
        from asstant import ai_harness
        office_info = ai_harness.write_office_file(
            filename,
            md_text,
            category="analysis",
            office_root=office_root,
        )

    return {
        "ok": True,
        "title": title,
        "filename": filename,
        "markdown": md_text,
        "diagnostics": diag,
        "comparison": comp,
        "office_file": office_info,
    }
