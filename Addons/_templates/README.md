# Starter Templates (`Addons/_templates/`)

Ce dossier contient les modèles vierges de référence utilisés par l’agent IA et l’API pour créer rapidement des extensions fiables, animées, stylées et sûres. Comme son nom commence par `_`, il n’est jamais enregistré comme addon actif dans la liste utilisateur.

## Structure

- `widgets/animated_widget/` — **Modèle de widget animé vide** (transitions fluides type Android TV / mobile focus card, prise en charge `prefers-reduced-motion`, emplacements `headerHtml` / `bodyHtml` / `footerHtml` prêts à remplir).
- `themes/glass/` — **Modèle de thème Verre (`glass`)** (migré depuis l’ancien addon `widget_template_1`), avec flou translucide, bordures subtiles et contraste sûr en modes clair et sombre (`[data-theme="dark"]`).
- `themes/_theme_starter/` — **Modèle vierge de thème** pour définir de nouveaux thèmes d’addons.
- `panels/function_panel/` — **Modèle vide de panneau fonctionnel dynamique** à intégrer dans une page existante (`slot = page:<route>`), s’adaptant en grille fluide sans chevauchement ni déformation des éléments voisins.

## Distinction d’architecture

1. **Nouvelle page / section autonome (`slot = nav` ou `slot = dashboard`)** : monte en page dédiée (`#/addon/<id>`) ou en carte de tableau de bord.
2. **Panneau fonctionnel sur page existante (`category = panel`, `slot = page:<nom>`)** : monte dans un conteneur responsif `.gt-fn-slots` / `.gt-fn-panel` qui préserve le flux et l’intégrité visuelle de la page hôte.
