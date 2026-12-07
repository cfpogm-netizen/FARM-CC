# `asstant/dataset/` — Modular Assistant Knowledge (dev/build time only)

This folder is the **single source of truth** for the Farm Assistant's knowledge. It is
consumed by `scripts/build_jev_router.py`, which compiles + encrypts it into
`asstant/assistant.bin` (payload `dataset.enc`). **It is never shipped in the release** —
the binary bundle is the only knowledge artifact at runtime.

The legacy plain-text knowledge files (`bot_knowledge.json`, `manual_catalog.json`) live
here too, as a **dev-only fallback**: an explicit `knowledge_path` override still reads them,
while the default release layout is authoritative from the encrypted payload in the bundle.

Re-generate after editing the legacy JSONs or this folder: `.venv\Scripts\python.exe scripts\migrate_dataset.py`
(rebuild afterwards: `.venv\Scripts\python.exe scripts\build_jev_router.py`).

## Layout

| Path | Role |
| :--- | :--- |
| `config.json` | `active_languages` / `disabled_languages`, confidence tiers, terse-fragment rules, localized UI templates (`did_you_mean`, `fallback`, `disabled`, `suggested_commands`), `app_profile`, `synonyms`, `nav_targets`, `setting_aliases`. |
| `tools/<group>.json` | Intent registry: each `intent_id` → `group`, `type` (`static` / `manual_guide` / `action` / `report`), `action_id` (must exist in `asstant/farm_actions.py` `ACTION_REGISTRY`), `nav_target`, `thresholds` (situation evaluators for `report` types), `report_template` (the `.md` file under `*/reports/`). |
| `<lang>/training.json` | `{intent_id: [phrases]}` in that language — the MLP/prototype training corpus. Only `active_languages` are trained & shipped. |
| `<lang>/responds/<group>.json` | Localized per-intent reply templates (`templates`), manual-guide `card` fields, group labels. |
| `<lang>/reports/<name>.md` | Multi-block report templates: `<!-- block:header -->`, situation blocks (`status_good` / `status_warning` / `status_critical`), repeatable row templates (e.g. `sick_item_row`), optional alerts (`vaccine_alert`, `low_feed_alert`), `{placeholders}`. |
| `health_system/` | Offline multi-species veterinary diagnostic engine, SQLite KB (`vet_knowledge.db`), and ML symptom models. |
| `Fodder/` | Reference data on fodder composition (DM, energy, protein, fiber, minerals), feed nutrient/energy tables, animal requirements by species & phase, and feed categories. |
| `Fodder cultivation/` | Practical agronomy & farmer guide covering fodder crops worth growing and harvesting, sowing windows, optimal harvest stages, yields, and silage/hay conservation. |
| `bot_knowledge.json` | Legacy plain-text knowledge (dev fallback for explicit `knowledge_path` overrides; the default layout uses the encrypted payload instead). |
| `manual_catalog.json` | Legacy manual catalog (same dev-fallback role). |

Languages: `french/` + `arabic/` are **active**; `english/` is **dormant** (kept ready for
future activation, excluded from training and runtime until listed in `active_languages`).

## Rules
- Adding a Q&A/action intent: one entry in `tools/` + phrases in each active `training.json`
  + `templates` in each active `responds/` (EN entries may go into `english/`).
- Adding a report intent: `type: "report"` + `thresholds` + `report_template` + matching
  `.md` in every active `reports/` folder.
- `report`/`action` types must map to a handler registered in `asstant/farm_actions.py`;
  validate with `python -c "from asstant import validate_knowledge; print(validate_knowledge())"`
  (also runs `validate_dataset_tree` over this folder when it is present).
