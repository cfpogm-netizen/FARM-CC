"""Ingestion: normalize external CSV datasets into KB-grounded training samples.

Milestone M2. Every normalizer returns a list of sample dicts::

    {"species": "cow", "feature_text": "cow 3 103.1 depression painless lumps",
     "disease_id": "cow_pneumonia"}

``disease_id`` is ALWAYS a KB disease id (from ``health_engine/seed/*.json``);
rows whose disease cannot be mapped to the KB are dropped and reported by the
caller (see ``scripts/train_models.py``) so the model never learns labels it
cannot explain with a KB row.

Canonical source paths (repo-root relative, see ``sources.md`` §1):

* ``health_sources/Cattle-disease-prediction-using-Machine-Learning-main/Cattle-disease-prediction-using-Machine-Learning-main/Training.csv``
  → :func:`from_cattle_ml_csv` (2 044 rows, 93 symptom flags + label)
* ``health_sources/archive (2)/animal_disease_dataset.csv``
  → :func:`from_animal_disease_csv` (43 778 rows, ruminant free-text symptoms)
* ``health_sources/archive (4)/cleaned_animal_disease_prediction.csv``
  → :func:`from_cleaned_prediction_csv` (431 rows, structured features)
* ``health_sources/archive (3)/Diagnosa.csv``
  → :func:`from_diagnosa_csv` (1 000 rows, Indonesian treatment records —
    KB enrichment candidates, translation pass still required)
"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

# --------------------------------------------------------------------------
# Label maps: raw dataset values -> canonical KB disease ids
# --------------------------------------------------------------------------

#: Cattle ML project — the 26 raw labels are already snake_case; only the
#: spelling quirks and the "generic" ids need explicit mapping.
CATTLE_ML_LABEL_MAP: dict[str, str] = {
    "bloat": "cow_bloat",
    "foot_and_mouth": "cow_foot_and_mouth_disease",
    "mastitis": "cow_mastitis",
    "traumatic_reticulitis": "cow_traumatic_reticulitis",
    "traumatic_reticulitis": "cow_traumatic_reticulitis",
    "schmallenberg_virus": "cow_schmallenberg_virus",
    "schmallen_berg_virus": "cow_schmallenberg_virus",
}


def _norm_label(raw: str) -> str:
    return " ".join(raw.strip().lower().replace("-", " ").split())


def _norm_id(raw: str) -> str:
    return _norm_label(raw).replace(" ", "_")


def map_cattle_ml_label(raw: str) -> str:
    """Map a Cattle-ML dataset label to a KB disease id (unmapped -> ``cow_<slug>``)."""
    kb_id = CATTLE_ML_LABEL_MAP.get(_norm_id(raw))
    return kb_id or f"cow_{_norm_id(raw)}"


#: Ruminant dataset — disease name -> KB id, split by bovine / ovine class.
ANIMAL_DISEASE_MAP: dict[str, dict[str, str]] = {
    "anthrax": {"bovine": "cow_anthrax", "ovine": "sheep_anthrax"},
    "blackleg": {"bovine": "cow_blackleg", "ovine": "sheep_blackleg"},
    "foot and mouth": {"bovine": "cow_foot_and_mouth_disease", "ovine": "sheep_foot_and_mouth"},
    "lumpy virus": {"bovine": "cow_lumpy_skin_disease", "ovine": "sheep_lumpy_skin_disease"},
    "pneumonia": {"bovine": "cow_pneumonia", "ovine": "sheep_pneumonia"},
}
ANIMAL_CLASS_MAP: dict[str, str] = {
    "cow": "bovine",
    "buffalo": "bovine",
    "sheep": "ovine",
    "goat": "ovine",
}
SPECIES_OF_CLASS: dict[str, str] = {"bovine": "cow", "ovine": "sheep"}


#: Cleaned prediction CSV — normalized disease -> (pipeline species, KB id).
#: ``None`` species means the disease is mapped per-row from Animal_Type.
CLEANED_DISEASE_MAP: dict[str, tuple[str | None, str]] = {
    "mastitis": ("cow", "cow_mastitis"),
    "bovine mastitis": ("cow", "cow_mastitis"),
    "bovine pneumonia": ("cow", "cow_pneumonia"),
    "pneumonia": (None, "pneumonia"),  # resolved per species below
    "pasteurellosis": ("ovine", "sheep_pneumonia"),
    "coccidiosis": (None, "coccidiosis"),  # resolved per species below
    "bovine coccidiosis": ("cow", "cow_coccidiosis"),
    "cryptosporidiosis": ("cow", "cow_cryptosporidiosis"),
    "foot and mouth disease": (None, "fmd"),
    "contagious ecthyma": ("ovine", "sheep_sheep_pox"),
    "goat pox": ("ovine", "sheep_sheep_pox"),
    "footrot": ("ovine", "sheep_foot_rot"),
    "bluetongue": ("ovine", "sheep_bluetongue"),
    "blue tongue": ("ovine", "sheep_bluetongue"),
    "bluetongue virus": ("ovine", "sheep_bluetongue"),
    "blue tongue virus": ("ovine", "sheep_bluetongue"),
    "bluetongue disease": ("ovine", "sheep_bluetongue"),
    "blue tongue disease": ("ovine", "sheep_bluetongue"),
    "caprine pleuropneumonia": ("ovine", "sheep_pneumonia"),
    "caprine respiratory disease": ("ovine", "sheep_pneumonia"),
    "bovine respiratory disease": ("cow", "cow_pneumonia"),
    "bovine respiratory disease complex": ("cow", "cow_pneumonia"),
    "bovine respiratory syncytial virus": ("cow", "cow_pneumonia"),
    "respiratory syncytial virus": ("cow", "cow_pneumonia"),
    "bovine parainfluenza": ("cow", "cow_pneumonia"),
    "bovine influenza": ("cow", "cow_pneumonia"),
}
#: Per-row resolution for species-dependent keys.
_SPECIES_RESOLVED: dict[str, dict[str, str]] = {
    "pneumonia": {"cow": "cow_pneumonia", "ovine": "sheep_pneumonia"},
    "coccidiosis": {"cow": "cow_coccidiosis", "ovine": "sheep_coccidiosis"},
    "fmd": {"cow": "cow_foot_and_mouth_disease", "ovine": "sheep_foot_and_mouth"},
}
#: Animal_Type -> (pipeline species, animal class for species-resolved keys).
CLEANED_SPECIES_MAP: dict[str, tuple[str, str]] = {
    "cow": ("cow", "cow"),
    "sheep": ("sheep", "ovine"),
    "goat": ("sheep", "ovine"),
}


# --------------------------------------------------------------------------
# Normalizers
# --------------------------------------------------------------------------

def _require(path: str | Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"source dataset not found: {p}")
    return p


def from_cattle_ml_csv(path: str | Path) -> list[dict[str, str]]:
    """Training/Testing CSV (94 cols: 93 symptom flags + disease label).

    One sample per data row: active flags → feature_text, last column →
    disease id via :func:`map_cattle_ml_label`.
    """
    p = _require(path)
    out: list[dict[str, str]] = []
    with open(p, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            return out
        for row in reader:
            if len(row) != len(header):
                continue
            label = map_cattle_ml_label(row[-1].strip())
            active = [header[i] for i in range(len(header) - 1) if row[i].strip() in ("1", "1.0")]
            # include the disease-name words so name-mentions in farm inputs match
            text = "cow " + _norm_label(row[-1]) + " " + " ".join(active)
            out.append({"species": "cow", "feature_text": text, "disease_id": label})
    return out


def from_animal_disease_csv(path: str | Path) -> list[dict[str, str]]:
    """animal_disease_dataset.csv: ``Animal, Age, Temperature, Symptom 1..3, Disease``.

    Bovine classes (cow, buffalo) feed the cow pipeline, ovine classes
    (sheep, goat) feed the sheep pipeline; unmapped animal or disease names
    are dropped (the caller reports the count).
    """
    p = _require(path)
    out: list[dict[str, str]] = []
    with open(p, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)
        for row in reader:
            if len(row) < 7:
                continue
            animal = _norm_label(row[0])
            disease = _norm_label(row[6])
            klass = ANIMAL_CLASS_MAP.get(animal)
            target = ANIMAL_DISEASE_MAP.get(disease, {}).get(klass or "")
            if not target:
                continue
            symptoms = " ".join(_norm_label(x) for x in row[3:6] if x.strip())
            text = (
                f"{animal} age {row[1].strip()} temperature {row[2].strip()} "
                f"{symptoms} {disease}".strip()
            )
            out.append(
                {"species": SPECIES_OF_CLASS[klass], "feature_text": text, "disease_id": target}
            )
    return out


def from_cleaned_prediction_csv(
    path: str | Path, species_map: dict[str, tuple[str, str]] | None = None
) -> list[dict[str, str]]:
    """cleaned_animal_disease_prediction.csv: 22 structured feature columns.

    Keeps cow/sheep/goat rows (goat → sheep pipeline). Disease names are
    normalized and mapped through :data:`CLEANED_DISEASE_MAP` /
    :data:`_SPECIES_RESOLVED`; rows whose disease has no KB target are
    dropped.
    """
    p = _require(path)
    smap = species_map or CLEANED_SPECIES_MAP
    out: list[dict[str, str]] = []
    with open(p, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            animal = _norm_label((row.get("Animal_Type") or ""))
            disease = _norm_label((row.get("Disease_Prediction") or ""))
            if animal not in smap or disease not in CLEANED_DISEASE_MAP:
                continue
            pipeline_species, klass = smap[animal]
            target_species, target = CLEANED_DISEASE_MAP[disease]
            if target_species is None:
                # species-dependent key: resolve the second tuple element through
                # the per-class table ("pneumonia"/"coccidiosis"/"fmd" -> KB id)
                target = _SPECIES_RESOLVED.get(target or disease, {}).get(klass)
            elif target_species != klass:
                continue
            if not target:
                continue
            parts = [animal, disease]
            for col in reader.fieldnames or []:  # noqa: B023 — fieldnames stable here
                if col in ("Animal_Type", "Breed", "Disease_Prediction"):
                    continue
                v = (row.get(col) or "").strip()
                if v:
                    parts.append(v.lower())
            out.append(
                {"species": pipeline_species, "feature_text": " ".join(parts), "disease_id": target}
            )
    return out


def from_diagnosa_csv(path: str | Path) -> list[dict[str, Any]]:
    """Diagnosa.csv (Indonesian, 1 000 rows): KB *enrichment candidates*.

    Columns: ``Diagnosa, Gejala (symptoms), Penyakit (disease),
    Penanganan (treatment), Risiko (risk)``. Rows are deduplicated by disease
    name keeping the entry with the longest treatment text; each output row
    is flagged ``needs_translation=True`` (ID → en, then a clinical review
    pass — drug dosages stay reference-only).
    """
    p = _require(path)
    best: dict[str, dict[str, Any]] = {}
    with open(p, encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        next(reader, None)
        for row in reader:
            if len(row) < 5:
                continue
            disease = row[2].strip()
            key = _norm_id(disease)
            if not key:
                continue
            cand = {
                "disease_raw": disease,
                "symptoms_raw": row[1].strip(),
                "treatment_raw": row[3].strip(),
                "risk_raw": row[4].strip(),
                "needs_translation": True,
            }
            prev = best.get(key)
            if prev is None or len(cand["treatment_raw"]) > len(prev["treatment_raw"]):
                best[key] = cand
    return list(best.values())
