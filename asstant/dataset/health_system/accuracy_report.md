# Health Engine — M2 Training & Accuracy Report

Corpora: `health_sources/Cattle-disease-prediction-using-Machine-Learning-main/…/Training.csv` (2 044 cow rows), `health_sources/archive (2)/animal_disease_dataset.csv` (43 778 ruminant rows, bovine→cow / ovine→sheep), `health_sources/archive (4)/cleaned_animal_disease_prediction.csv` (431 rows, cow/sheep/goat kept). All labels KB-grounded; unmapped rows dropped.

| species | corpus rows | trained (capped) | dropped unmapped | KB self top-1 | KB self top-3 |
|---|---|---|---|---|---|
| cow | 24572 | 4433 | 0 | 54% | 79% |
| sheep | 21327 | 2577 | 0 | 77% | 92% |
| chicken | 0 | 0 | 0 | 100% | 100% |

## Cattle hold-out (`Testing.csv`, 26 rows — one per disease)

Per-class cap: 512 samples (class-prior balancing).


- baseline (KB documents only): top-1 27%, top-3 46%
- trained (KB + ingested corpora): top-1 100%, top-3 100%

Top misclassifications (trained):

## Notes

- Models persist atomically to `server/health_system/health_engine/data/models/<species>.joblib`.
- Baseline comparison models live under `health_engine/data/models_baseline/`.
- `health_sources/archive (3)/Diagnosa.csv` is parsed+deduplicated (42 unique rows). The ID→EN translation pass is done (M5): the new English rows live in `health_engine/seed/seed_diagnosa.json` (dispositions in `health_system/diagnosa_mapping.json`) and feed the pipelines as KB-self samples; the raw Indonesian CSV itself is not used for training.
- 100% offline, scikit-learn only.
