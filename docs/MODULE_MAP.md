# MODULE_MAP — Carte des fichiers après découpage (2026-12-01)

Découpage des gros fichiers haute-fréquence en modules nommés par
responsabilité, **comportement inchangé** : mêmes contrats (imports,
`GT.*`, hashes `#/name/...`, endpoints/signatures API, local-first).
Chaque nouveau fichier porte une en-tête de section (bannière/docstring)
indiquant son origine et son périmètre.

Validation : `node --check` sur tout le JS, snapshot `GT.*` (82 clés /
27 pages, identique avant/après), `tests_web` (6/6 contrat), tests de
migration farm_expansion (10/10), tests santé (baseline restaurée),
suite pytest complète = baseline exacte **27 failed / 336 passed /
117 subtests** (les 27 échecs pré-existants, inchangés).

Scripts reproductibles : `tmp_split/` (`split_app.py`, `split_api.py`,
`split_farm_expansion.py`, `split_health_analysis.py`, `shadow_scan.py`,
`gt_snapshot.cjs`).

---

## 1. Frontend — `webui/static/`

### `app/` (ex `app.js`, 14 fichiers, 3 639 lignes)

Chargés en premier dans `index.html` (ordre de déclaration d'origine),
namespace partagé via `globalThis` ; les `const` des sections
amont sont destructurés au chargement, les références en avant et les
`let` mutables passent par `AC` (AppCommon), avec un seul accesseur
live : `hbTimer` (défini dans `heartbeat.js`).

| fichier | lignes | responsabilité |
|---|---|---|
| `core.js` | 70 | Racine du contrat `GT.*` : `GT.head`/`GT.section`, état partagé, helpers communs |
| `icons.js` | 90 | Helpers d'icônes |
| `dialogs.js` | 228 | Modales / dialogs (confirm, alert, drawers) |
| `forms.js` | 215 | Helpers de formulaires (validation, champs) |
| `printing.js` | 501 | Impression / export PDF des fiches |
| `tables.js` | 327 | Tables / grilles, tri, édition inline |
| `router.js` | 147 | Router de hash `#/name/...` (contrat des routes inchangé) |
| `nav.js` | 253 | Navigation, registre des pages, recherche (`bindSearch`), titlebar (`observeTitlebar`) |
| `badges.js` | 116 | Badges dont `refreshAssistantAdviceBadge` |
| `events.js` | 136 | Câblage d'événements globaux |
| `assistant.js` | 1 252 | Tiroir chat assistant / conseils santé (`renderAssistantDrawer`) |
| `heartbeat.js` | 199 | Heartbeat API + `hbTimer` (seul `let` mutable → accesseur live) |
| `theme.js` | 42 | Thème clair/sombre |
| `startup.js` | 63 | Bootstrap `DOMContentLoaded` |

### `pages/` (ex `pages.js`, 13 fichiers, 5 645 lignes)

`_shared.js` (1 209, helpers de pages `PCC`), puis un fichier par
page : `dashboard`, `herd`, `animal`, `alerts`, `milk`,
`finance_tasks`, `settings` (1 428), `fodder_ration`, `fodder`,
`reports_misc`, `data`, `developer`.

### `modules/` (ex `farm_modules.js`, 5 fichiers, 2 426 lignes)

`_shared.js` (143, namespace `FMC`), puis par domaine :
`species` (939), `warehouse` (447), `crop` (298), `personnel` (90).
Gardes `if (!FMC) return;` conservées (équivalent du module d'origine).

### `index.html`

Ordre de chargement : `app/*.js` (14, dans l'ordre ci-dessus) →
`pages/_shared.js` + 12 pages → `modules/_shared.js` + 4 modules.
Les fichiers sources `app.js`, `pages.js`, `farm_modules.js` sont
supprimés.

---

## 2. Backend Python

### `webui/api/` (ex `webui/api.py`, 16 fichiers, 5 050 lignes)

`_core.py` (475) : `FarmApiCore`, classes mixins de base,
191 noms `_EXPOSED`, contrat de patch du serveur (`_api_pkg`).
Modules par domaine, chacun dérivant du mixin de base avec sections
verbatim : `animals` (258), `assistant` (284), `dashboard` (69),
`developer` (519), `expansion` (359), `fiches` (691), `fodder` (188),
`health` (184), `mobile` (268), `operations` (521), `planning` (278),
`ration` (481), `reports` (200), `settings` (232).
`__init__.py` (43) assemble les mixins → l'API exposée est identique.

### `services/farm_expansion/` (ex `farm_expansion.py`, 8 fichiers, 2 973 lignes)

| fichier | lignes | contenu |
|---|---|---|
| `_base.py` | 510 | head d'origine : imports, catalogues de presets (`PRESET_ANIMAL_TYPES`, `PRESET_CROP_TYPES`, `EXPANSION_SCHEMA`, …), helpers communs (`_is_forbidden_pork`, `_slugify`, `_f`, `_pos`) |
| `migrations.py` | 357 | `apply_expansion_migration`, `clean_warehouse_placeholders`, `migrate_animal_feeds_to_warehouse`, `validate_and_restore_sqlite` + constants de migration |
| `catalogs.py` | 145 | CRUD types animaux / cultures (`list_/save_/toggle_/delete_animal_type`, idem crop) |
| `warehouse.py` | 414 | Core entrepôt : `adjust_warehouse_item`, `warehouse_overview`, `save_warehouse_item`, fourrage (`export_fodder_plot_harvest`, `warehouse_forage_overview`), fournisseurs (`record_supplier_delivery`) |
| `species.py` | 807 | Habitats, liens alimentaires, réglages & production (`habitats_for_species`, `species_overview`, `default_species_settings`, `save_species_*`) |
| `crops.py` | 321 | Culture & récoltes (`crop_overview`, `save_crop_cultivation`, `calculate_harvest_yield`, `export_harvest_to_storage`, `record_crop_harvest`) |
| `dashboard.py` | 281 | `farm_dashboard`, `financial_summary` |
| `personnel.py` | 55 | `personnel_overview`, `save_personnel` |

Imports inter-modules calculés (`.warehouse.adjust_warehouse_item`
dans `species`/`crops`, `.catalogs` dans `dashboard`, etc.).
`__init__.py` (83) ré-exporte les 70 noms de l'ancien module →
`from services import farm_expansion as fe` et les imports paresseux
de `db.py` restent validés sans changement (preuve : `dir()`
79/79 noms identiques).

### `asstant/farm_actions/_farm_context.py` (nouveau, 468 lignes)

Extrait de `health_analysis.py` (1 093 → 635 lignes) :
`_SPECIES_NAMES`, `_loc`, `_safe_rows`, `_safe_one`, `_calc_age_str`,
`_lookup_farm_context` (406 lignes, lecture seule du contexte
d'élevage). `health_analysis.py` garde les tables de données
symptomatiques et le moteur de classement ; imports de
`._farm_context` et `._common` (pas de cycle).

### Non découpés (audité, volontairement)

- `asstant/farm_actions/` — déjà modulaire (mixin `farm_bot` +
  modules par action) ; seule extraction utile : `_farm_context`.
- `asstant/farm_bot.py`, `health_system/` — fichiers déjà petits
  (json/md + < 300 lignes) ; sous-fragmenter n'apporterait rien.

---

## 3. Résultats des tests

| vérification | résultat |
|---|---|
| `node --check` (app/ + pages/ + modules/, 32 fichiers) | tous OK |
| Snapshot `GT.*` (gt_snapshot.cjs) | 82 clés / 27 pages, **identique** avant/après |
| `tests_web/test_frontend_contract.py` | 6/6 |
| `tests/test_feed_warehouse_migration.py` | 10/10 |
| `tests/test_health_analysis_assistant.py` | baseline restaurée (1 échec pré-existant `vache-104`, 4 passés, 30 subtests) |
| Suite complète `.venv/Scripts/python -m pytest -q` | **27 failed, 336 passed, 117 subtests** = baseline pré-découpage exacte (échecs pré-existants, dont `test_generic_records_crud`) |
