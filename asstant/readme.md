# Offline Farm Assistant (`asstant/`)

This folder contains the complete offline multilingual Farm Assistant (French + Arabic active,
English dormant): the neural decision engine, its single release bundle, and — at dev/build time —
the modular `dataset/` knowledge tree it compiles from.

---

## 1. Folder Layout

| File | Role |
| :--- | :--- |
| `__init__.py` | Package entry point exporting `FarmAssistant`, `JevDecisionRouter`, `ask_assistant`, `get_default_assistant`, `reload_knowledge`, `validate_knowledge`, `validate_dataset_tree`, `normalize_for_nlu`, `detect_message_language`, and the submodules. |
| `farm_bot.py` | Core engine: language detection, light NLU normalization, the `JevDecisionRouter` (MLP head + prototype/canon cosine gates backed by `assistant.bin` via `np.memmap`, zero-copy), 3-tier confidence routing, session follow-up entity resolution, multilingual timeframe extraction, auto-refit, action dispatching, and the report-template injection into handler context. |
| `binary_bundle.py` | The `JEVBIN01` bundle format: pack / parse / verify, payload extraction, `np.memmap` array loading, and atomic in-place payload replacement (used by the auto-refit). Carries 5 required payloads + 1 optional encrypted `dataset.enc` payload. |
| `bundle_crypto.py` | Fernet + zlib encryption of the compiled knowledge document: `encrypt_dataset` / `decrypt_dataset` (stream magic `ADSV1`). The app key is embedded in the binary — Notepad-hardening of the dataset, not per-user DRM. |
| `dataset_loader.py` | Dev/build-time loader & compiler for the modular `dataset/` tree: `load_dataset` parses it, `compile_dataset` folds it into the stripped knowledge document the build encrypts (raw training phrases never enter the bundle). |
| `jev_refit.py` | Pure-NumPy re-fitting of the MLP decision head + prototypes: typo-augmented training set, per-class sample budgets (knowledge intents upsampled, catalog topics downsampled), OOD pool, and the `record_correction` learning path. The corpus fingerprint is the SHA-256 of the encrypted `dataset.enc` blob. |
| `farm_actions/` | Action handlers (`ACTION_REGISTRY`) that query SQLite (`backend/core/db.py`), invoke optimization/nutrition/reporting services (`backend/core/logic.py`, `services/`), assemble multi-block Markdown reports, and return `(reply_text, structured_data)`. Includes the new timeframe-aware `calculate_profit` and the report handlers `cow_health_report` / `daily_profit_report`. |
| `bot_knowledge.json` / `manual_catalog.json` | Legacy plain-text knowledge (dev fallback only), now living under `asstant/dataset/`. Explicit `knowledge_path` overrides still use them; the default release layout never does. |
| `dataset/` | **The modular knowledge source tree** (dev/build time only, never shipped): `config.json`, `tools/*.json`, per-language `training.json` / `responds/` / `reports/`, plus the legacy JSONs above. See `asstant/dataset/README.md`. |
| `assistant.bin` | **The single release artifact** (~16 MB): int8 token embedding table, scales, tokenizer, trained MLP head, prototypes, calibration metadata, **and the compiled+encrypted `dataset.enc` knowledge payload** — in one checksummed bundle. Rebuild with `scripts/build_jev_router.py`. |

The modular source tree itself lives in `asstant/dataset/` — see `asstant/dataset/README.md`.

---

## 2. The `asstant/dataset/` Source Tree (dev/build time)

```
asstant/dataset/
  config.json                  active_languages ["french","arabic"], disabled ["english"],
                               confidence tiers, short-query rules, localized UI templates
  tools/<group>.json           intent registry: intent_id -> {group, type, action_id,
                               nav_target, thresholds, report_template}
  <lang>/training.json         {intent_id: [phrases]} — the MLP training corpus
  <lang>/responds/<group>.json localized reply templates / manual-guide cards
  <lang>/reports/<name>.md     multi-block report templates (<!-- block:name --> markers)
  bot_knowledge.json           legacy plain-text knowledge (dev fallback for explicit overrides)
  manual_catalog.json          legacy manual catalog (dev fallback)
```

- **Active languages** (`french`, `arabic`) are trained, compiled and shipped. **Disabled
  languages** (`english`) stay in the tree in dormant form: excluded from the training corpus
  and from the compiled digests, kept ready for activation.
