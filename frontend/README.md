# Frontend (interface web)

Interface web hors ligne (HTML/CSS/JS) hébergée dans **QtWebEngine** sur
desktop, ou servie en HTTP local par `backend/servers/dev_server.py` /
`backend/servers/preview_server.py` pour le développement sans Qt.

Le frontend ne contient **aucun code Python** : tout calcul passe par la
frontière `Bridge.invoke` (voir `backend/api/`), qui route vers la liste
blanche `@expose` de `FarmApi`.

```
frontend/
├─ index.html        # entrée : ordre de chargement explicite
├─ app.css  i18n.js  bridge.js  charts.js  probe.html
├─ app/              # shell : core (GT.*), icons, dialogs, forms, printing,
│                    # tables, router, nav, badges, events, assistant,
│                    # ai_chat, heartbeat, theme, startup, addons
├─ shared/           # helpers partagés par les sections
│   ├─ page_common.js     # → globalThis.PageCommon
│   ├─ module_common.js   # → globalThis.FarmModuleCommon
│   └─ blocks.js          # blocs Lego (dépend de module_common)
├─ assets/
│   ├─ fonts/        # woff2 (app.css)
│   ├─ vendor/       # sweetalert2, milk-trends, qr-tools, pdf-export
│   └─ images/       # icon.png, developer.jpg
└─ sections/         # pages par domaine (même découpage que backend/sections/)
    ├─ pilotage/     # dashboard
    ├─ animals/      # herd, animal, milk, fodder, fodder_ration
    │   ├─ _shared/  # vues multi-espèces (bind, overview, settings, tabs)
    │   ├─ cows/     # métadonnées + composants vaches
    │   └─ sheep/    # métadonnées + programme 3 agnelages/2 ans
    ├─ crops/        # métadonnées culture/fourrage + pages
    ├─ farm/         # warehouse, personnel, soil, alerts, finance_tasks, data
    ├─ extensions/   # Bureau IA (office), addons
    └─ system/       # settings, developer, rapports/about/tools
```

Les groupes de navigation (Pilotage, Animaux, Cultures, Gestion, Extensions,
Système) sont définis dans `app/nav.js` ; les sections de `frontend/sections/`
les reflètent.

## Contrat de chargement

Les fichiers JS ne sont **pas** des modules ES (incompatibles `file://`) :
ils partagent `globalThis` et l'ordre de chargement dans `index.html` est
porteur de sens :

1. `assets/vendor/*`, puis `bridge.js`, `i18n.js`, `charts.js` ;
2. `../backend/code_preload/helpers.js` et `ui_preload/blocks.js` (contrats gelés) ;
3. `app/*.js` — `app/core.js` crée `globalThis.AppCommon` et `GT.*` ;
4. `shared/page_common.js` → `shared/module_common.js` → `shared/blocks.js` ;
5. les sections, regroupées par domaine.

## Pages

Une page classique appelle `globalThis.PageCommon` ; une page multi-espèces
appelle `globalThis.FarmModuleCommon`. Chacune s'enregistre sur `GT.pages`
(`P.<nom> = { load, view, bind }`). Les métadonnées d'espèce alimentent
`globalThis.FarmSections`. Voir `docs/MODULE_MAP.md`.

## Développer sans Qt

```
python -m backend.servers.dev_server --db chemin.db
```

puis ouvrir http://127.0.0.1:8765/ (même `FarmApi`, transport HTTP local).
`frontend/` est servi à la racine ; `frontend/ui_preload/` est accessible via
`/frontend/ui_preload/<fichier>` et `backend/code_preload/helpers.js` via
`/backend/code_preload/helpers.js` (voir `backend/servers/dev_server.py`).

Contraintes : QtWebEngine 6.9 = Chromium 130+ → les CSS modernes
(`aspect-ratio`, `:is()`, `:has()`, `gap` sur les conteneurs flex, `inset`,
`Array.at()`) sont pris en charge ; les modules ES restent incompatibles
avec `file://`.
