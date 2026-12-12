# Health System — Implementation Plan

> Spec: `health_sources/plan.txt` · Sources: see `server/health_system/sources.md`
> All paths below are **canonical** (relative to repo root) so the plan works on any machine.

## 1. Objective

Build `server/health_system/` — a modular, **offline-first Multi-Species Livestock Health &
Diagnostic Engine** (Python 3.10+) for the farm app, supporting `cow`, `sheep`, `chicken`:

1. **Veterinary Knowledge Base (KB)** — SQLite + JSON seed, structured disease records
   (deterministic, vet-verifiable, never auto-overwritten).
2. **ML diagnostics** — lightweight scikit-learn model (TF-IDF + `SGDClassifier(loss="log_loss")`),
   species-aware, returns top-3 probable diseases with confidence scores from symptom
   checkboxes **or** free-text notes.
3. **Incremental learning** — safe `partial_fit` loop when a farmer/vet confirms or corrects a
   diagnosis; treatment protocols in the KB stay untouched.
4. **Assistant connection** — replace the assistant's small health dataset
   (`server/asstant/dataset/...` knowledge cards + heartbeat/intervention rules) with the KB,
   and add a **diagnosis intent** so the assistant can answer "my cow has X symptoms → what is it?"
5. **Farm-app connection** — expose the engine through the existing server stack
   (`server/app.py`, `server/webui/api.py`), feed it real data (`events`, `alerts`,
   `health_campaigns` in `backend/core/db.py`) and write back `case_history`.

Hard constraints (from `plan.txt`): 100% offline, <50 MB RAM, zero cloud APIs, type-hinted,
docstrings, `disease.disclaimer = True` on every result.
> **M5 deviation (user-confirmed 2026-11-29):** the <50 MB RAM cap is not met —
> engine data is ≈12.5 MB but `import sklearn` adds ≈85 MB (≈114 MB total on the
> first diagnosis, stable afterwards). Decision: keep scikit-learn rather than
> rewrite the ML core in numpy-only. See milestone M5 below.

> Note: scikit-learn is already installed in `server/.venv` and `server/venv` — add
> `scikit-learn` + `joblib` pins to `server/requirements.txt`.

## 2. Directory Structure

```
server/health_system/
  plan.md                  (this file)
  sources.md               (source inventory)
  health_engine/
    __init__.py            public API: diagnose(), learn_from_case(), search_kb()
    schema.py              DiseaseRecord / DiagnosisResult (dataclasses + JSON schema)
    database.py            SQLite init, JSON loader/exporter, FTS5 full-text search
    ml_model.py            species-filtered TF-IDF + SGDClassifier pipeline (joblib)
    ingestion.py           CSV/JSON normalizers mapping external datasets → unified schema
    seed/
      seed_diseases.json   ≥15 entries: 5 cow, 5 sheep, 5 chicken (medically accurate)
    data/
      vet_knowledge.db     (generated, gitignored)
      models/
        cow.skl, sheep.skl, chicken.skl   (joblib, atomic-swap files)
  tests/
    test_health_engine.py  pytest: accuracy, species isolation, incremental learning, KB safety
```

## 3. Data Schema

`diseases` table (SQLite + JSON seed):

| field | type | notes |
|---|---|---|
| `id` | TEXT PK | `cow_mastitis`, `sheep_pox`, `chick_coccidiosis`… |
| `species` | TEXT | `cow` \| `sheep` \| `chicken` |
| `name` | TEXT | e.g. "Bovine Mastitis" |
| `definition` | TEXT | clinical definition + pathogen type |
| `symptoms` | JSON | list of standardized tags + plain-text descriptions |
| `treatment_methods` | TEXT | verified management / supportive care / quarantine |
| `notes` | TEXT | biosecurity, zoonotic risk, withdrawal periods, "call vet now" flags |
| `urgency_level` | TEXT | `low` \| `medium` \| `high` \| `critical_notifiable` |

`case_history` table:

| field | type |
|---|---|
| `case_id` | INTEGER PK AUTOINCREMENT |
| `animal_id` | TEXT (farm-app animal reference) |
| `species` | TEXT |
| `input_symptoms` | TEXT |
| `predicted_disease_id` | TEXT |
| `confirmed_disease_id` | TEXT |
| `is_verified` | BOOLEAN |
| `timestamp` | DATETIME |

Plus a `symptom_tags` registry table (normalized tags, multilingual: en/fr/ar) so free text
from the assistant maps cleanly onto checkboxes.

