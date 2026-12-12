# MODULE_MAP — Carte des fichiers (mise à jour 2026-12-10)

Le projet est découpé en deux moitiés symétriques :

- `frontend/` — toute l'interface (HTML/CSS/JS), sans code Python ;
- `backend/` — tout le code Python de l'application (API, hôte Qt, serveurs, agents) ;
- le cœur métier est dans `backend/core/` : `logic.py`, `db.py`, `importer.py`, `config.py` ;
- les modèles UI sont dans `frontend/ui_preload/` et les modèles de code dans `backend/code_preload/`.

Les domaines sont les mêmes des deux côtés : **pilotage, animals, crops, farm,
extensions, system** (les groupes de navigation définis dans `frontend/app/nav.js`).

---

## 1. Frontend — `frontend/`

```
frontend/
├─ index.html                 # entrée : ordre de chargement explicite
├─ app.css  i18n.js  bridge.js  charts.js  probe.html
├─ app/                       # shell (ex app.js) : core, icons, dialogs, forms,
│                             # printing, tables, router, addons, nav, badges,
│                             # events, assistant, ai_chat, heartbeat, theme, startup
├─ shared/                    # helpers partagés par les sections
│   ├─ page_common.js         # ex pages/_shared.js   → globalThis.PageCommon
│   ├─ module_common.js       # ex modules/_shared.js → globalThis.FarmModuleCommon
│   └─ blocks.js              # blocs Lego (dépend de module_common)
├─ assets/
│   ├─ fonts/                 # woff2 (app.css)
│   ├─ vendor/                # sweetalert2, milk-trends, qr-tools, pdf-export
│   └─ images/                # icon.png, developer.jpg
└─ sections/
    ├─ pilotage/              # dashboard
    ├─ animals/               # species, herd, animal, milk, fodder, fodder_ration
    │   ├─ _shared/           # vues multi-espèces (bind, overview, settings, tabs)
    │   ├─ cows/              # métadonnées + composants vaches
    │   └─ sheep/             # métadonnées + program.js (programme 3 agnelages/2 ans)
    ├─ crops/                 # crop.js/forage.js (métadonnées), crop_page.js,
    │                         # forage_page.js, components/crop_bar.js
    ├─ farm/                  # warehouse, personnel, soil, alerts, finance_tasks, data
    ├─ extensions/            # office (Bureau IA), addons
    └─ system/                # settings*, developer, reports_misc (rapports/about/tools)
```

### Contrat de chargement

`index.html` charge, dans cet ordre :

1. `assets/vendor/*` puis `bridge.js`, `i18n.js`, `charts.js` ;
2. `../backend/code_preload/helpers.js` et `ui_preload/blocks.js` (gelés) ;
3. `app/*.js` — `app/core.js` crée `globalThis.AppCommon` (AC) ;
4. `shared/page_common.js` → `shared/module_common.js` → `shared/blocks.js` ;
5. les sections, regroupées par domaine.

Les fichiers JS ne sont **pas** des modules ES (incompatibles `file://`) :
ils partagent `globalThis` et l'ordre de chargement est porteur de sens.

### `app/` (ex `app.js`, 14 fichiers)

| fichier | responsabilité |
|---|---|
| `core.js` | Racine du contrat `GT.*` : `GT.head`/`GT.section`, état partagé, helpers communs |
| `icons.js` | Helpers d'icônes |
| `dialogs.js` | Modales / dialogs (confirm, alert, drawers) |
| `forms.js` | Helpers de formulaires (validation, champs) |
| `printing.js` | Impression / export PDF des fiches |
| `tables.js` | Tables / grilles, tri, édition inline |
| `router.js` | Router de hash `#/name/...` |
| `nav.js` | Navigation (groupes Pilotage/Animaux/Cultures/Gestion/Extensions/Système), recherche, titlebar |
| `badges.js` | Badges dont `refreshAssistantAdviceBadge` |
| `events.js` | Câblage d'événements globaux |
| `assistant.js` | Tiroir chat assistant / conseils santé |
| `ai_chat.js` | Chat IA multi-fournisseurs |
| `heartbeat.js` | Heartbeat API |
| `theme.js` | Thème clair/sombre |
| `startup.js` | Bootstrap `DOMContentLoaded` |

### `sections/`