- `scripts/build_jev_router.py` compiles the tree via `dataset_loader.compile_dataset` (config,
  tools, responds, reports — active languages only; raw phrases stripped, per-intent suggestion
  digests kept), encrypts the document into `dataset.enc`, and packs it into `assistant.bin`
  alongside the neural payloads. `router_meta.json` records `corpus_sha256` = first 16 hex chars
  of the blob's SHA-256, binding the trained head to the exact shipped corpus.
- The release ships **no plain-text knowledge files**: `packaging/app.spec` only bundles
  `asstant/assistant.bin` (+ `cryptography` hiddenimports for Fernet).

### Dataset-mode semantics

- The default layout (`knowledge_path`/`catalog_path` at their defaults, default bin) is
  **authoritative from the bin**: `FarmAssistant` loads knowledge from the decrypted
  `dataset.enc` payload (`_dataset_mode`), skips the JSON mtime watch, and resyncs only when the
  encrypted blob itself changes.
- An explicit `knowledge_path` override keeps the legacy JSON workflow (mtime watch + refit from
  file fingerprints); such bots never resync to the dataset payload.
- Auto-persist of refits applies to the default release layout only; refits rewrite just the
  router payloads (`router_weights.npz` + `router_meta.json`) and carry `dataset.enc` verbatim.

---

## 3. The `assistant.bin` Bundle (`JEVBIN01`)

One file, zero-extraction runtime:

```
[8s magic "JEVBIN01"] [32s SHA-256 of the payload region] [4s manifest_len] [JSON manifest {name: {offset,size}}] [64-byte-aligned payloads]
```

Payloads: `embeddings.npy` (55 000 × 256 int8), `emb_scales.npy` (per-row float32 scales),
`tokenizer.json`, `router_weights.npz` (MLP head + centroids + prototypes + canon vectors),
`router_meta.json` (class list, sources, calibration constants, `corpus_sha256`), and the
optional `dataset.enc` (zlib + Fernet blob of the compiled knowledge document — `config`,
`intents` with suggestion digests + thresholds + report templates, `topics`, and the localized
`reports` block templates). Embeddings and scales are loaded with `np.memmap` at their in-file
offsets — the bundle itself is never copied into RAM. Any byte flip breaks the SHA-256 check and
`parse_bundle` refuses the file.

`JevDecisionRouter` is the **primary and sole decision engine**: a 2-layer MLP (128 hidden, ReLU,
softmax) over mean-pooled int8-dequantized token vectors, blended with per-class prototype cosine
similarity. There is no legacy surface-scoring fallback anymore.

---

## 4. How `ask()` Works

When a user message arrives (`backend/sections/extensions/assistant.py -> assistant_ask` or `ask_assistant()`):

1. **Auto-reload / auto-refit** — dataset-mode bots watch `assistant.bin` only: a changed
   encrypted blob (corpus recompile) triggers a knowledge reload + head re-fit (pure NumPy, no
   scikit at runtime), and for the default release layout the new head + meta are persisted back
   into `assistant.bin` atomically (the `dataset.enc` payload is carried over untouched). Legacy
   override bots keep the JSON mtime watch instead.
2. **Classify** — the query is embedded (clean variant blended with the normalized/collapsed-repeat
   variant) and run through the head: per-class probability `p`, OOD probability `p_ood`,
   per-class prototype cosine, and the blended score `max(p, 0.5·p + 0.5·proto)`.
3. **Three confidence tiers**:

   | Tier | Behavior |
   | :--- | :--- |
   | **High (≥ 0.60)** | Direct execution: an `ACTION_REGISTRY` handler (`calc_best_feed_mix`, live KPIs, the **Developer Card**, …) or a **Manual Guide Card** when a catalog topic wins (badge, steps, 1-click navigation). |
   | **Medium (0.25–0.59)** | `did_you_mean`: one suggestion per question group (the closest wording inside the group, preferred-language tiebreak), 1–2 suggestions from distinct groups with clickable *"Did you mean"* buttons. |
   | **Low / OOD (< 0.25, or `p_ood ≥ 0.45` while the best prototype cosine < 0.44)** | Clean localized fallback: *"Sorry, I didn't get your question…"* (`action: "fallback"`, `data.no_match`). |

   Terse fragments are capped: a 1-content-token query (or a ≤2-token query whose top match is a
   catalog topic below the execution floor) can never reach the 0.60 execution tier — it
   degrades to `did_you_mean` instead.