Seed minimum (per `plan.txt`):
- **cow**: Mastitis, Lumpy Skin Disease, Foot-and-Mouth, Milk Fever, Bloat
- **sheep**: Sheep Pox, Enterotoxemia, Brucellosis, Bluetongue, Foot Rot
- **chicken**: Newcastle, Coccidiosis, Salmonellosis, CRD, Fowl Pox
- Extend with real disease names harvested from the source datasets
  (see `sources.md`: cattle ML project's 26 labels, Diagnosa.csv entries).

## 4. ML & Incremental Learning (`ml_model.py`)

- One pipeline **per species** (strict species isolation: `species="chicken"` can only score
  chicken diseases).
- Features: normalized concatenation of selected symptom tags + free-text notes → TF-IDF.
- `SGDClassifier(loss="log_loss")` → `predict_proba`, top-3 as
  `[{"disease": "cow_mastitis", "confidence": 0.84}, …]`, each result **joined with the full KB
  row** (definition, symptoms, treatment_methods, notes) + `disclaimer: true`.
- Persistence: `joblib.dump` to `data/models/<species>.skl` with **atomic rename** (write `.tmp`
  → replace).
- `learn_from_case(species, symptoms, confirmed_disease_id, sample_weight=2.0)`:
  - `partial_fit` on the existing model;
  - **never** writes to `diseases.treatment_methods` / `definition` — KB edits are human/vet only;
  - every call also appends a `case_history` row.
- Training corpus: `health_sources/Cattle-disease-prediction-using-Machine-Learning-main/…/Training.csv`
  (2 043 rows, 26 cow diseases) → cow pipeline; `archive (2)/animal_disease_dataset.csv` and
  `archive (4)/cleaned_animal_disease_prediction.csv` (cow/sheep rows) → ruminant pipelines;
  `archive 5)/train_data.csv` → chicken pipeline (image labels only; text symptoms synthesized
  from the KB + Diagnosa.csv entries).

## 5. Ingestion (`ingestion.py`)

- Normalizers per source format (see `sources.md` §1):
  - cattle ML CSV: 94 cols, last col = disease label → 2043 training rows;
  - `animal_disease_dataset.csv`: `Animal, Age, Temperature, Symptom 1..3, Disease`;
  - `cleaned_animal_disease_prediction.csv`: 20 structured feature cols, 10 animal types
    (keep cow/sheep/goat rows, map species);
  - `Diagnosa.csv` (Indonesian, duplicated in `archive (3)` and `archive (6)`):
    `Diagnosa, Gejala (symptoms), Penyakit (disease), Penanganan (treatment), Risiko (risk)`
    → feed `treatment_methods` / `notes` / `urgency_level` fields; translation pass required
    (ID → en + fr + ar localization);
- Output: rows in unified `DiseaseRecord` schema → upsert into KB; conflicts logged, not merged.
- Deterministic, re-runnable; KB JSON export for review before re-import.

## 6. Assistant Connection (replace the small health dataset)

Today the assistant's health knowledge is small and static:

- `server/asstant/dataset/<lang>/knowledge/cattle_management.json` and
  `milk_quality.json` (4 advisory cards each, cow-only, fr/ar active, en dormant);
- `server/asstant/dataset/tools/heartbeat_rules.json` (9 metric rules) and
  `tools/intervention_rules.json` (6 trigger rules);
- `server/asstant/dataset/tools/cow_health_report.json` +
  `<lang>/reports/cow_health_report.md` + `<lang>/responds/cow_health_report.json`.

What the health system changes:

1. **New intent group** `disease_diagnosis` in `server/asstant/dataset/tools/`:
   - intent `disease_diagnosis` (type `action`, `action_id: "disease_diagnosis"`) → calls
     `health_engine.diagnose(species, symptoms, notes)`;
   - intent `confirm_diagnosis` (type `action`) → calls `health_engine.learn_from_case(...)`
     (farmer confirms/corrects → incremental learning);
   - phrases per active language in `server/asstant/dataset/<lang>/training.json`,
     localized reply templates in `<lang>/responds/disease_diagnosis.json`
     (fr + ar active; en kept ready).
2. **New action** registered in `server/asstant/farm_actions/` (`_registry.py`
   `ACTION_REGISTRY`): `disease_diagnosis` and `confirm_diagnosis` handlers, returning
   top-3 matches + treatment/notes + vet disclaimer.
3. **Query-engine extension**: `server/asstant/farm_query_engine/health.py` gains a
   "disease lookup / symptoms → diagnosis" operation; the existing events-based health
   queries (`events`, `somatic_cell_count`, `withdrawal_until`) stay as-is.
4. **Knowledge replacement**: generate new knowledge cards in
   `server/asstant/dataset/<lang>/knowledge/disease_knowledge.json` **from the KB**
   (top diseases per species: definition, symptoms, treatment, notes, urgency) — replacing the
   ad-hoc card content with authoritative, KB-synced entries. A small generator script
   (`server/health_system/scripts/sync_assistant_knowledge.py`) regenerates these cards after
   any KB edit so the two never drift apart.
5. **Heartbeat / intervention upgrade**: the SCC & milk-drop rules in
   `heartbeat_rules.json` become **triggers** that call `diagnose()` on the affected
   animal/cow (e.g. SCC > 200 000 → likely subclinical mastitis) with the KB's treatment
   text instead of hardcoded advice. Rule files keep their current JSON shape; bodies are
   templated from the KB.
6. **Report upgrade**: `cow_health_report` gains a block that summarizes
   `case_history` (last N diagnoses, verified %) alongside current sick animals.
7. **Rebuild step**: after dataset edits, recompile the encrypted bundle:
   `python scripts/build_jev_router.py` (see `server/asstant/dataset/README.md`) and validate
   with `python -c "from asstant import validate_knowledge; print(validate_knowledge())"`.

## 7. Farm-App Integration

- **API**: new routes in `server/webui/api.py` (or `server/app.py`):
  - `GET  /api/health/diseases?species=cow` — KB browse/search (FTS5);
  - `POST /api/health/diagnose` — `{species, symptoms[], notes, animal_id?}` → top-3;
  - `POST /api/health/case` — confirm/correct a diagnosis → `learn_from_case` +
    insert `events` row (treatment) + optional `alerts` row for `critical_notifiable`
    urgency (zoonoses: FMD, Brucellosis, Rift Valley Fever, Anthrax, …).
- **DB**: `case_history` lives inside `vet_knowledge.db` (engine-owned); farm-side
  treatment events keep flowing through `events` in `backend/core/db.py` — the engine only
  **reads** farm data (animal species, recent symptoms) and writes KB-local tables.
- **Alerts**: `critical_notifiable` predictions raise a farm `alerts` row
  (type `notifiable_disease`, severity `critical`) so the existing alerts UI picks it up.

## 8. Testing (`tests/test_health_engine.py`)

- KB: schema validity, FTS5 search, JSON round-trip, species filter;
- ML: per-species accuracy on held-out rows from the source CSVs, species isolation
  (chicken input never returns cow diseases), top-3 ordering, confidence sanity;
- Incremental: `learn_from_case` improves recall on repeated cases; assert
  `diseases.treatment_methods`/`definition` bytes unchanged after learning;
- Assistant: intent registry validation (`validate_knowledge`), handler smoke test,
  i18n template rendering fr/ar;
- Integration: API diagnose → case → events row flow.

## 9. Safety & Offline

- Every `DiagnosisResult` carries `disclaimer` ("consult a licensed veterinarian before
  administering prescription antibiotics or controlled medications") rendered in all UI languages.
- `critical_notifiable` diseases (FMD, Lumpy Skin, Anthrax, Brucellosis, Rift Valley,
  Newcastle…) always include "notify veterinary services" notes.
- No network calls anywhere in `health_engine/`; all models are local joblib files;
  RAM budget < 50 MB (per-species pipelines loaded on demand).

## 10. Milestones

1. **M1 — Skeleton ✅**: `health_engine/` modules, schema, `vet_knowledge.db` init,
   `seed_diseases.json` (15 entries, medically accurate; author from
   `animal-health-educational-toolkit_priority-animal-diseases-sheets.pdf`), pytest green.
2. **M2 — Ingestion & training ✅**: `ingestion.py` normalizers for the CSV sources
   (§4), retrain cow/sheep/chicken pipelines, accuracy report vs `Testing.csv` hold-out.
   Extended the KB to 46 diseases (`seed_extended.json`), per-class cap 512, and
   `scripts/train_models.py` writes `accuracy_report.md`.
3. **M3 — Assistant ✅**: new intents + actions + knowledge sync + heartbeat/trigger
   integration; rebuild `assistant.bin`; validate.
   - `farm_actions/diagnosis.py` handlers `diagnose_disease` / `confirm_diagnosis`
     (registered in `_registry.py`), localized FR/AR symptom vocabulary → English KB
     tokens, graceful degradation when the engine is absent.
   - New intent group `dataset/tools/diagnosis.json` + FR/AR training phrases +
     `responds/diagnosis.json` templates; English moved to `disabled_languages`.
   - `scripts/export_assistant_cards.py` generates `dataset/<lang>/knowledge/disease_kb.json`
     (46 KB-synced cards × 3 languages).
   - Heartbeat rule `hb_notifiable_case_48h` (`_evaluate_health` block + cached
     `_notifiable_disease_names()` lazy engine import) flags confirmed
     `critical_notifiable` cases within 48 h.
   - Bundle rebuilt (16.47 MB), `validate_knowledge()` valid, full assistant suite green.
4. **M4 — Farm-app API + alerts ✅**: routes, `case_history`/`events`/`alerts` wiring,
   mobile bridge passthrough (`run_worker_bridge.py`).
   - `webui/api.py`: lazy cached `_health_engine()` + three `@expose` endpoints —
     `health_diseases(p)` (KB browse / FTS5 search, species filter),
     `health_diagnose(p)` (structured symptoms/notes → top-3 + disclaimer +
     `notifiable` flag), `health_case(p)` (confirmed `disease_id` →
     `learn_from_case` + farm `events` row via `add_health_event` +
     `alerts` row `notifiable_disease`/`critical` via `add_alert` when the
     confirmed disease is `critical_notifiable`, deduped by the open-row
     unique index). Engine-unavailable degrades to a `code: "invalid"`
     envelope instead of crashing the API.
   - `health_engine` public API gains `list_kb()` (browse without query) and
     `get_disease(id)` (fetch one KB row for urgency/notifiability).
   - Mobile bridge: no new routes — `run_worker_bridge.py` serves the same
     `FarmApi` instance, so the endpoints ride the existing bridge; diagnosis
     is also reachable on mobile through `/api/mobile/assistant/ask`
     (M3 intents).
   - `tests/test_health_api.py` (10 tests): read paths against the repo
     engine (never modified), hermetic write path (engine DB/models
     redirected to a temp folder), event + `case_history` + alert rows
     verified, alert dedupe verified.
5. **M5 — Hardening ✅**: i18n fr/ar validation, RAM/offline audit, Diagnosa
   ID→EN translation pass, docstring + type-hint lint, full pytest run.
   - **i18n (fr/ar)**: card *content* intentionally stays English (M3 design
     decision — one vet-accurate English source, translated at the assistant's
     prompt layer; a 3rd language copy of vet content would drift). M5 adds
     *validation* instead: `DiseaseKbCardParityTests` in
     `tests/test_diagnosis_actions.py` — card-id sets identical across the
     fr/ar/en `disease_kb.json`, every card maps to a live KB row (≥70), and
     every `critical_notifiable` disease has a card.
   - **RAM/offline audit**: engine is 100% offline (SQLite + joblib, no
     network). Measured (Windows, `Get-Process` WorkingSet): bare python
     ≈10 MB, +numpy/scipy (the app's own baseline) ≈16 MB,
     +`import sklearn` ≈102 MB, +engine (one species pipeline + KB + diagnose
     + hermetic learn) ≈114 MB. The engine's *own* data is ≈12.5 MB — inside
     the <50 MB budget; the ≈85 MB is scikit-learn's import cost.
     **Deviation (documented, user-confirmed 2026-11-29): keep scikit-learn
     over a numpy-only rewrite.** RAM is stable after the first diagnosis
     (models cached, nothing re-imported), so the 50 MB cap is exceeded only
     as a one-time import cost, not steady state.
   - **Diagnosa ID→EN translation pass** (M2 backlog): 42 unique rows of
     `Diagnosa.csv` → 24 new English KB rows in
     `health_engine/seed/seed_diagnosa.json` (22 cow + 2 sheep; drug names
     reference-only, no dosages), 6 duplicates mapped to existing ids, 7
     merged, 5 skipped (feline / not-a-disease / dirty source) — full
     disposition audit in `health_system/diagnosa_mapping.json`. KB grew
     46 → 70 diseases; models retrained, cards re-exported (70 × 3 languages),
     assistant bundle rebuilt (16.5 MB of 50 MB, valid, 0 issues).
   - **Lint**: docstrings + parameter type-hints on every public function in
     `health_engine/` and `scripts/` (14 fixes); audit clean.
   - **Test suite**: `frontend="test"` teardown fix in 3 farm test helpers
     (the heartbeat thread held a SQLite handle → WinError 32 on temp-dir
     cleanup under Windows); `health_system/tests` KB counts updated
     46 → 70 (per species 52/13/5; the brucellosis FTS assertion now
     tolerates the new `cow_abortion` row whose text mentions it). Full
     suite green: `tests/` 270 passed (incl. 2 new parity tests),
     `health_system/tests/` 29 passed.
   - **Known model behavior (not a defect)**: TF-IDF+SGD confidence is
     vocabulary-sensitive — e.g. `sheep_orf` is reachable via its own
     symptom tags and via FTS, but free-text "sores around the mouth" ranks
     foot-and-mouth higher; KB-self top-1 is 54% for cow while the hold-out
     is 100%/100% (`accuracy_report.md`).
