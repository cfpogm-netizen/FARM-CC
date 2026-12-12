# Backend Python

Le paquet `backend` contient tout le code Python de l'application, rangé sous
le shell :

```
backend/
├─ __init__.py
├─ schema.py                  # schéma partagé
├─ code_preload/              # helpers, règles neutres et valeurs par défaut
├─ api/                       # frontière RPC Python ↔ frontend
│   ├─ _core.py               # FarmApiCore, @expose, helpers, _EXPOSED
│   └─ __init__.py            # assemblage FarmApi (les mixins sections/)
├─ sections/                  # mixins de l'API, rangés par domaine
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

Le domaine métier (règles, base, moteurs) reste à la racine du dépôt :
`backend/core/`, `services/`. Les modèles de code réutilisables
sont dans `backend/code_preload/` et les gabarits UI dans `frontend/ui_preload/`. Voir
`docs/MODULE_MAP.md` pour la carte complète des fichiers.

## Frontière Python ↔ JavaScript

Un seul slot : `Bridge.invoke(nom, jsonArgs) -> jsonRésultat`, qui route vers
la **liste blanche** `@expose` de `FarmApi` (`api/_core.py`, assemblage dans
`api/__init__.py`). Aucune règle métier en JS : les calculs viennent de
`backend/core/logic.py`, `services/` et `backend/core/db.py`. Les écritures passent par les méthodes
validantes de `DB` (audit, annulation, synchronisation).

Les slots `Bridge.host(...)` (réduire / agrandir / fermer / état / zones de la
barre) ne servent qu'au comportement natif de la fenêtre (`desktop/host.py`).

`api/` et `sections/` n'importent **pas** Qt : testables sans interface
graphique. Le seul point d'entrée Qt est `desktop/`.

## Démarrage desktop

```
app.py (main)
 ├─ preflight()         QtWebEngine importable ? (avant QApplication)
 ├─ splash PyQt6        écran de chargement / d'erreur
 ├─ verify_runtime()    SONDE dans un sous-processus + sentinelle anti-plantage
 ├─ start_web()  ─── ok ──►  WebHost (QWebEngineView + QWebChannel)  ◄──►  FarmApi ──► DB / logic / services
 └─ échec ──►  écran « La vue Web est absente de cette machine. » + bouton Quitter
