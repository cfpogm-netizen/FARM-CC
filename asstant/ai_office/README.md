# AI Office Workspace

Ce dossier est l'espace de travail structuré de l'assistant IA (**AI Office**).
Le cœur de l'application (`backend/core/`, `backend/` + `frontend/`) reste strictement protégé ;
toutes les notes, synthèses comptables, guides d'installation matériel et analyses
rédigés par l'agent sont organisés ici en fichiers Markdown (`.md`) :

- `daily_briefings/` : points quotidiens du troupeau, alertes et suivi de production.
- `accounting_notes/` : notes comptables, coûts de ration, marges et bilans financiers.
- `hardware_guides/` : fiches de détection matériel, pilotes OS requis et guides de câblage.
- `analysis/` : analyses ponctuelles et comparaisons de périodes.
- `history_agent/` : journal détaillé (réservé à l'agent et aux développeurs sur demande) de toutes les modifications de code effectuées par l'agent.

## Chemins des modèles preload

- `frontend/ui_preload/` contient les gabarits d'interface vides (`blocks.js` et son catalogue Python).
- `backend/code_preload/` contient les helpers génériques (`helpers.js` et modules Python), ainsi que les valeurs par défaut neutres dans `default_values/`.

L'agent doit utiliser ces chemins exacts lorsqu'il inspecte ou réutilise un modèle pour une nouvelle fonctionnalité, page ou addon. Ces dossiers sont des modèles de départ en lecture seule ; les nouvelles implémentations doivent être créées dans `Addons/<addon_id>/` ou dans les zones applicatives concernées.