4. **Entities, timeframes & follow-ups** — `extract_entities()` pulls `cow_id`, `group_id`,
   days/periods, thresholds, settings, and a **multilingual financial timeframe**
   (`today` / `yesterday` / `this_week` / `this_month`, FR `aujourd'hui`/`hier`/`cette
   semaine`/`ce mois`, AR `اليوم`/`أمس`/`هذا الأسبوع`/`هذا الشهر` incl. reversed word order;
   default `today`). Inside a session, explicit `"this cow"` / `"cette vache"` / `"هذه البقرة"`
   reuses the last resolved cow id. `update_setting` still confirms before applying.
5. **Reports** — `report`-type intents pull their multi-block Markdown template from the
   compiled payload into the handler context (`ctx["report_md"]`); the handler evaluates the
   `thresholds` from its tools entry, assembles the report (header + the matching
   `status_good|warning|critical` block, repeated row blocks, conditional alerts) and returns it
   in `data["report"]` with a short localized reply from the encrypted templates.

---

## 5. Learning: `record_correction`

`FarmAssistant.record_correction(text, intent)` records a user correction and immediately re-fits
the head. Knowledge examples are upsampled and catalog examples downsampled (per-class budgets),
so a small user knowledge base always outweighs the generic manual catalog; OOD exemplars keep
the out-of-domain gate sharp. The re-fit is in-memory unless the bot resolves `persist_refit`
(default release layout only); dataset-mode bots fingerprint the encrypted blob, so the refit's
`corpus_sha256` stays bound to the shipped dataset.

---

## 6. Extending & Validating

- **Add a Q&A / action intent (no Python code)**: one entry in `asstant/dataset/tools/<group>.json`
  (`type: "action"`, `action_id` in `ACTION_REGISTRY` or `"static_answer"`), phrases in each
  **active** `asstant/dataset/<lang>/training.json`, and localized `templates` in each active
  `asstant/dataset/<lang>/responds/<group>.json`. Rebuild the bundle.
- **Add a report intent**: `type: "report"` + `thresholds` + `report_template` in `asstant/dataset/tools/`, a
  matching handler in `asstant/farm_actions/` (registered in `ACTION_REGISTRY`), and the
  `.md` block template in every active `asstant/dataset/<lang>/reports/` folder
  (required blocks: `header`, `status_good`, `status_warning`, `status_critical`; repeatable row
  blocks like `sick_item_row` / `profit_line_row` and optional alerts are rendered only when
  their data exists). Rebuild the bundle.
- **Add a Manual Guide topic (no Python code)**: a `type: "manual_guide"` entry in `tools/` plus
  the topic's card fields (title, badge, summary, steps, nav_target, multilingual questions) in
  each active `responds/` file.
- **Activate a disabled language**: move it from `disabled_languages` to `active_languages` in
  `asstant/dataset/config.json` and ensure its `training.json` / `responds/` / `reports/` are complete.
- **Edit a legacy override JSON** (`asstant/dataset/bot_knowledge.json` / `asstant/dataset/manual_catalog.json`): dev-only
  workflow — the bot with an explicit `knowledge_path` re-fits from file fingerprints on the
  next `ask()`; the default release layout ignores these files entirely.
- **Rebuild the bundle** (after any `dataset/` edit):

  ```bash
  .\.venv\Scripts\python.exe scripts\build_jev_router.py
  ```

- **Validate the dataset tree + runtime knowledge & run the test suite**:

  ```bash
  .\.venv\Scripts\python.exe -c "from asstant import validate_knowledge; print(validate_knowledge())"
  .\.venv\Scripts\python.exe -m pytest tests\test_farm_assistant.py -q
  ```

  `validate_knowledge()` checks the runtime knowledge (compiled payload or legacy JSONs) against
  `ACTION_REGISTRY`, and — when the dev-only `dataset/` tree is present — the tree itself:
  config languages, tools entries, report block markers, training coverage, and responds shape
  (`validate_dataset_tree()`, also importable on its own).
