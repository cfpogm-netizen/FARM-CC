# Thème Verre (`glass`)

Ce thème de référence pour les widgets (`.gt-wcard.is-theme-glass`) et panneaux fonctionnels (`.gt-fn-panel.is-theme-glass`) a été migré ici depuis l'ancien addon `Addons/widget_template_1/` afin que les thèmes vivent dans `Addons/_templates/themes/` et ne créent pas d'entrée dupliquée dans la liste des addons installés.

## Utilisation
- Dans `config.cfg` : `theme = glass`
- Dans `GT.addons.renderWidget({ addon: ctx.addon, theme: 'glass', ... })` ou `GT.preload.functionPanel({ theme: 'glass', ... })`
- Compatible avec les modes clair et sombre (`[data-theme="dark"]`) et `prefers-reduced-motion`.
