/* Shared Crops & Forage UI bar component. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Crops = (globalThis.FarmSections.Crops = globalThis.FarmSections.Crops || {});

  Crops.renderForageWarehouseBar = function renderForageWarehouseBar(ctx) {
    const { html, t, dir } = ctx;
    return html`<div class="fodder-inline-bar" dir="${dir}">
      <span class="muted grow">${t('La gestion des stocks et des prix reste dans l’Entrepôt central : exportez une récolte depuis cette page pour créer ou réapprovisionner son article (lot « fodder-plot-<id> »).')}</span>
      <button type="button" class="btn small" data-go="#/warehouse">${t('Ouvrir l’Entrepôt central')}</button>
      <button type="button" class="btn small ghost" data-go="#/fodder">${t('Besoins et rations des vaches')}</button>
    </div>`;
  };
})();