```

Le démarrage bascule dans `desktop/launcher.py` ; la sonde vit dans
`desktop/probe.py`, la fenêtre sans cadre dans `desktop/window.py` et les
impressions (`QPrinter`) dans `desktop/printing.py`. Le racine statique servi
est `../frontend/` (résolu depuis `desktop/host.py`).

Journal : `~/.gestion_troupeau/logs/frontend.log`. Pour refaire la détection
(après mise à jour de pilote) : supprimer
`~/.gestion_troupeau/frontend_probe.json`.

### Pourquoi une sonde en sous-processus ?

Un moteur Chromium qui échoue à créer son contexte graphique (OpenGL absent,
pilote défaillant, machine virtuelle) **termine brutalement tout le
processus** : aucun `try/except` ne peut l'attraper (constaté lors des tests).
La sonde charge une page de test et fait un aller-retour QWebChannel dans un
processus jetable. Un résultat positif est mémorisé 7 jours. Une sentinelle
`web_session.state` détecte un démarrage interrompu par un plantage et
affiche l'écran d'erreur au lieu de boucler.

## Barre de titre native (Windows)

La fenêtre est sans cadre Qt (`desktop/window.py`, `AppWindow` sur
`qframelesswindow.FramelessWindow`) et la barre de titre Qt est masquée : la
barre visible (52 px, fond papier ou sombre) est dessinée **dans le WebView**
avec l'identité visuelle de l'application.

- **Comportement natif** : `WM_NCHITTEST` renvoie `HTCAPTION` sur la bande,
  sauf sur les zones interactives déclarées par le JS (`[data-hit]`).
  Déplacement, double-clic agrandir/restaurer, Aero Snap, menu système,
  Alt+F4 et redimensionnement par les bords sont assurés par Windows, sans
  simulation JavaScript.
- **Zones interactives** : marque, annulation, sauvegarde, paramètres,
  recherche (et son menu de résultats), cloche, avatar, boutons
  réduire/agrandir/fermer. Elles sont recalculées au redimensionnement de la
  fenêtre et quand le menu de recherche s'ouvre ou se ferme.
- **Thème et langue** : boutons dédiés dans la barre de titre (soleil/lune,
  FR/ع) ; les mêmes réglages restent dans Paramètres.
- **Boutons de fenêtre** : slots Qt `window_minimize` / `window_toggle_max` /
  `window_close` ; le glyphe agrandir/restaurer suit l'état réel via le
  signal `stateChanged`.
- **Restaurer** : `window_toggle_max` utilise `ShowWindow(SW_RESTORE)` et la
  position normale Windows (`rcNormalPosition`).
- **DPI** : les coordonnées `lParam` (physiques) sont converties en pixels
  CSS via `devicePixelRatio`.
- **À retenir** : préférer `margin-inline-*` et
  `top/right/bottom/left` pour rester lisible.

## Serveurs hors desktop

- `servers/dev_server.py` : HTTP local, même `FarmApi` —
  `python -m backend.servers.dev_server [--db chemin.db] [--port 8765]`.
- `servers/preview_server.py` : bureau + mobile dans le même processus.
- `servers/mobile_server.py` : pont mobile/QR (appairage, auth, CORS) +
  `hotspot.py`, `qr_svg.py`, `portable.py`.

## Agents

`agents/agent_catalog.py`, `agents/agent_dataset.py`,
`agents/agent_provider.py` : collecte de données et connecteurs IA ;
`agents/addons_loader.py` : découverte et chargement des addons Lego
(`Addons/` à la racine).

## Écran d'erreur

`app.py` affiche « La vue Web est absente de cette machine. » (avec le détail
technique) et un bouton « Quitter l'application » si : l'import de
QtWebEngine échoue, la sonde échoue, le moteur plante au démarrage, le pont
JS ne répond pas dans le délai, ou un démarrage précédent a été interrompu
(sentinelle).

Interrupteurs de test (simulation de pannes) :
`GT_FAIL_WEB=import|probe|crash|bridge`, `GT_WEB_TIMEOUT_MS=4000`.

## Tests

```
python -m pytest tests_web/test_api.py                       # frontière Python (sans Qt)
xvfb-run -a python tests_web/qt_smoke.py                     # vrai QtWebEngine + pont
xvfb-run -a python tests_web/e2e_startup.py                  # 7 scénarios de démarrage/erreur sur app.main()
```

Dépendance ajoutée : `PyQt6-WebEngine==6.9.0` (aligné sur `PyQt6==6.9.1` /
`PyQt6-Qt6==6.9.2`).

## Périmètre actuel

- **Pilotage / suivi** : tableau de bord, troupeau (vaches/génisses/veaux),
  fiche animal (parcours, lait, poids, santé, descendance, tâches, photo,
  impression), reproduction, lait (saisies et imports), santé, alertes et
  tâches.
- **Gestion** : rationnement (groupes, aliments, besoins INRA, coût
  alimentaire, import d'analyses), effectif mensuel, croissance/pesées,
  coûts et rentabilité, coûts de production, rapports (PDF/Excel/impression).
- **Données** : parcs et déplacements, généalogie, journal d'audit, toutes
  les tables secondaires (CRUD générique), imports CSV/XLSX, sauvegarde et
  annulation.
- **Système** : paramètres complets (seuils, notifications, langue, copie de
  sauvegarde), thème clair/sombre, à propos.
- **Langues** : français et arabe (RTL), y compris les libellés fournis par
  le backend (formulaires, tableaux, paramètres, rapports, impressions).

Les notifications système passent par le pont Qt (`desktop/host.py`).

## Interface classique archivée

L'ancienne interface PyQt5 (`chrome.py`, `pages.py`, `theme.py`,
`widgets.py`, `charts.py`, `notifier.py`, tests associés) est conservée,
**inutilisée**, dans `legacy_classic/` pour référence. Elle n'est plus lancée
par l'application et ses dépendances (PyQt-Fluent-Widgets, customtkinter,
matplotlib…) ne sont plus requises.
