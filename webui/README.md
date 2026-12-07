# Frontend WebView (interface unique)

Interface web (HTML/CSS/JS, hors ligne) hébergée dans **QtWebEngine**. Il n'y a plus d'interface de
secours : si le moteur WebView est absent ou refuse de démarrer, l'application affiche un écran d'erreur
avec un bouton « Quitter l'application ».

```
app.py (main)
 ├─ preflight()         QtWebEngine importable ? (avant QApplication)
 ├─ splash PyQt6        écran de chargement / d'erreur
 ├─ verify_runtime()    SONDE dans un sous-processus + sentinelle anti-plantage
 ├─ start_web()  ─── ok ──►  WebHost (QWebEngineView + QWebChannel)  ◄──►  FarmApi ──► DB / logic / services
 └─ échec, quelle que soit la cause ──►  écran « La vue Web est absente de cette machine. » + bouton Quitter
```

Journal : `~/.gestion_troupeau/logs/frontend.log`. Pour refaire la détection (après mise à jour de pilote) :
supprimer `~/.gestion_troupeau/frontend_probe.json`.

## Pourquoi une sonde en sous-processus ?
Un moteur Chromium qui échoue à créer son contexte graphique (OpenGL absent, pilote défaillant, machine virtuelle)
**termine brutalement tout le processus** : aucun `try/except` ne peut l'attraper (constaté lors des tests).
La sonde charge une page de test et fait un aller-retour QWebChannel dans un processus jetable.
Un résultat positif est mémorisé 7 jours. Une sentinelle `web_session.state` détecte un démarrage interrompu
par un plantage et affiche l'écran d'erreur au lieu de boucler.

## Frontière Python ↔ JavaScript
Un seul slot : `Bridge.invoke(nom, jsonArgs) -> jsonRésultat`, qui route vers la **liste blanche** `@expose` de `webui/api.py`.
Aucune règle métier en JS : les calculs viennent de `logic.py`, `services/` et `db.py`.
Les écritures passent par `DB.add_event`, `add_health_event`, `record_calving`, `add_weight`, `add_care_task`,
`insert`/`update` (audit, validation et annulation conservés).

Les slots `Bridge.host(...)` (réduire / agrandir / fermer / état / zones de la barre) ne servent qu'au comportement
natif de la fenêtre.

## Développer l'interface sans Qt
`python -m webui.dev_server --db chemin.db` puis ouvrir http://127.0.0.1:8765/ (même `FarmApi`, transport HTTP local).
Contraintes : QtWebEngine 6.9 = Chromium 130+ → les CSS modernes (`aspect-ratio`, `:is()`, `:has()`,
`gap` sur les conteneurs flex, `inset`, `Array.at()`) sont pris en charge ; les modules ES restent
incompatibles avec `file://`.

## Barre de titre native (Windows)
La fenêtre est sans cadre Qt (`webui/window.py`, `AppWindow` sur `qframelesswindow.FramelessWindow`) et la barre de
titre Qt est masquée : la barre visible (52 px, fond papier ou sombre) est dessinée **dans le WebView** avec
l'identité visuelle de l'application.

- **Comportement natif** : `WM_NCHITTEST` renvoie `HTCAPTION` sur la bande, sauf sur les zones interactives
  déclarées par le JS (`[data-hit]`). Déplacement, double-clic agrandir/restaurer, Aero Snap, menu système,
  Alt+F4 et redimensionnement par les bords sont donc assurés par Windows, sans simulation JavaScript.
- **Zones interactives** : marque, annulation, sauvegarde, paramètres, recherche (et son menu de résultats),
  cloche, avatar, boutons réduire/agrandir/fermer. Elles sont recalculées au redimensionnement de la fenêtre et
  quand le menu de recherche s'ouvre ou se ferme.
- **Thème et langue** : des boutons dédiés dans la barre de titre (soleil/lune, FR/ع) ; les mêmes réglages restent
  dans Paramètres. Les commandes de la barre latérale ont été retirées.
- **Boutons de fenêtre** : slots Qt `window_minimize` / `window_toggle_max` / `window_close` ; le glyphe
  agrandir/restaurer suit l'état réel via le signal `stateChanged`.
- **Restaurer** : `window_toggle_max` utilise `ShowWindow(SW_RESTORE)` et la position normale Windows
  (`rcNormalPosition`) : la géométrie d'origine est retrouvée exactement, même à un DPI fractionnaire (le
  recalcul Qt ajoutait quelques pixels de hauteur à 125 / 150 / 200 %).
- **DPI** : les coordonnées `lParam` (physiques) sont converties en pixels CSS via `devicePixelRatio`.
- **À retenir** : la barre de titre reste simple et sans dépendance à des CSS exotiques ; préférer
  `margin-inline-*` et `top/right/bottom/left` pour rester lisible.

## Écran d'erreur
`app.py` affiche « La vue Web est absente de cette machine. » (avec le détail technique) et un bouton
« Quitter l'application » si : l'import de QtWebEngine échoue, la sonde échoue, le moteur plante au démarrage,
le pont JS ne répond pas dans le délai, ou un démarrage précédent a été interrompu (sentinelle).

## Interrupteurs de test (simulation de pannes)
`GT_FAIL_WEB=import|probe|crash|bridge`, `GT_WEB_TIMEOUT_MS=4000`.

## Tests
```
python -m pytest tests_web/test_api.py                       # frontière Python (sans Qt)
xvfb-run -a python tests_web/qt_smoke.py                     # vrai QtWebEngine + pont
xvfb-run -a python tests_web/e2e_startup.py                  # 7 scénarios de démarrage/erreur sur app.main()
```
Dépendance ajoutée : `PyQt6-WebEngine==6.9.0` (aligné sur `PyQt6==6.9.1` / `PyQt6-Qt6==6.9.2`).

## Périmètre actuelle
Le web couvre :

- **Pilotage / suivi** : tableau de bord, troupeau (vaches/génisses/veaux), fiche animal (parcours, lait, poids, santé,
  descendance, tâches, photo, impression), reproduction, lait (saisies et imports), santé, alertes et tâches.
- **Gestion** : rationnement (groupes, aliments, besoins INRA, coût alimentaire, import d'analyses), effectif mensuel,
  croissance/pesées, coûts et rentabilité, coûts de production, rapports (PDF/Excel/impression).
- **Données** : parcs et déplacements, généalogie, journal d'audit, toutes les tables secondaires (CRUD générique),
  imports CSV/XLSX, sauvegarde et annulation.
- **Système** : paramètres complets (seuils, notifications, langue, copie de sauvegarde), thème clair/sombre,
  à propos.
- **Langues** : français et arabe (RTL), y compris les libellés fournis par le backend (formulaires, tableaux,
  paramètres, rapports, impressions).

Les notifications système (bandeau, Windows, son) passent par le pont Qt (`host.py`).

## Interface classique archivée
L'ancienne interface PyQt5 (`chrome.py`, `pages.py`, `theme.py`, `widgets.py`, `charts.py`, `notifier.py`, tests
associés) est conservée, **inutilisée**, dans `legacy_classic/` pour référence. Elle n'est plus lancée par
l'application et ses dépendances (PyQt-Fluent-Widgets, customtkinter, matplotlib…) ne sont plus requises.