Les fichiers de page appellent `globalThis.PageCommon` (pages classiques) ou
`globalThis.FarmModuleCommon` (pages multi-espèces) et enregistrent leur vue sur
`GT.pages` (`P.<nom> = { load, view, bind }`). Les fichiers de métadonnées
d'espèce (`animals/cows/*.js`, `animals/sheep/sheep_program.js`,
`crops/crop.js`, `crops/forage.js`) alimentent `globalThis.FarmSections`.

---

## 2. Backend — `backend/`

```
backend/
├─ __init__.py
├─ schema.py                  # schéma partagé (exposé aussi via preload)
├─ api/                       # frontière RPC
│   ├─ _core.py               # FarmApiCore, @expose, helpers, _EXPOSED
│   └─ __init__.py            # assemblage FarmApi (mixins ci-dessous)
├─ sections/                  # mixins rangés par domaine
│   ├─ pilotage/              # dashboard, farm_dashboard
│   ├─ animals/               # animals, fiches, health, planning, ration, fodder, species
│   ├─ crops/                 # crops (types, parcelles, soins, récoltes)
│   ├─ farm/                  # operations, reports, warehouse, finance, personnel, soil
│   ├─ extensions/            # addons, ai_provider, assistant
│   └─ system/                # settings, developer, mobile, lego (+ backup)
├─ desktop/                   # hôte Qt : host, window, launcher, probe, printing
├─ servers/                   # dev_server, preview_server, mobile_server,
│                             # hotspot, portable, qr_svg
└─ agents/                    # agent_catalog, agent_dataset, agent_provider, addons_loader
```

### API

`backend/api/__init__.py` assemble `FarmApi` à partir des mixins de
`backend/sections/` ; `_core.py` porte le dispatch, la liste blanche
`_EXPOSED` et les helpers de niveau module. Aucun import Qt dans `api/` ni
dans `sections/` (testable sans interface).

L'ancien `ExpansionMixin` (fourre-tout) a été réparti par domaine :
`SpeciesMixin`, `CropsMixin`, `WarehouseMixin`, `FinanceMixin`,
`PersonnelMixin`, `SoilMixin`, `LegoMixin`, `FarmDashboardMixin`. Le jeu de
méthodes exposées est identique (272).

### Desktop / serveurs

- `desktop/host.py` : `WebHost` (QWebEngineView + QWebChannel), racine
  statique = `frontend/` ;
- `desktop/launcher.py` / `probe.py` : démarrage, sonde WebView en
  sous-processus, écran d'erreur ;
- `desktop/window.py` : fenêtre sans cadre (barre de titre native Windows) ;
- `servers/dev_server.py` : HTTP local (`python -m backend.servers.dev_server`) ;
- `servers/preview_server.py` : desktop + mobile dans le même processus ;
- `servers/mobile_server.py` : pont mobile/QR (+ `hotspot`, `qr_svg`, `portable`).

### Agents

`agents/agent_catalog.py`, `agent_dataset.py`, `agent_provider.py` :
collecte de données et connecteurs IA ; `agents/addons_loader.py` : découverte
et chargement des addons Lego (`Addons/` à la racine).

---

## 3. Reste à la racine

| chemin | rôle |
|---|---|
| `app.py` | point d'entrée desktop (preflight, sonde, splash, `WebHost`) |
| `backend/core/db.py`, `backend/core/logic.py`, `backend/core/importer.py`, `backend/core/config.py` | base SQLite, règles métier, imports |
| `services/` | moteurs (fodder, ration, effectif, repro, rapports, farm_expansion…) |
| `frontend/ui_preload/` | gabarits UI vides et catalogue de blocs |
| `backend/code_preload/` | helpers, règles neutres et valeurs par défaut |
| `Addons/` | addons runtime (chemin référencé par `asstant/ai_harness.py`) |
| `asstant/` | assistant hors ligne et pont IA |
| `tests/`, `tests_web/`, `docs/` | tests et documentation |

---

## 4. Validation

- `python -m pytest -q` : baseline inchangée après chaque phase de
  réorganisation (échecs pré-existants environnementaux : scipy/Python 3.15,
  fixtures assistant, `GT.go`) ;
- `node --check` sur tous les JS de `frontend/` ;
- lancement réel `python app.py` après chaque phase (journal
  `~/.animals_farm/logs/frontend.log`, message `Frontend web prêt`).
