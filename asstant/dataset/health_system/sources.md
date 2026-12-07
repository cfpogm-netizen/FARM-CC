# Health System — Source Inventory

All paths are **canonical** (relative to repo root) — no absolute paths, so the inventory
stays valid when the machine changes. Useful sources from `health_sources/`, plus the
assistant files the health system will replace.

## 1. `health_sources/` — usable datasets

### ✅ `health_sources/Cattle-disease-prediction-using-Machine-Learning-main/Cattle-disease-prediction-using-Machine-Learning-main/Training.csv`
*(nested folder name repeated — one level down)*
- **2 043 rows × 94 cols** (93 symptom flags + disease label in last column).
- **26 cow/calf diseases**: mastitis, rumen_acidosis, foot_and_mouth, rift_valley_fever,
  schmallen_berg_virus, trypanosomosis, blackleg, listeriosis, … (full list derivable via
  `sort | uniq` on the label column).
- **Use**: primary training corpus for the **cow** ML pipeline (TF-IDF/SGD).
- Companions in the same folder: `Testing.csv` (26-row hold-out),
  `Cattle_Disease_Project_ML.ipynb` (4-algorithm reference notebook), `database.db`, `README.md`.

### ✅ `health_sources/archive (2)/animal_disease_dataset.csv`
- **43 778 rows**: `Animal, Age, Temperature, Symptom 1..3, Disease` (free-text symptoms).
- Diseases: **anthrax, blackleg, foot and mouth, lumpy (skin) virus, pneumonia** — ruminants.
- **Use**: text-based symptom → disease training rows for cow/sheep pipelines;
  symptom vocabulary for the `symptom_tags` registry.

### ✅ `health_sources/archive (4)/cleaned_animal_disease_prediction.csv`
*(identical copy in `health_sources/archive 7)/` — use one, ignore the other)*
- **431 rows × 22 cols**: `Animal_Type, Breed, Age, Gender, Weight, Symptom_1..4, Duration,
  Appetite_Loss, Vomiting, Diarrhea, Coughing, Labored_Breathing, Lameness, Skin_Lesions,
  Nasal_Discharge, Eye_Discharge, Body_Temperature, Heart_Rate, Disease_Prediction`.
- 10 animal types (72 cat, 68 cow, 75 dog, 39 goat, 66 horse, 38 pig, 34 rabbit, 39 sheep…).
- **Use**: structured multi-species features → keep **cow / sheep / goat** rows for ruminant
  training; feature set matches the app's own health fields (temperature, heart rate).

### ✅ `health_sources/archive (3)/Diagnosa.csv`
*(duplicate of `health_sources/archive (6)/Diagnosa.csv` — same 1 000 rows, use one)*
- **1 000 rows, Indonesian**: `Diagnosa (diagnosis), Gejala (symptoms), Penyakit (disease),
  Penanganan (treatment protocol), Risiko (risk)` — includes real drug/booster protocols
  (e.g. "8 000 ml with B-SANPLEX…", "TRYPONIL; Intrafer-200").
- Diseases span cattle, goat, poultry (abscess, avitaminosis, babesiosis,
  bovine ephemeral fever, …).
- **Use**: richest source for the KB `treatment_methods`, `notes` (biosecurity/risk) and
  `urgency_level` fields. ⚠ Requires an ID → en/fr/ar translation pass and a
  "protocols are reference, vet validates" flag (drug dosages must not be auto-advised).

### ✅ `health_sources/archive 5)/`
- **Chick image dataset**: `Train/` (~8 000 jpg: coccidiosis/healthy/newcastle/salmonella) +
  `train_data.csv` (8 067 rows of `image,label`).
- **Use**: out of scope for the text engine — **future vision step** (image → chicken disease).
  Labels + counts feed the chicken KB seed (Coccidiosis, Newcastle, Salmonellosis).

### ✅ `health_sources/sheep_and_goat_brucellosis-master/sheep_and_goat_brucellosis-master/`
- Published research (BMC Veterinary Research 2021, Nepal cross-sectional brucellosis study):
  `sheep_data_for_git_hub.csv` (79+ rows: species, breed, vaccination status, abortion history,
  RBPT/ELISA results), goat xlsx, R analysis code, README with DOI.
- **Use**: scientific reference for the **sheep brucellosis** KB entry (risk factors,
  abortion patterns, zoonosis) and the `critical_notifiable` + "call vet / notify services"
  notes. Not a training set.

### ✅ `health_sources/animal-health-educational-toolkit_priority-animal-diseases-sheets.pdf`
- 23.7 MB priority-animal-disease sheets (educational toolkit).
- **Use**: authoritative clinical reference to **author the 15+ seed entries** in
  `health_engine/seed/seed_diseases.json` medically accurately (definition, pathogen,
  treatment, biosecurity, zoonosis, withdrawal periods, urgency).

## 2. `health_sources/` — NOT usable for animal health

### ❌ `health_sources/archive (1)/`
- `Diseases_and_Symptoms_dataset.csv` (96 088 rows) + `description.csv`, `diets.csv`,
  `medications.csv`, `precautions.csv`, `workout.csv`.
- **Human medical** symptom→disease dataset (panic disorder, vaginitis, …) — no animal rows.
- **Use**: excluded from training; only its column layout is a useful reference for a
  "symptom matrix + description/medication" ingestion shape.

## 3. Assistant files the health system replaces / extends

### ⬆ `server/asstant/dataset/` — small health dataset being replaced
- `server/asstant/dataset/<lang>/knowledge/cattle_management.json`,
  `milk_quality.json`, `nutrition_rationing.json` (4–5 static advisory cards each, cow-only)
  → replaced by KB-synced `disease_knowledge.json` cards (see plan §6.4).
- `server/asstant/dataset/tools/heartbeat_rules.json` (9 rules: SCC > 200 000,
  milk drop > 15 %, SARA ratio, open days, vaccine due…) → rules become `diagnose()`
  triggers with KB-templated bodies.
- `server/asstant/dataset/tools/intervention_rules.json` (6 trigger rules, fr/ar).
- `server/asstant/dataset/tools/cow_health_report.json` +
  `server/asstant/dataset/<lang>/reports/cow_health_report.md` +
  `server/asstant/dataset/<lang>/responds/cow_health_report.json` → report gains a
  `case_history` block.

### 🔌 Connection points (code, not data)
- `server/asstant/dataset_loader.py` — dataset tree loader/compiler (encrypted `assistant.bin`).
- `server/asstant/farm_query_engine/health.py` — existing events-based health queries
  (extend, don't replace).
- `server/asstant/farm_actions/` + `server/asstant/farm_actions/_registry.py` —
  `ACTION_REGISTRY` (add `disease_diagnosis`, `confirm_diagnosis`).
- `server/asstant/heartbeat.py` — proactive alert engine (rule source: heartbeat_rules.json).
- `server/db.py` — farm DB: `events` (treatment, `withdrawal_until`, `somatic_cell_count`),
  `alerts`, `health_campaigns` — read sources for the engine; `alerts` is the notifiable sink.
- `server/webui/api.py` / `server/app.py` — where the new `/api/health/*` routes land.
- `server/scripts/build_jev_router.py` — rebuild the encrypted assistant bundle after
  dataset changes (see `server/asstant/dataset/README.md`).
- `server/asstant/dataset/README.md` — dataset tree rules (languages: fr/ar active, en dormant).
