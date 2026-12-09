/* Sections/Animals/Cows — shared UI header & tab navigation component. */
(function () {
  'use strict';
  globalThis.FarmSections = globalThis.FarmSections || {};
  const Animals = (globalThis.FarmSections.Animals = globalThis.FarmSections.Animals || {});
  const Cows = (Animals.Cows = Animals.Cows || {});

  Cows.STANDARD_TABS = Object.freeze([
    { key: 'dashboard', route: '#/species/cows/overview', labelKey: 'Tableau de bord', icon: 'cow' },
    { key: 'list', route: '#/herd', labelKey: 'Liste', icon: 'tag' },
    { key: 'health', route: '#/health', labelKey: 'Santé', icon: 'health' },
    { key: 'food', route: '#/fodder', labelKey: 'Alimentation', icon: 'ration' },
    { key: 'incomes_consumption', route: '#/species/cows/production', labelKey: 'Revenus et consommation', icon: 'finance' },
    { key: 'settings', route: '#/species/cows/settings', labelKey: 'Paramètres', icon: 'settings' },
  ]);

  Cows.renderSectionHeader = function renderSectionHeader(ctx, subtitle) {
    const { GT, html, icon, t } = ctx;
    const sp = ctx.sp || { icon: 'cow' };
    return GT.head(
      html`<span class="sp-title-ic">${icon(sp.icon || 'cow')}</span> ${ctx.title || t('Vaches')}`,
      subtitle || t('Configuration complète des vaches : reproduction, alertes, production, rations et règles par phase.'),
      ctx.actions || ''
    );
  };
})();
